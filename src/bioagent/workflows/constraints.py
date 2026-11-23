"""Validate a user's tool constraint without authorizing or starting execution."""

import re
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bioagent.workflows.capabilities import (
    BUILTIN_TOOL,
    PLANNED_TOOLS,
    Capability,
    CapabilityCatalog,
    InputKind,
)

_TOOL_ID = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,511}"
_VERSION = r"[0-9]+(?:\.[0-9]+)+(?:[-+][A-Za-z0-9.-]+)?"
_KNOWN_TOOLS = "|".join(re.escape(name) for name in (*reversed(PLANNED_TOOLS), BUILTIN_TOOL))
_NAMED_TOOL = re.compile(
    rf"(?:(?P<preferred>\bprefer\s+|优先(?:使用|用)\s*)|\buse\s+|使用\s*|(?<!使)用\s*)"
    rf"(?P<tool>{_KNOWN_TOOLS})(?![A-Za-z0-9_-]|\.[A-Za-z0-9])"
    rf"(?:\s+(?:v\s*)?(?P<version>{_VERSION}))?",
    re.IGNORECASE,
)
_EXPLICIT_TOOL = re.compile(
    rf"(?:\btool|工具)\s*[:：]\s*(?P<tool>{_TOOL_ID})"
    rf"(?:\s+(?:v\s*)?(?P<version>{_VERSION}))?",
    re.IGNORECASE,
)

ToolReason = Literal[
    "TOOL_UNKNOWN", "TOOL_UNAVAILABLE", "TOOL_REVISION_CHANGED",
    "TOOL_VERSION_UNAVAILABLE", "TOOL_NOT_VERIFIED", "TOOL_INPUT_UNSUPPORTED",
]
_REASON: dict[ToolReason, str] = {
    "TOOL_UNKNOWN": "指定的工具未注册。",
    "TOOL_UNAVAILABLE": "指定的工具当前不可用。",
    "TOOL_REVISION_CHANGED": "工具配置已变更，请重新确认。",
    "TOOL_VERSION_UNAVAILABLE": "当前环境没有匹配的工具版本。",
    "TOOL_NOT_VERIFIED": "该工具尚未验证可用于此分析。",
    "TOOL_INPUT_UNSUPPORTED": "该工具不支持这种输入。DESeq2 需要原始整数计数。",
}


class ToolConstraintError(ValueError):
    def __init__(self, code: ToolReason) -> None:
        self.code = code
        super().__init__(code)

    def explanation(self) -> str:
        return _REASON[self.code]


class ToolConstraint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: Literal["required", "preferred", "auto"] = "required"
    tool_id: str | None = Field(default=None, pattern=rf"^{_TOOL_ID}$")
    version: str | None = Field(default=None, pattern=rf"^{_VERSION}$", max_length=80)
    revision: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    method_evidence: tuple[UUID, ...] = Field(default=(), max_length=4)

    @model_validator(mode="after")
    def enforce_tool_identity(self) -> Self:
        if self.mode == "auto":
            if self.tool_id is not None or self.version is not None or self.revision is not None:
                raise ValueError("automatic selection cannot pin a tool")
        elif self.tool_id is None:
            raise ValueError("required and preferred constraints must identify a tool")
        return self


class ToolCheck(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    selected: Capability | None = None
    reason: ToolReason | None = None


def requested_tool(text: str) -> ToolConstraint | None:
    """Recognize explicit tool directives before considering the model's proposal."""
    explicit = list(_EXPLICIT_TOOL.finditer(text))
    named = [
        match for match in _NAMED_TOOL.finditer(text)
        if not re.search(
            r"(?:不要|不|禁止|禁用|\bnot|\bdon't|\bnever)\s*$",
            text[max(0, match.start() - 12):match.start()],
            re.IGNORECASE,
        )
    ]
    found = max((*explicit, *named), key=lambda item: item.start(), default=None)
    if found is None:
        return None
    name = found["tool"]
    return ToolConstraint(
        mode="preferred" if found.groupdict().get("preferred") else "required",
        tool_id=name if name.startswith("mcp.") else name.lower(),
        version=found["version"],
    )


def _check_candidate(
    capability: Capability | None, constraint: ToolConstraint, input_kind: InputKind,
    *, workflow_only: bool = False,
) -> ToolReason | None:
    if capability is None:
        return "TOOL_UNKNOWN"
    if constraint.revision is not None and capability.revision != constraint.revision:
        return "TOOL_REVISION_CHANGED"
    if capability.status in {"planned", "unavailable"}:
        return "TOOL_UNAVAILABLE"
    if constraint.version is not None and capability.version != constraint.version:
        return "TOOL_VERSION_UNAVAILABLE"
    if capability.status != "verified":
        return "TOOL_NOT_VERIFIED"
    if workflow_only and capability.dispatch != "workflow":
        return "TOOL_UNAVAILABLE"
    if input_kind not in capability.input_kinds:
        return "TOOL_INPUT_UNSUPPORTED"
    return None


def check_tool(
    catalog: CapabilityCatalog, constraint: ToolConstraint, input_kind: InputKind,
    *, workflow_only: bool = False,
) -> ToolCheck:
    preferred = catalog.get(constraint.tool_id or BUILTIN_TOOL)
    reason = _check_candidate(preferred, constraint, input_kind, workflow_only=workflow_only)
    if reason is None:
        return ToolCheck(selected=preferred)
    if constraint.mode == "preferred" and reason != "TOOL_REVISION_CHANGED":
        fallback = catalog.get(BUILTIN_TOOL)
        if _check_candidate(fallback, ToolConstraint(mode="auto"), input_kind) is None:
            return ToolCheck(selected=fallback, reason=reason)
    return ToolCheck(reason=reason)
