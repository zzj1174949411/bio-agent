"""Validated, immutable data contracts for local Skills."""

from collections.abc import Iterable
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

_HASH_PATTERN = r"^[0-9a-f]{64}$"


class SkillReferenceSnapshot(BaseModel):
    """Literal content from one resolved local reference file."""

    model_config = ConfigDict(frozen=True)

    relative_path: str = Field(min_length=1, max_length=512)
    content: str
    sha256: str = Field(pattern=_HASH_PATTERN)


class SkillSnapshot(BaseModel):
    """The immutable instruction payload bound to an enabled Skill hash."""

    model_config = ConfigDict(frozen=True)

    skill_id: UUID
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    content: str
    entry_hash: str = Field(pattern=_HASH_PATTERN)
    references: tuple[SkillReferenceSnapshot, ...]
    sha256: str = Field(pattern=_HASH_PATTERN)
    granted_tools: frozenset[str]


class SkillRecord(BaseModel):
    """Directory metadata, without instruction text, safe for model selection."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=2000)
    root_id: str = Field(min_length=1, max_length=200)
    relative_path: str = Field(min_length=1, max_length=512)
    sha256: str = Field(pattern=_HASH_PATTERN)
    enabled: bool = False
    requested_tools: frozenset[str] | None = None

    @field_validator("name", "description", "root_id", "relative_path")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("SKILL_INVALID")
        return value

    @field_validator("requested_tools", mode="before")
    @classmethod
    def validate_tools(cls, value: object) -> frozenset[str] | None:
        if value is None:
            return None
        if isinstance(value, str) or not isinstance(value, Iterable):
            raise ValueError("SKILL_INVALID")
        tools = frozenset(value)
        if not all(isinstance(tool, str) and tool.strip() for tool in tools):
            raise ValueError("SKILL_INVALID")
        return tools


class SkillScanError(BaseModel):
    """A display-safe validation error for one candidate Skill."""

    model_config = ConfigDict(frozen=True)

    relative_path: str = Field(min_length=1, max_length=512)
    code: str = Field(min_length=1, max_length=100)


class SkillScan(BaseModel):
    """A scan result retains safe records while reporting rejected candidates."""

    model_config = ConfigDict(frozen=True)

    records: tuple[SkillRecord, ...] = ()
    errors: tuple[SkillScanError, ...] = ()
