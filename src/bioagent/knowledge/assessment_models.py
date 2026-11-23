"""Portable reference questions and bounded assessment submission."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from bioagent.knowledge.models import Record

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4096)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
RequestMode = Literal["import", "ingest", "indexed"]


class Anchor(Record):
    source_sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    page: int = Field(ge=1, le=200, strict=True)
    quote: Text | None = None


class Question(Record):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    question: Text
    reference_answer: Text | None = None
    reference_claims: tuple[Text, ...] = Field(default=(), max_length=20)
    answerable: Annotated[bool, Field(strict=True)] | None = None
    category: Short | None = None
    evidence: tuple[Anchor, ...] = Field(default=(), max_length=20)

    @model_validator(mode="after")
    def references(self) -> "Question":
        if self.answerable is not False and not (self.reference_answer or self.reference_claims):
            raise ValueError("REFERENCE_REQUIRED")
        return self


class Dataset(Record):
    schema_version: Literal["knowledge-assessment.v1"]
    name: Short
    questions: tuple[Question, ...] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_questions(self) -> "Dataset":
        n = len(self.questions)
        if len({q.id for q in self.questions}) != n or len(
            {q.question.casefold() for q in self.questions}
        ) != n:
            raise ValueError("DUPLICATE_QUESTION")
        return self


class Budget(Record):
    calls: int = Field(ge=0, le=40, strict=True)
    input_bytes: int = Field(ge=0, le=2_560_000, strict=True)
    output_tokens: int = Field(ge=0, le=80_000, strict=True)
    per_input_bytes: int = Field(default=32000, ge=1000, le=64000, strict=True)
    per_output_tokens: int = Field(default=1000, ge=1, le=2000, strict=True)


class Submission(Record):
    mode: RequestMode
    base_id: UUID
    request_id: UUID
    dataset_id: UUID | None = None
    document_ids: tuple[UUID, ...] = Field(default=(), max_length=4)
    generate_model_id: UUID | None = None
    judge_model_id: UUID | None = None
    budget: Budget | None = None

    @model_validator(mode="after")
    def coherent(self) -> "Submission":
        if bool(self.document_ids) != (self.mode == "indexed") or len(set(
            self.document_ids
        )) != len(self.document_ids):
            raise ValueError("DOCUMENT_SELECTION_INVALID")
        if self.mode == "ingest":
            if any((self.dataset_id, self.generate_model_id, self.judge_model_id, self.budget)):
                raise ValueError("INGEST_OPTIONS_INVALID")
        elif self.dataset_id is None or self.budget is None:
            raise ValueError("ASSESSMENT_OPTIONS_REQUIRED")
        if self.judge_model_id is not None and self.generate_model_id is None:
            raise ValueError("GENERATION_MODEL_REQUIRED")
        return self
