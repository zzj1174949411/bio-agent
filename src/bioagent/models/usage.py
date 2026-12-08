"""LangChain lifecycle accounting. Never persist prompts, results or exceptions."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, Iterator
from contextlib import aclosing, contextmanager
from contextvars import ContextVar
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult

from bioagent.control_center.usage import Source, UsageStore
from bioagent.models.call_budget import purpose_scope

_context: ContextVar[dict[str, Any] | None] = ContextVar("usage_context", default=None)


@contextmanager
def usage_scope(source: Source, **identities: str | None) -> Iterator[None]:
    token = _context.set({**(_context.get() or {}), "source": source, **identities})
    try:
        purposes = {"agent_chat": "chat", "agent_planner": "plan", "rag_ask": "knowledge",
                    "agent_route": "route"}
        with purpose_scope(purposes.get(source, "plan")):
            yield
    finally:
        _context.reset(token)


async def tracked_stream(
    stream: AsyncGenerator[Any, None],
    *,
    source: Source,
    **identities: str | None,
) -> AsyncGenerator[Any, None]:
    with usage_scope(source, **identities):
        async with aclosing(stream):
            async for chunk in stream:
                yield chunk


class UsageCallback(BaseCallbackHandler):
    # Failure to reserve the local audit record prevents an unaccounted request.
    raise_error = True
    run_inline = True

    def __init__(
        self,
        store: UsageStore,
        snapshot: dict[str, Any],
        *,
        default_source: Source = "agent_chat",
        sdk_max_retries: int = 0,
    ) -> None:
        self.store, self.snapshot = store, snapshot
        self.default_source, self.sdk_max_retries = default_source, sdk_max_retries

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        context = _context.get() or {}
        self.store.start(
            str(run_id),
            self.snapshot,
            source="evaluation"
            if context.get("evaluation_id")
            else context.get("source", self.default_source),
            project_id=context.get("project_id"),
            task_id=context.get("evaluation_id") or context.get("task_id"),
            sdk_max_retries=self.sdk_max_retries,
        )

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        usage = None
        if response.generations and response.generations[0]:
            message = getattr(response.generations[0][0], "message", None)
            usage = getattr(message, "usage_metadata", None)
            if not usage:
                metadata = getattr(message, "response_metadata", {})
                usage = metadata.get("token_usage", metadata.get("usage"))
        if not usage and response.llm_output:
            usage = response.llm_output.get("token_usage", response.llm_output.get("usage"))
        self.store.finish(str(run_id), status="SUCCEEDED", usage=usage)

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        cancelled = isinstance(error, (asyncio.CancelledError, GeneratorExit))
        self.store.finish(str(run_id), status="CANCELLED" if cancelled else "FAILED", usage=None)
