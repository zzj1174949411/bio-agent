"""Bounded server-resolved evidence capabilities."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from bioagent.knowledge.models import Record
from bioagent.knowledge.retrieval_models import LocalEvidence, SourceSpan


class BundleCreate(Record):
    turn_id: UUID
    ask_id: UUID
    chunk_ids: tuple[UUID, ...] = Field(min_length=1, max_length=6)


class BundleItem(Record):
    reference: LocalEvidence
    source_sha256: str
    sources: tuple[SourceSpan, ...]
    quote: str
    context: str
    section: tuple[str, ...]


class EvidenceBundle(Record):
    schema_version: Literal["evidence-bundle.v1"] = "evidence-bundle.v1"
    id: UUID
    created_at: str
    conversation_id: UUID
    turn_id: UUID
    ask_id: UUID
    snapshot: dict[str, Any]
    items: tuple[BundleItem, ...]
    selection_audit: dict[str, Any]
    sha256: str


class SourceNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    body: str = Field(max_length=16000)
    kind: Literal["source_comment", "research"]
    conversation_id: UUID
    bundle_id: UUID | None = None
    chunk_id: UUID | None = None
    turn_id: UUID | None = None
    ask_id: UUID | None = None
    run_id: UUID | None = None
