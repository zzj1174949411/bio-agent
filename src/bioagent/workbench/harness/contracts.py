"""Immutable model protocol data, separate from public chat messages."""

import json
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def strict_object(text: str, limit: int = 16 * 1024) -> dict[str, Any]:
    if len(text.encode("utf-8")) > limit:
        raise ValueError("TOOL_ARGUMENTS_TOO_LARGE")

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ValueError("JSON_DUPLICATE_KEY")
            result[key] = value
        return result

    def constant(value: str) -> None:
        raise ValueError("JSON_NONFINITE:" + value)

    value = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    if not isinstance(value, dict):
        raise ValueError("JSON_OBJECT_REQUIRED")
    return value


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ToolCall(Frozen):
    id: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=256)
    arguments_json: str

    @field_validator("arguments_json")
    @classmethod
    def arguments(cls, value: str) -> str:
        return json.dumps(strict_object(value), ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False)


class ProtocolMessage(Frozen):
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] = Field(default=(), max_length=8)
    tool_call_id: str | None = None
    provider_state_json: str | None = None

    @model_validator(mode="after")
    def shape(self) -> Self:
        if (self.tool_calls and self.role != "assistant") or (
            (self.role == "tool") != bool(self.tool_call_id)
        ):
            raise ValueError("PROTOCOL_ROLE_INVALID")
        if self.provider_state_json is not None:
            state = strict_object(self.provider_state_json, 256 * 1024)
            if self.role != "assistant" or set(state) - {"reasoning_content"} or any(
                not isinstance(value, str) for value in state.values()
            ):
                raise ValueError("PROVIDER_STATE_INVALID")
        return self


class AssistantStep(Frozen):
    step_id: str | None = None
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = Field(default=(), max_length=8)
    actions_json: tuple[str, ...] = ()
    provider_state_json: str | None = None
    finish_reason: str | None = None

    @model_validator(mode="after")
    def complete(self) -> Self:
        if len(self.tool_calls) != len(self.actions_json):
            raise ValueError("ACTION_BATCH_INVALID")
        if len({call.id for call in self.tool_calls}) != len(self.tool_calls):
            raise ValueError("TOOL_CALL_ID_DUPLICATE")
        ProtocolMessage(role="assistant", content=self.content, tool_calls=self.tool_calls,
                        provider_state_json=self.provider_state_json)
        for action in self.actions_json:
            strict_object(action, 32 * 1024)
        return self


class Observation(Frozen):
    status: Literal["SUCCEEDED", "FAILED", "NOT_STARTED", "OUTCOME_UNKNOWN", "CANCELLED",
                    "ABORTED_BEFORE_DISPATCH"]
    content: str


class RequestSnapshot(Frozen):
    messages: tuple[ProtocolMessage, ...]
    tools_json: str
    model_json: str
    options_json: str
    request_hash: str
    adapter_version: str = "langchain-protocol.v1"
