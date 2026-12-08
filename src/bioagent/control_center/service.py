"""Source isolation and deterministic status mapping, independent of API/worker code."""

import sqlite3
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from bioagent.control_center.models import (
    STATUSES,
    ControlSnapshot,
    SourceBatch,
    SourceId,
    SourceSummary,
    Status,
    TaskSummary,
)

LABELS: dict[SourceId, str] = {
    "bioagent": "Bio-Agent 分析", "rag": "RAG 文献处理",
    "research": "Bio-Agent 分析流程", "workflow": "Bio-Agent 多步骤工作流",
}
LIMIT = 500
_BIO: dict[str, Status] = {
    "DRAFT": "PREPARING", "VALIDATING": "PREPARING", "AWAITING_APPROVAL": "WAITING",
    "QUEUED": "QUEUED", "RUNNING": "RUNNING", "FAILED": "FAILED",
    "VALIDATION_FAILED": "FAILED", "CANCELLED": "CANCELLED",
}
_RAG: dict[str, Status] = {
    "QUEUED": "QUEUED", "PARSING": "RUNNING", "INDEXING": "RUNNING", "PARSED": "WAITING",
    "READY": "SUCCEEDED", "FAILED": "FAILED", "CANCELLED": "CANCELLED",
}


def normalize_status(source_id: str, raw_status: str, evidence_status: str) -> Status:
    if source_id in {"research", "workflow"}:
        if raw_status == "COMPLETED":
            return "SUCCEEDED" if evidence_status == "SOURCE_RECORD" else "UNKNOWN"
        if raw_status == "APPROVED":
            return "QUEUED"
        return _BIO.get(raw_status, "UNKNOWN")
    if source_id == "bioagent":
        if raw_status == "COMPLETED":
            return "SUCCEEDED" if evidence_status == "VERIFIED" else "UNKNOWN"
        return _BIO.get(raw_status, "UNKNOWN")
    return _RAG.get(raw_status, "UNKNOWN") if source_id == "rag" else "UNKNOWN"


def build_snapshot(readers: Mapping[SourceId, Callable[[], SourceBatch]]) -> ControlSnapshot:
    sources: list[SourceSummary] = []
    tasks: list[TaskSummary] = []
    for source_id, reader in readers.items():
        try:
            batch = reader()
            if len({task.id for task in batch.tasks}) != len(batch.tasks) or any(
                task.source_id != source_id or task.id != f"{source_id}:{task.native_id}"
                for task in batch.tasks
            ):
                raise ValueError("SOURCE_RECORD_INVALID")
            ordered = sorted(batch.tasks, key=_sort_key)
            tasks.extend(ordered[:LIMIT])
            source = SourceSummary(
                id=source_id, label=LABELS[source_id], observed_at=datetime.now(UTC),
                availability="DEGRADED" if batch.issue_count else "AVAILABLE",
                issue_count=batch.issue_count, truncated=len(ordered) > LIMIT,
            )
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            source = SourceSummary(
                id=source_id, label=LABELS[source_id], observed_at=datetime.now(UTC),
                availability="UNAVAILABLE", issue_count=1, error_code="SOURCE_UNAVAILABLE",
            )
        sources.append(source)
    tasks.sort(key=_sort_key)
    return ControlSnapshot(
        observed_at=datetime.now(UTC), sources=tuple(sources), tasks=tuple(tasks),
        counts={state: sum(task.status == state for task in tasks) for state in STATUSES},
    )


def _sort_key(task: TaskSummary) -> tuple[float, str]:
    return (-task.updated_at.timestamp() if task.updated_at else float("inf"), task.id)
