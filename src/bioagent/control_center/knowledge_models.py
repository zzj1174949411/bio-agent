"""Public catalog metadata. These records do not certify source/semantic integrity."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from bioagent.control_center.models import Record

DocumentStatus = Literal[
    "QUEUED", "PARSING", "PARSED", "INDEXING", "READY", "FAILED", "CANCELLED", "UNKNOWN"
]
DOCUMENT_STATUSES: tuple[DocumentStatus, ...] = (
    "QUEUED",
    "PARSING",
    "PARSED",
    "INDEXING",
    "READY",
    "FAILED",
    "CANCELLED",
    "UNKNOWN",
)


class LibrarySummary(Record):
    id: UUID
    name: str
    total: int
    status_counts: dict[DocumentStatus, int]


class IndexTaskSummary(Record):
    id: UUID
    status: Literal["QUEUED", "INDEXING", "READY", "FAILED", "CANCELLED"]
    error_code: str | None
    model_identity: str
    updated_at: datetime


class DocumentSummary(Record):
    id: UUID
    base_id: UUID
    filename: str
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: datetime
    status: DocumentStatus
    current_revision: UUID
    published_revision: UUID | None
    parser_version: str | None
    parse_job_id: UUID | None
    parse_status: DocumentStatus | None
    parse_stage: str | None
    parse_error: str | None
    index_revision: UUID | None
    index_model: str | None
    index_dimension: int | None
    index_record_matches: bool
    index_job: IndexTaskSummary | None
    issues: tuple[
        Literal[
            "INDEX_RECORD_MISMATCH", "PARSE_JOB_MISSING", "INDEX_JOB_INVALID", "STATUS_UNKNOWN"
        ],
        ...,
    ] = ()


class KnowledgeSnapshot(Record):
    observed_at: datetime
    bases: tuple[LibrarySummary, ...]
    bases_truncated: bool
    scope_total: int
    status_counts: dict[DocumentStatus, int]
    filtered_total: int
    items: tuple[DocumentSummary, ...]
    limit: int
    offset: int
