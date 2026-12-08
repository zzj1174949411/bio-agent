"""Local read adapters. Never submit jobs or read document/model content."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import JsonValue

from bioagent.api.control_center_knowledge_routes import router as knowledge_router
from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.evaluation_routes import router as evaluation_router
from bioagent.api.routes import list_runs
from bioagent.api.usage_routes import router as usage_router
from bioagent.control_center.models import ControlSnapshot, SourceBatch, TaskSummary
from bioagent.control_center.service import build_snapshot, normalize_status
from bioagent.domain.progress import ProgressStep, TaskProgress
from bioagent.services.research import PaperPlan, ResearchRun
from bioagent.services.research_papers import read_paper
from bioagent.workbench.models import WorkbenchError

router = APIRouter(prefix="/api/v1/control-center", tags=["Control center"])
router.include_router(knowledge_router)
router.include_router(usage_router)
router.include_router(evaluation_router)
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]

_METHODS = {
    "edger": "edgeR 差异表达", "limma-voom": "limma-voom 差异表达",
    "batch": "批次效应校正", "pathway": "ORA 通路富集", "scrna": "Seurat 单细胞分析",
    "spatial": "Visium 空间转录组分析", "proteomics": "limma 蛋白差异丰度",
    "genome": "VCF 变异质控",
}
_STAGES = {
    "DRAFT": "准备分析计划", "VALIDATING": "校验分析输入", "AWAITING_APPROVAL": "等待人工审批",
    "APPROVED": "已批准，等待派发步骤", "QUEUED": "等待后台执行",
    "RUNNING": "执行分析，分步进度尚未记录", "COMPLETED": "报告与产物已生成",
    "FAILED": "分析失败", "VALIDATION_FAILED": "输入校验失败", "INTERRUPTED": "执行已中断",
    "CANCELLED": "任务已取消", "NEEDS_REVIEW": "等待核验执行记录",
    "PARSING": "解析文献", "INDEXING": "生成并登记检索索引",
    "PARSED": "文献解析完成，等待索引", "READY": "文献解析及索引已就绪",
}


def _context(
    deps: DependencyContainer, identity: UUID | None
) -> tuple[str | None, str | None, str | None, str | None]:
    if identity is None:
        return None, None, None, None
    try:
        chat = deps.workbench.get_conversation(identity)
        project = deps.workbench.get_project(chat.project_id)
        return str(project.id), str(chat.id), project.title, chat.title
    except (WorkbenchError, ValueError):
        return None, None, None, None


def _run_chat_id(state: dict[str, JsonValue]) -> UUID | None:
    agent_ctx = state.get("agent_context")
    if isinstance(agent_ctx, dict):
        cid = agent_ctx.get("conversation_id")
        if isinstance(cid, str):
            try:
                return UUID(cid)
            except ValueError:
                return None
    return None


def _stage(status: str, progress: TaskProgress | None = None) -> str:
    if progress is not None:
        active = next((step for step in progress.steps if step.state in {
            "STARTING", "RUNNING", "FAILED", "INTERRUPTED", "NEEDS_REVIEW",
        }), None)
        if active is not None:
            return active.title
    return _STAGES.get(status, "执行记录待核验")


def _research_title(run: ResearchRun) -> str:
    if isinstance(run.plan, PaperPlan):
        paper = read_paper(run.plan.paper_id)
        return f"论文逐图复现 · {paper.citation}"
    title = _METHODS[run.plan.kind]
    numerator = getattr(run.plan, "numerator", None)
    denominator = getattr(run.plan, "denominator", None)
    if numerator and denominator:
        title += f" · {numerator} 相对 {denominator}"
    return title


def _analysis_title(state: dict[str, JsonValue]) -> str:
    plan = state.get("plan")
    comparison = plan.get("comparison") if isinstance(plan, dict) else None
    if isinstance(comparison, dict):
        numerator, denominator = comparison.get("numerator"), comparison.get("denominator")
        if isinstance(numerator, str) and isinstance(denominator, str):
            return f"DESeq2 差异表达 · {numerator} 相对 {denominator}"
    return "DESeq2 差异表达分析"


def read_runs(deps: DependencyContainer) -> SourceBatch:
    result = list_runs(deps)
    tasks = []
    for item in result.runs:
        state = deps.run_repository.read(item.run_id)
        project_id, chat_id, project, chat = _context(deps, _run_chat_id(state))
        tasks.append(TaskSummary(
            id=f"bioagent:{item.run_id}", source_id="bioagent", native_id=item.run_id,
            kind="analysis", raw_status=item.status.value,
            status=normalize_status("bioagent", item.status.value, item.evidence_status),
            title=_analysis_title(state),
            project_id=project_id, conversation_id=chat_id,
            project_title=project, conversation_title=chat,
            stage=_stage(item.status.value),
            updated_at=item.index_updated_at,
            qc_status=item.qc_status.value if item.qc_status else None,
            evidence_status=item.evidence_status,
        ))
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
            title=f"文献处理 · {row['filename']}", project_title=row["base_name"],
            stage=_stage(raw), updated_at=row["updated_at"], evidence_status="SOURCE_RECORD",
        ))
    return SourceBatch(tasks=tuple(tasks), issue_count=sum(t.status == "UNKNOWN" for t in tasks))


def read_research(deps: DependencyContainer) -> SourceBatch:
    tasks = []
    for run in deps.research.monitor_runs():
        project_id, chat_id, project, chat = _context(deps, run.chat)
        tasks.append(TaskSummary(
            id=f"research:{run.id}", source_id="research", native_id=str(run.id),
            kind="research", raw_status=run.status,
            status=normalize_status("research", run.status, "SOURCE_RECORD"),
            title=_research_title(run),
            project_id=project_id, conversation_id=chat_id,
            project_title=project, conversation_title=chat,
            stage=_stage(run.status, run.progress), progress=run.progress,
            artifact_count=len(run.artifacts) if run.status == "COMPLETED" else None,
            started_at=run.progress.steps[0].started_at if run.progress else None,
            updated_at=run.progress.updated_at if run.progress else (
                run.finished_at or run.approved_at or run.created_at
            ),
            evidence_status="SOURCE_RECORD",
        ))
    return SourceBatch(tasks=tuple(tasks), issue_count=sum(t.status == "UNKNOWN" for t in tasks))


def read_workflows(deps: DependencyContainer) -> SourceBatch:
    tasks = []
    for run in deps.workflows.store.monitor_runs():
        project_id, chat_id, project, chat = _context(deps, run.conversation_id)
        state = {step.step_id: step for step in run.steps}
        progress = TaskProgress(steps=tuple(
            ProgressStep(id=entry.step.id, title=entry.step.title, state=state[entry.step.id].state)
            for entry in run.plan.steps
        ), updated_at=run.updated_at)
        tasks.append(TaskSummary(
            id=f"workflow:{run.id}", source_id="workflow", native_id=str(run.id),
            kind="workflow", raw_status=run.status,
            status=normalize_status("workflow", run.status, "SOURCE_RECORD"),
            title=run.title,
            project_id=project_id, conversation_id=chat_id,
            project_title=project, conversation_title=chat,
            progress=progress,
            stage=_stage(run.status, progress), updated_at=run.updated_at,
            evidence_status="SOURCE_RECORD",
        ))
    return SourceBatch(tasks=tuple(tasks), issue_count=sum(t.status == "UNKNOWN" for t in tasks))


@router.get("/snapshot", response_model=ControlSnapshot)
def snapshot(deps: Deps) -> ControlSnapshot:
    return build_snapshot({
        "bioagent": lambda: read_runs(deps), "rag": lambda: read_rag(deps),
        "research": lambda: read_research(deps), "workflow": lambda: read_workflows(deps),
    })
