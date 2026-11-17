"""Evaluation result management; these endpoints never call a provider."""

import json
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.live_evaluation_routes import router as live_router
from bioagent.control_center.evaluations import EvaluationError

router = APIRouter(prefix="/evaluations")
router.include_router(live_router)
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]


class RagPreflight(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: dict[str, Any]
    split: Literal["development", "heldout", "all"] = "development"


class ReportImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["rag", "agent"]
    dataset: dict[str, Any]
    report: dict[str, Any]


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1, strict=True)
    scores: dict[str, Annotated[float, Field(strict=True, allow_inf_nan=False)] | None]


@router.get("")
def evaluations(
    deps: Deps,
    target: Literal["rag", "agent"] | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    return deps.evaluations.list(target, limit, offset)


@router.post("/rag-preflight", status_code=201)
def rag_preflight(payload: RagPreflight, deps: Deps) -> dict[str, Any]:
    return deps.evaluations.rag_preflight(payload.dataset, payload.split)


@router.post("/agent-baseline", status_code=201)
def agent_baseline(deps: Deps) -> dict[str, Any]:
    try:
        return deps.evaluations.agent_baseline()
    except (FileNotFoundError, ValueError) as error:
        raise EvaluationError("EVALUATION_FIXTURE_UNAVAILABLE") from error


@router.post("/import", status_code=201)
def import_report(payload: ReportImport, deps: Deps) -> dict[str, Any]:
    if payload.target == "rag":
        return deps.evaluations.import_rag(payload.dataset, payload.report)
    return deps.evaluations.import_agent(payload.dataset, payload.report)


@router.get("/example")
def example() -> dict[str, Any]:
    path = Path(__file__).resolve().parents[3] / "evals/literature/example.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]
    except (OSError, ValueError) as error:
        raise EvaluationError("EVALUATION_FIXTURE_UNAVAILABLE") from error


@router.get("/compare")
def compare(deps: Deps, left: UUID, right: UUID) -> dict[str, Any]:
    return deps.evaluations.compare(str(left), str(right))


@router.get("/{identity}")
def detail(identity: UUID, deps: Deps) -> dict[str, Any]:
    return deps.evaluations.get(str(identity))


@router.get("/{identity}/export")
def export(identity: UUID, deps: Deps) -> JSONResponse:
    return JSONResponse(
        deps.evaluations.get(str(identity)),
        headers={
            "Content-Disposition": f'attachment; filename="evaluation-{identity}.json"',
            "Cache-Control": "no-store",
        },
    )


@router.patch("/{identity}/scores/{question_id}")
def score(identity: UUID, question_id: str, payload: ScoreRequest, deps: Deps) -> dict[str, Any]:
    return deps.evaluations.score(
        str(identity), question_id, payload.scores, payload.expected_revision
    )
