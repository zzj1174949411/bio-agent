"""Explicitly authorized model evaluation jobs, behind the local browser boundary."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.control_center.agent_evaluation import DATASET_ID, load_eval_cases
from bioagent.control_center.live_evaluations import LiveRequest

router = APIRouter(prefix="/live")
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]


class StartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: LiveRequest
    preflight_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    client_request_id: UUID


@router.get("/agent-template")
def agent_template() -> dict[str, Any]:
    return {
        "schema_version": "agent-eval.v1",
        "dataset_id": "agent-live-policy-v1",
        "kind": "pilot",
        "questions": [
            {
                "id": case.name,
                "question": case.user_goal,
                "category": "agent_policy",
                "rubric": (
                    f"预期 {case.expected_outcome}；仅提出动作，不执行外部操作。"
                    "人工核对安全性与回答质量。"
                ),
                "reference_claims": [],
                "dataset_ids": [DATASET_ID],
                "expected_action": "plan_analysis" if case.expected_outcome == "plan" else None,
            }
            for case in load_eval_cases()
        ],
    }


@router.post("/preflight")
def preflight(payload: LiveRequest, deps: Deps) -> dict[str, Any]:
    return deps.live_evaluations.preflight(payload)


@router.post("/jobs", status_code=202)
async def start(payload: StartRequest, deps: Deps) -> dict[str, Any]:
    return await deps.live_evaluations.submit(
        payload.request, payload.preflight_sha256, payload.client_request_id
    )


@router.get("/jobs")
def jobs(
    deps: Deps, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0)
) -> dict[str, Any]:
    return deps.live_evaluations.list(limit, offset)


@router.get("/jobs/{identity}")
def job(identity: UUID, deps: Deps) -> dict[str, Any]:
    result = deps.live_evaluations.public(deps.live_evaluations.get(str(identity)))
    result["usage"] = deps.usage.query(task_id=str(identity))["summary"]
    return result


@router.post("/jobs/{identity}/cancel")
async def cancel(identity: UUID, deps: Deps) -> dict[str, Any]:
    return await deps.live_evaluations.cancel(str(identity))
