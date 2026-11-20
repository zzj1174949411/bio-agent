"""Read-only capabilities and dry-run method selection."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.workbench_owner import require_local_conversation
from bioagent.workflows.capabilities import Capability, InputKind
from bioagent.workflows.constraints import ToolCheck, ToolConstraint, check_tool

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
