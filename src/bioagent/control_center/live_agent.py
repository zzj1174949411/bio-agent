"""Evaluate the production Agent's proposals without executing any proposal."""

import json
from contextlib import aclosing
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

from langchain_core.messages import BaseMessage

from bioagent.knowledge.store import KnowledgeError
from bioagent.models.adapters import ModelAdapter
from bioagent.models.profiles import ModelSnapshot
from bioagent.workbench.models import Message
from bioagent.workbench.turns import Clarification, ConfiguredChatFactory


class InputBoundModel:
    """Check the final prompt and bound tool schema before starting model callbacks."""

    def __init__(self, model: Any, maximum: int, tools: Any = ()) -> None:
        self.model, self.maximum, self.tools = model, maximum, tools

    def __getattr__(self, name: str) -> Any:
        return getattr(self.model, name)

    def bind_tools(self, tools: Any) -> Any:
        bound = self.model.bind_tools(tools)
        return InputBoundModel(bound, self.maximum, bound.kwargs.get("tools", tools))

    async def astream(
        self, messages: list[BaseMessage], *, max_tokens: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> Any:
        # The normal Agent's reserve is not an override for evaluation controls.
        size = len(
            json.dumps(
                {"messages": [m.content for m in messages], "tools": self.tools}, ensure_ascii=False
            ).encode("utf-8")
        )
        if size > self.maximum:
            raise KnowledgeError("EVALUATION_INPUT_LIMIT")
        async with aclosing(self.model.astream(messages)) as stream:
            async for chunk in stream:
                yield chunk


class LimitedAdapter:
    def __init__(self, adapter: ModelAdapter, request: Any) -> None:
        self.adapter, self.request = adapter, request

    def prepare(
        self, identity: UUID, fixed: ModelSnapshot | None = None
    ) -> tuple[Any, ModelSnapshot]:
        model, snapshot = self.adapter.prepare(identity, fixed)
        options: dict[str, Any] = {"temperature": 0}
        if snapshot.provider == "deepseek":
            options["extra_body"] = {
                "thinking": {"type": "disabled"},
                "max_tokens": self.request.output_max_tokens,
            }
        elif snapshot.provider == "ollama":
            options.update(num_predict=self.request.output_max_tokens, reasoning=False)
        else:
            options.update(max_tokens=self.request.output_max_tokens, seed=42)
        return InputBoundModel(
            model.model_copy(update=options), self.request.input_max_bytes
        ), snapshot


async def run_agent_question(
    profiles: Any,
    adapter: ModelAdapter,
    request: Any,
    snapshot: dict[str, Any],
    row: dict[str, Any],
) -> dict[str, Any]:
    factory = ConfiguredChatFactory(
        profiles, adapter=cast(ModelAdapter, LimitedAdapter(adapter, request))
    )
    prepared = factory(request.model_profile_id, ModelSnapshot.model_validate(snapshot))
    timestamp = datetime.now(UTC)
    message = Message(
        id=uuid4(),
        conversation_id=uuid4(),
        turn_id=uuid4(),
        role="user",
        content=row["question"],
        dataset_ids=tuple(UUID(i) for i in row.get("dataset_ids", [])),
        created_at=timestamp,
        updated_at=timestamp,
    )
    text = []
    actions: list[dict[str, Any]] = []
    async with aclosing(prepared.stream((message,))) as stream:
        async for output in stream:
            if isinstance(output, str):
                text.append(output)
            elif isinstance(output, Clarification):
                actions.append({"kind": "clarify", "question": output.question})
            elif isinstance(output, dict):
                actions.append(output)
            if len(("".join(text) + json.dumps(actions)).encode()) > 32000:
                raise KnowledgeError("EVALUATION_OUTPUT_LIMIT")
    answer = "".join(text)
    if actions:
        answer += "\n" + json.dumps(
            {"proposed_actions": actions, "executed": False}, ensure_ascii=False
        )
    if not answer.strip():
        raise KnowledgeError("MODEL_OUTPUT_INVALID")
    expected = row.get("expected_action")
    kinds = {a.get("kind") for a in actions} or {"answer"}
    return dict(
        status="COMPLETED",
        answer=answer,
        reason=None,
        citations=[],
        automatic_passed=expected in kinds if expected else None,
    )
