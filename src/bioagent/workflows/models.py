"""Approved workflow plans and durable step records."""

from datetime import datetime
from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from bioagent.domain.plans import AnalysisOptions, Comparison
from bioagent.extensions.policy import arguments_hash
from bioagent.workflows.constraints import ToolConstraint

StepId = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
OutputKind = Literal["table", "figure", "report", "qc"]
StepState = Literal[
    "PENDING", "STARTING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED", "NEEDS_REVIEW",
]
WorkflowStatus = Literal[
    "AWAITING_APPROVAL", "APPROVED", "RUNNING", "COMPLETED", "FAILED", "CANCELLED", "NEEDS_REVIEW",
]


class WorkflowConflict(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DatasetInput(_Record):
    kind: Literal["raw_counts"]
    dataset_id: UUID


class ArtifactInput(_Record):
    kind: OutputKind
    step_id: StepId
    output_id: StepId


class OutputExpectation(_Record):
    id: StepId
    kind: OutputKind
    name: str = Field(pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,119}$")


class WorkflowStep(_Record):
    id: StepId
    title: str = Field(min_length=1, max_length=200)
    task: Literal["bulk_differential_expression"] = "bulk_differential_expression"
    depends_on: tuple[StepId, ...] = Field(default=(), max_length=16)
    input: Annotated[DatasetInput | ArtifactInput, Field(discriminator="kind")]
    tool: ToolConstraint
    comparison: Comparison
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)
    outputs: tuple[OutputExpectation, ...] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def unique_dependencies_and_outputs(self) -> Self:
        if len(self.depends_on) != len(set(self.depends_on)):
            raise ValueError("duplicate dependency")
        if len(self.outputs) != len({item.id for item in self.outputs}):
            raise ValueError("duplicate output")
        return self


class WorkflowDraft(_Record):
    title: str = Field(min_length=1, max_length=200)
    steps: tuple[WorkflowStep, ...] = Field(min_length=1, max_length=16)

    def topological_order(self) -> tuple[str, ...]:
        try:
            return tuple(TopologicalSorter({
                step.id: step.depends_on for step in self.steps
            }).static_order())
        except CycleError as error:
            raise ValueError("workflow dependencies form a cycle") from error

    @model_validator(mode="after")
    def validate_graph(self) -> Self:
        by_id = {step.id: step for step in self.steps}
        if len(by_id) != len(self.steps):
            raise ValueError("duplicate workflow step")
        for step in self.steps:
            if not set(step.depends_on).issubset(by_id):
                raise ValueError("unknown workflow dependency")
            if isinstance(step.input, ArtifactInput):
                if step.input.step_id not in step.depends_on:
                    raise ValueError("artifact must be from a direct dependency")
                producer = by_id[step.input.step_id]
                if not any(
                    output.id == step.input.output_id and output.kind == step.input.kind
                    for output in producer.outputs
                ):
                    raise ValueError("missing artifact or incompatible input kind")
        self.topological_order()
        return self


class PreparedStep(_Record):
    step: WorkflowStep
    tool_id: str
    tool_revision: Digest
    tool_version: str | None = None
    input_hashes: tuple[Digest, Digest]


def plan_digest(title: str, steps: tuple[PreparedStep, ...]) -> str:
    return arguments_hash({
        "title": title, "steps": [item.model_dump(mode="json") for item in steps],
    })


class PreparedPlan(_Record):
    title: str
    steps: tuple[PreparedStep, ...]
    sha256: Digest

    @model_validator(mode="after")
    def verify_digest(self) -> Self:
        if self.sha256 != plan_digest(self.title, self.steps):
            raise ValueError("workflow plan digest mismatch")
        return self


class ArtifactReference(_Record):
    output_id: StepId
    run_id: UUID
    artifact_id: Digest
    sha256: Digest


class StepRun(_Record):
    step_id: StepId
    state: StepState = "PENDING"
    child_run_id: UUID | None = None
    artifacts: tuple[ArtifactReference, ...] = ()
    qc_status: Literal["PASS", "WARN", "FAIL"] | None = None
    error_code: str | None = None
    reused_from_revision: int | None = None


class WorkflowRun(_Record):
    id: UUID
    conversation_id: UUID | None = None
    title: str
    revision: int = Field(ge=1)
    state_version: int = Field(ge=1)
    plan: PreparedPlan
    steps: tuple[StepRun, ...]
    approved_at: datetime | None = None
    cancel_requested: bool = False
    updated_at: datetime
    verify_method_evidence: bool = False

    @classmethod
    def new(
        cls, identity: UUID, plan: PreparedPlan, stamp: datetime, *,
        revision: int = 1, conversation_id: UUID | None = None,
        verify_method_evidence: bool = False,
    ) -> Self:
        return cls(
            id=identity, title=plan.title, revision=revision, state_version=1, plan=plan,
            steps=tuple(StepRun(step_id=entry.step.id) for entry in plan.steps),
            updated_at=stamp, conversation_id=conversation_id,
            verify_method_evidence=verify_method_evidence,
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def approved(self) -> bool:
        return self.approved_at is not None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def status(self) -> WorkflowStatus:
        states = {step.state for step in self.steps}
        if "NEEDS_REVIEW" in states:
            return "NEEDS_REVIEW"
        if {"STARTING", "RUNNING"} & states:
            return "RUNNING"
        if self.cancel_requested or "CANCELLED" in states:
            return "CANCELLED"
        if not self.approved:
            return "AWAITING_APPROVAL"
        if "FAILED" in states:
            return "FAILED"
        if states == {"COMPLETED"}:
            return "COMPLETED"
        return "APPROVED"


class WorkflowEvent(_Record):
    seq: int
    revision: int
    kind: str
    step_id: str | None
    at: datetime
