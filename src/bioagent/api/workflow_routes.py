"""Research capability and approved workflow run endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.workbench_owner import require_local_conversation
from bioagent.workflows.capabilities import Capability, InputKind
from bioagent.workflows.constraints import ToolCheck, ToolConstraint, check_tool
from bioagent.workflows.models import (
    DatasetInput,
    Digest,
    WorkflowDraft,
    WorkflowEvent,
    WorkflowRun,
)

router = APIRouter(prefix="/api/v1/workflows", tags=["Workflow capabilities"])
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]


class CapabilityList(BaseModel):
    items: tuple[Capability, ...]


class ToolCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    constraint: ToolConstraint
    input_kind: InputKind = "raw_counts"
    conversation_id: UUID | None = None


@router.get("/capabilities")
def capabilities(deps: Deps) -> CapabilityList:
    return CapabilityList(items=deps.capabilities.list())


@router.post("/tool-check")
def validate_tool(request: ToolCheckRequest, deps: Deps) -> ToolCheck:
    selected_evidence: tuple[UUID, ...] = ()
    if request.conversation_id is not None:
        conversation = require_local_conversation(deps.workbench, request.conversation_id)
        selected_evidence = conversation.selected_evidence_bundle_ids
    if not set(request.constraint.method_evidence).issubset(selected_evidence):
        raise HTTPException(status_code=422, detail="METHOD_EVIDENCE_NOT_SELECTED")
    return check_tool(deps.capabilities, request.constraint, request.input_kind)


class CreateWorkflow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: WorkflowDraft
    conversation_id: UUID | None = None


class WorkflowRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1, strict=True)


class WorkflowApproval(WorkflowRevision):
    sha256: Digest


class WorkflowAmendment(CreateWorkflow, WorkflowRevision):
    pass


def _validate_workflow_evidence(request: CreateWorkflow, deps: Deps) -> None:
    selected: tuple[UUID, ...] = ()
    if request.conversation_id is not None:
        conversation = require_local_conversation(deps.workbench, request.conversation_id)
        selected = conversation.selected_evidence_bundle_ids
        datasets = {
            dataset for message in deps.workbench.context_messages(conversation.id)
            if message.role == "user" for dataset in message.dataset_ids
        }
        if any(
            isinstance(step.input, DatasetInput) and step.input.dataset_id not in datasets
            for step in request.draft.steps
        ):
            raise HTTPException(status_code=422, detail="DATASET_NOT_SELECTED")
    if any(not set(step.tool.method_evidence).issubset(selected) for step in request.draft.steps):
        raise HTTPException(status_code=422, detail="METHOD_EVIDENCE_NOT_SELECTED")


@router.post("/runs", status_code=201)
def create_workflow(request: CreateWorkflow, deps: Deps) -> WorkflowRun:
    _validate_workflow_evidence(request, deps)
    return deps.workflows.create(request.draft, conversation_id=request.conversation_id)


@router.get("/conversations/{identity}/latest")
def latest_workflow(identity: UUID, deps: Deps) -> WorkflowRun | None:
    require_local_conversation(deps.workbench, identity)
    return deps.workflows.store.latest(identity)


@router.get("/runs/{identity}")
def read_workflow(identity: UUID, deps: Deps, revision: int | None = None) -> WorkflowRun:
    return deps.workflows.store.read(identity, revision=revision)


@router.get("/runs/{identity}/events")
def workflow_events(identity: UUID, deps: Deps, after: int = 0) -> tuple[WorkflowEvent, ...]:
    return deps.workflows.store.events(identity, after=after)


@router.post("/runs/{identity}/approve")
def approve_workflow(identity: UUID, request: WorkflowApproval, deps: Deps) -> WorkflowRun:
    return deps.workflows.approve(identity, request.revision, request.sha256)


@router.post("/runs/{identity}/advance")
def advance_workflow(identity: UUID, request: WorkflowRevision, deps: Deps) -> WorkflowRun:
    return deps.workflows.advance(identity, request.revision)


@router.post("/runs/{identity}/cancel")
def cancel_workflow(identity: UUID, request: WorkflowRevision, deps: Deps) -> WorkflowRun:
    return deps.workflows.cancel(identity, request.revision)


@router.post("/runs/{identity}/revise")
def revise_workflow(identity: UUID, request: WorkflowAmendment, deps: Deps) -> WorkflowRun:
    current = deps.workflows.store.read(identity)
    if current.conversation_id != request.conversation_id:
        raise HTTPException(status_code=404, detail="WORKFLOW_NOT_FOUND")
    _validate_workflow_evidence(request, deps)
    return deps.workflows.revise(identity, request.revision, request.draft)
