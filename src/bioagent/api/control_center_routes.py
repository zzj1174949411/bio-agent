"""Local read adapters. Never submit jobs or read document/model content."""

from typing import Annotated

from fastapi import APIRouter, Depends

from bioagent.api.control_center_knowledge_routes import router as knowledge_router
from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.evaluation_routes import router as evaluation_router
from bioagent.api.routes import list_runs
from bioagent.api.usage_routes import router as usage_router
from bioagent.control_center.models import ControlSnapshot, SourceBatch, TaskSummary
from bioagent.control_center.service import build_snapshot, normalize_status

router = APIRouter(prefix="/api/v1/control-center", tags=["Control center"])
router.include_router(knowledge_router)
router.include_router(usage_router)
router.include_router(evaluation_router)
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]


def read_runs(deps: DependencyContainer) -> SourceBatch:
    result = list_runs(deps)
    tasks = [
        TaskSummary(
            id=f"bioagent:{item.run_id}", source_id="bioagent", native_id=item.run_id,
            kind="analysis", raw_status=item.status.value,
            status=normalize_status("bioagent", item.status.value, item.evidence_status),
            stage=item.status.value, updated_at=item.index_updated_at,
            qc_status=item.qc_status.value if item.qc_status else None,
            evidence_status=item.evidence_status,
        )
        for item in result.runs
    ]
    known = {item.native_id for item in tasks}
    for issue in result.issues:
        if issue.run_id not in known:
            tasks.append(TaskSummary(
                id=f"bioagent:{issue.run_id}", source_id="bioagent", native_id=issue.run_id,
                kind="analysis", raw_status="UNKNOWN", status="UNKNOWN", stage="UNKNOWN",
                updated_at=None, evidence_status="INVALID",
            ))
            known.add(issue.run_id)
    return SourceBatch(tasks=tuple(tasks), issue_count=len(result.issues))


def read_rag(deps: DependencyContainer) -> SourceBatch:
    tasks = []
    for row in deps.knowledge_service.store.monitor_jobs(limit=501):
        raw = row["document_status"]
        if raw not in {"QUEUED", "PARSING", "PARSED", "INDEXING", "READY", "FAILED", "CANCELLED"}:
            raw = "UNKNOWN"
        tasks.append(TaskSummary(
            id=f"rag:{row['id']}", source_id="rag", native_id=row["id"], kind="document",
            raw_status=raw, status=normalize_status("rag", raw, "SOURCE_RECORD"),
            stage=raw, updated_at=row["updated_at"], evidence_status="SOURCE_RECORD",
        ))
    return SourceBatch(tasks=tuple(tasks), issue_count=sum(t.status == "UNKNOWN" for t in tasks))


def read_research(deps: DependencyContainer) -> SourceBatch:
    tasks = tuple(
        TaskSummary(
            id=f"research:{run.id}", source_id="research", native_id=str(run.id),
            kind="research", raw_status=run.status,
            status=normalize_status("research", run.status, "SOURCE_RECORD"),
            stage=f"{run.plan.kind} / {run.status}",
            updated_at=run.finished_at or run.approved_at or run.created_at,
            evidence_status="SOURCE_RECORD",
        )
        for run in deps.research.monitor_runs()
    )
    return SourceBatch(tasks=tasks, issue_count=sum(t.status == "UNKNOWN" for t in tasks))


def read_workflows(deps: DependencyContainer) -> SourceBatch:
    tasks = tuple(
        TaskSummary(
            id=f"workflow:{run.id}", source_id="workflow", native_id=str(run.id),
            kind="workflow", raw_status=run.status,
            status=normalize_status("workflow", run.status, "SOURCE_RECORD"),
            stage=run.status, updated_at=run.updated_at, evidence_status="SOURCE_RECORD",
        )
        for run in deps.workflows.store.monitor_runs()
    )
    return SourceBatch(tasks=tasks, issue_count=sum(t.status == "UNKNOWN" for t in tasks))


@router.get("/snapshot", response_model=ControlSnapshot)
def snapshot(deps: Deps) -> ControlSnapshot:
    return build_snapshot({
        "bioagent": lambda: read_runs(deps), "rag": lambda: read_rag(deps),
        "research": lambda: read_research(deps), "workflow": lambda: read_workflows(deps),
    })
