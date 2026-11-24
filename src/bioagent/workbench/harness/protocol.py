"""All-or-nothing streamed tool batches and native history invariants."""

import json
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from bioagent.workbench.harness.contracts import (
    AssistantStep,
    ProtocolMessage,
    ToolCall,
    strict_object,
)


def validate_history(messages: tuple[ProtocolMessage, ...]) -> None:
    pending: set[str] = set()
    for message in messages:
        if message.role == "tool":
            if message.tool_call_id not in pending:
                raise ValueError("TOOL_RESULT_UNMATCHED")
            pending.remove(str(message.tool_call_id))
            continue
        if pending:
            raise ValueError("TOOL_RESULTS_PENDING")
        ids = [call.id for call in message.tool_calls]
        if len(set(ids)) != len(ids):
            raise ValueError("TOOL_CALL_ID_DUPLICATE")
        pending.update(ids)
    if pending:
        raise ValueError("TOOL_RESULTS_PENDING")


class StepAccumulator:
    def __init__(self, *, allow_missing_ids: bool = False) -> None:
        self.text: list[str] = []
        self.calls: dict[str, dict[str, Any]] = {}
        self.ids: dict[str, str] = {}
        self.state: list[str] = []
        self.size = 0
        self.allow_missing_ids = allow_missing_ids

    def add(
        self, *, content: str, calls: list[dict[str, Any]],
        provider_state: dict[str, Any] | None = None,
    ) -> None:
        self.size += len(content.encode()) + len(json.dumps(calls, ensure_ascii=False).encode())
        if provider_state:
            state = provider_state.get("reasoning_content", "")
            if not isinstance(state, str):
                raise ValueError("PROVIDER_STATE_INVALID")
            self.state.append(state)
            self.size += len(state.encode())
        if self.size > 256 * 1024:
            raise ValueError("MODEL_RESPONSE_TOO_LARGE")
        self.text.append(content)
        for position, call in enumerate(calls):
            raw_id = call.get("id")
            index = call.get("index")
            key = str(index) if index is not None else self.ids.get(str(raw_id), str(position))
            entry = self.calls.setdefault(key, {"id": None, "name": None, "fragments": []})
            if len(self.calls) > 8:
                raise ValueError("TOOL_BATCH_TOO_LARGE")
            if raw_id:
                if entry["id"] not in (None, raw_id):
                    raise ValueError("TOOL_CALL_ID_CHANGED")
                entry["id"] = raw_id
                self.ids[str(raw_id)] = key
            name = call.get("name")
            if name:
                if entry["name"] not in (None, name):
                    raise ValueError("TOOL_NAME_CHANGED")
                entry["name"] = name
            args = call.get("args")
            if args is not None:
                entry["fragments"].append(
                    json.dumps(args, allow_nan=False) if isinstance(args, dict) else args
                )

    def finish(
        self, resolve: Callable[[str, dict[str, Any]], dict[str, object]],
        finish_reason: str | None = None,
    ) -> AssistantStep:
        calls = []
        for entry in self.calls.values():
            identity = entry["id"]
            if not identity and self.allow_missing_ids:
                identity = "local_" + uuid4().hex
            if not identity:
                raise ValueError("TOOL_CALL_ID_MISSING")
            calls.append(ToolCall(id=identity, name=entry["name"],
                                  arguments_json="".join(entry["fragments"])))
        if len({call.id for call in calls}) != len(calls):
            raise ValueError("TOOL_CALL_ID_DUPLICATE")
        actions = tuple(json.dumps(resolve(call.name, strict_object(call.arguments_json)),
                                   ensure_ascii=False, sort_keys=True, allow_nan=False)
                        for call in calls)
        return AssistantStep(content="".join(self.text), tool_calls=tuple(calls),
                             actions_json=actions, finish_reason=finish_reason,
                             provider_state_json=json.dumps({"reasoning_content": "".join(
                                 self.state)}) if self.state else None)
