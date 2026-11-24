"""One credential-free, immutable input projection for chat requests and their meter."""

import hashlib
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from bioagent.workbench.harness.contracts import ProtocolMessage
from bioagent.workbench.models import Message, TurnModelSnapshot, WorkbenchError
from bioagent.workbench.store import WorkbenchStore

APP_INPUT_BUDGET = 131_072
CAPACITY_CHECKED = "2026-11-18"
CAPACITY_SOURCE = "https://api-docs.deepseek.com/api/list-models/"


def _positive(value: object) -> int | None:
    return value if type(value) is int and 0 < value <= 2_147_483_647 else None


@dataclass(frozen=True)
class ContextRequest:
    """Only strings/integers/tuples are retained; no mutable LangChain messages or keys."""

    snapshot: TurnModelSnapshot
    entries: tuple[tuple[str, str], ...]
    sources: tuple[str, ...]
    tools_json: str
    context_window: int | None
    capacity_source: str
    output_reserve: int
    headroom: int
    summary_revision: int | None = None
    protocol_messages: tuple[ProtocolMessage, ...] | None = None

    @classmethod
    def create(
        cls,
        snapshot: TurnModelSnapshot,
        metadata: dict[str, Any],
        entries: tuple[tuple[str, str], ...],
        tools: tuple[dict[str, object], ...],
        *,
        sources: tuple[str, ...],
    ) -> "ContextRequest":
        if len(entries) != len(sources):
            raise ValueError("context sources must match entries")
        window = _positive(metadata.get("context_window"))
        output = _positive(metadata.get("max_output_tokens"))
        source = "catalog_declared" if window else "unknown"
        url = urlsplit(snapshot.base_url)
        if (
            snapshot.provider == "deepseek" and url.scheme == "https"
            and url.netloc == "api.deepseek.com" and url.path.rstrip("/") in {"", "/v1"}
            and snapshot.model in {"deepseek-flash", "deepseek-v4-pro"}
        ):
            # Reviewed model metadata, never infer a proxy's capacity from its model name.
            window, source = 1_048_576, "deepseek_official"
        reserve = min(8192, output or 8192, max(1, window // 8) if window else 8192)
        headroom = min(4096, window // 16) if window else 4096
        return cls(
            snapshot, entries, sources,
            json.dumps(tools, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            window, source, reserve, headroom,
        )

    def prompt(self) -> list[BaseMessage]:
        if self.protocol_messages is not None:
            from bioagent.workbench.harness.projection import to_messages

            return to_messages(self.protocol_messages)
        classes = {"system": SystemMessage, "user": HumanMessage, "assistant": AIMessage}
        return [classes[role](content=text) for role, text in self.entries]

    def measurement(self) -> dict[str, Any]:
        # Deliberately labelled heuristic, not provider usage or a matching tokenizer.
        # UTF-8 bytes plus framing is conservative for ordinary text BPEs, not a guarantee.
        breakdown: dict[str, int] = {"system": 0, "history": 0, "geo": 0, "tools": 0}
        for (_role, text), source in zip(self.entries, self.sources, strict=True):
            breakdown[source] = breakdown.get(source, 0) + len(text.encode("utf-8")) + 64
        if self.tools_json != "[]":
            breakdown["tools"] = len(self.tools_json.encode("utf-8")) + 256
        if self.protocol_messages is not None:
            breakdown["protocol"] = sum(len(json.dumps({
                "tool_calls": [call.model_dump() for call in message.tool_calls],
                "tool_call_id": message.tool_call_id,
                "provider_state_json": message.provider_state_json,
            }, ensure_ascii=False).encode()) for message in self.protocol_messages)
        tokens = sum(breakdown.values())
        effective = min(
            APP_INPUT_BUDGET,
            self.context_window - self.output_reserve - self.headroom
            if self.context_window else APP_INPUT_BUDGET,
        )
        threshold = int(min(
            APP_INPUT_BUDGET * 0.8,
            self.context_window * 0.8 if self.context_window else APP_INPUT_BUDGET,
            effective,
        ))
        wire = json.dumps(
            {"route": self.snapshot.model_dump(mode="json"), "messages": self.entries,
             "tools": json.loads(self.tools_json), "output_reserve": self.output_reserve,
             **({"protocol": [m.model_dump() for m in self.protocol_messages]}
                if self.protocol_messages is not None else {})},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        return {
            "profile_revision": self.snapshot.revision,
            "model": self.snapshot.model,
            "provider": self.snapshot.provider,
            "estimated": True,
            "estimation_method": "utf8_conservative_v1",
            "estimated_input_tokens": tokens,
            "breakdown": breakdown,
            "context_window": self.context_window,
            "capacity_source": self.capacity_source,
            "capacity_checked_at": CAPACITY_CHECKED if self.capacity_source == (
                "deepseek_official"
            ) else None,
            "capacity_reference": CAPACITY_SOURCE if self.capacity_source == (
                "deepseek_official"
            ) else None,
            "app_input_budget": APP_INPUT_BUDGET,
            "effective_input_budget": effective,
            "output_reserve": self.output_reserve,
            "safety_headroom": self.headroom,
            "ratio": tokens / effective if self.context_window and effective > 0 else None,
            "compression_threshold": threshold if self.context_window and (
                self.protocol_messages is None) else None,
            "compression_enabled": self.protocol_messages is None,
            "threshold_reached": bool(self.context_window and self.protocol_messages is None
                                      and tokens >= threshold),
            "over_budget": effective <= 0 or tokens > effective,
            "request_hash": hashlib.sha256(wire.encode("utf-8")).hexdigest(),
            "message_count": sum(source == "history" for source in self.sources),
            "summary_revision": self.summary_revision,
        }

    def ensure_fits(self) -> None:
        if self.measurement()["over_budget"]:
            raise WorkbenchError("CONTEXT_BUDGET_EXCEEDED")


def context_history(store: WorkbenchStore, conversation: UUID) -> tuple[Message, ...]:
    """A bounded read fails explicitly instead of silently discarding older requirements."""

    return store.context_messages(conversation)
