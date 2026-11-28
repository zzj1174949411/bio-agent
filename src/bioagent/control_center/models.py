"""Metadata-only monitoring contracts; no executable inputs or source content."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from bioagent.domain.progress import TaskProgress

SourceId = Literal["bioagent", "rag", "research", "workflow"]
Status = Literal[
    "PREPARING", "WAITING", "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN"
]
STATUSES: tuple[Status, ...] = (
    "PREPARING", "WAITING", "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED", "UNKNOWN"
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TaskSummary(Record):
    id: str
    source_id: SourceId
    native_id: str
    kind: Literal["analysis", "document", "research", "workflow"]
    raw_status: str
    status: Status
    stage: str
    title: str | None = Field(default=None, max_length=400)
    project_id: str | None = None
    conversation_id: str | None = None
    project_title: str | None = None
    conversation_title: str | None = None
    progress: TaskProgress | None = None
    artifact_count: int | None = Field(default=None, ge=0)
    updated_at: datetime | None
    started_at: datetime | None = None
    qc_status: Literal["PASS", "WARN", "FAIL"] | None = None
    evidence_status: Literal["VERIFIED", "INDEX_ONLY", "INVALID", "SOURCE_RECORD"]

    @field_validator("updated_at", "started_at")
    @classmethod
    def timezone_required(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value


class SourceBatch(Record):
    tasks: tuple[TaskSummary, ...] = ()
    issue_count: int = Field(default=0, ge=0)


class SourceSummary(Record):
    id: SourceId
    label: str
    availability: Literal["AVAILABLE", "DEGRADED", "UNAVAILABLE"]
    observed_at: datetime
    truncated: bool = False
    issue_count: int = 0
    error_code: Literal["SOURCE_UNAVAILABLE"] | None = None


class ControlSnapshot(Record):
    observed_at: datetime
    sources: tuple[SourceSummary, ...]
    tasks: tuple[TaskSummary, ...]
    counts: dict[Status, int]
