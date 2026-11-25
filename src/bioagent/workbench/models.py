"""Persisted workbench records; no model clients or analysis execution here."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator

from bioagent.knowledge.snapshots import WikiSnapshot
from bioagent.models.diagnostics import ModelDiagnostic
from bioagent.models.jev import JevModel, JevProbabilities

Title = Annotated[str, Field(min_length=1, max_length=200)]
EventKind = Literal[
    "harness.step.started",
    "harness.step.completed",
    "harness.tool.started",
    "harness.tool.completed",
    "harness.review.completed",
    "turn.started",
    "context.updated",
    "route.updated",
    "message.delta",
    "message.completed",
    "action.started",
    "action.completed",
    "action.failed",
    "input.required",
    "run.updated",
    "research.prepared",
    "geo.source",
    "geo.import_suggested",
    "geo.updated",
    "geo.search.updated",
    "geo.search.selected",
    "turn.completed",
    "turn.failed",
    "turn.cancelled",
    "knowledge.updated",
]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class TimedRecord(Record):
    created_at: datetime
    updated_at: datetime


class Project(TimedRecord):
    id: UUID
    title: Title
    archived: bool = False
    deleted: bool = False

    @field_validator("title")
    @classmethod
    def nonblank_title(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("title must not be blank")
        return value


class Conversation(Project):
    agent_instructions: str = ""
    instructions_revision: int = Field(default=0, ge=0)
    selected_evidence_bundle_ids: tuple[UUID, ...] = Field(default=(), max_length=4)
    project_id: UUID
    selected_profile_id: UUID | None = None
    geo_source_id: UUID | None = None
    geo_search_id: UUID | None = None
    selected_knowledge_base_ids: tuple[UUID, ...] = Field(default=(), max_length=16)
    knowledge_mode: Literal["rag", "hybrid"] = "rag"

    @field_validator("agent_instructions")
    @classmethod
    def bounded_instructions(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 8192:
            raise ValueError("INSTRUCTIONS_TOO_LARGE")
        return value


class TurnStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING_USER = "WAITING_USER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class TurnModelSnapshot(Record):
    """Only non-credential execution settings; profile management belongs to task 17."""

    provider: Literal["deepseek", "openai_compatible", "ollama"]
    model: str = Field(min_length=1)
    base_url: str = Field(min_length=1, max_length=2048)
    revision: int = Field(ge=1)
    structured_method: Literal["function_calling", "json_schema"]
    thinking: str = Field(min_length=1)


class WorkbenchError(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class PendingInput(Record):
    request_id: UUID
    revision: int = Field(ge=1)
    question: str = Field(min_length=1, max_length=4096)


Route = Literal[
    "llm", "rag", "chat_memory", "controlled", "rag_then_workflow", "clarify",
    "legacy_actions", "geo_selection", "resume", "not_dispatched",
]


class TurnRouting(Record):
    route: Route | None = None
    source: Literal["jev", "legacy", "deterministic"]
    reason_code: str
    question_version: str | None = None
    policy_version: str | None = None
    config_revision: int | None = None
    requested_model: JevModel | None = None
    actual_model: JevModel | None = None
    probabilities: JevProbabilities | None = None
    deferred: tuple[Literal["personal_memory", "execution"], ...] = ()
    workflow_status: Literal[
        "pending_evidence", "pending_plan", "awaiting_approval", "blocked", "cancelled",
    ] | None = None


class Turn(TimedRecord):
    harness_version: Literal["legacy", "v2"] = "legacy"
    agent_instructions: str = ""
    instructions_revision: int = Field(default=0, ge=0)
    frozen_evidence_bundle_ids: tuple[UUID, ...] = Field(default=(), max_length=4)
    id: UUID
    conversation_id: UUID
    client_request_id: UUID
    status: TurnStatus = TurnStatus.QUEUED
    model_snapshot: TurnModelSnapshot | None = None
    run_id: UUID | None = None
    error_code: str | None = None
    diagnostic: ModelDiagnostic | None = None
    profile_id: UUID | None = None
    requested_profile_id: UUID | None = None
    cancel_requested: bool = False
    input_revision: int = 0
    recovery_revision: int = 0
    resumable: bool = False
    pending_input: PendingInput | None = None
    action_count: int = Field(default=0, ge=0, le=8)
    active_seconds: float = Field(default=0.0, ge=0.0, le=120.0)
    pending_tool_call: dict[str, JsonValue] | None = None
    knowledge_base_ids: tuple[UUID, ...] = ()
    knowledge_revisions: tuple[UUID, ...] = ()
    knowledge_mode: Literal["rag", "hybrid"] = "rag"
    knowledge_wiki_snapshot: tuple[WikiSnapshot, ...] = ()
    knowledge_ask_id: UUID | None = None
    routing: TurnRouting | None = None
    derived_method_evidence_id: UUID | None = None


class Message(TimedRecord):
    id: UUID
    conversation_id: UUID
    turn_id: UUID
    role: Literal["user", "assistant"]
    content: str
    dataset_ids: tuple[UUID, ...] = ()
    partial: bool = False
    knowledge_ask_id: UUID | None = None
    knowledge_base_ids: tuple[UUID, ...] = ()
    context_only: bool = False
    context_kind: Literal["chat", "tool_result", "skill"] = "chat"

    @field_validator("content")
    @classmethod
    def bounded_content(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 16 * 1024:
            raise ValueError("MESSAGE_TOO_LARGE")
        return value


class Event(TimedRecord):
    conversation_id: UUID
    seq: int = Field(ge=1)
    turn_id: UUID
    kind: EventKind
    payload: dict[str, JsonValue]


class Page[T](Record):
    items: tuple[T, ...]
    next_cursor: str | None = None
