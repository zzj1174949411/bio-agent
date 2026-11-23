from datetime import UTC, datetime

import pytest

from bioagent.control_center.models import SourceBatch, TaskSummary
from bioagent.control_center.service import build_snapshot, normalize_status


@pytest.mark.parametrize(
    ("source", "raw", "evidence", "expected"),
    [
        ("rag", "PARSED", "SOURCE_RECORD", "WAITING"),
        ("rag", "READY", "SOURCE_RECORD", "SUCCEEDED"),
        ("rag", "INDEXING", "SOURCE_RECORD", "RUNNING"),
        ("bioagent", "COMPLETED", "INVALID", "UNKNOWN"),
        ("bioagent", "COMPLETED", "VERIFIED", "SUCCEEDED"),
        ("bioagent", "AWAITING_APPROVAL", "INDEX_ONLY", "WAITING"),
        ("bioagent", "VALIDATION_FAILED", "INDEX_ONLY", "FAILED"),
        ("rag", "invented", "SOURCE_RECORD", "UNKNOWN"),
        ("research", "COMPLETED", "SOURCE_RECORD", "SUCCEEDED"),
        ("research", "COMPLETED", "INVALID", "UNKNOWN"),
        ("research", "INTERRUPTED", "SOURCE_RECORD", "UNKNOWN"),
        ("workflow", "APPROVED", "SOURCE_RECORD", "QUEUED"),
        ("workflow", "NEEDS_REVIEW", "SOURCE_RECORD", "UNKNOWN"),
        ("workflow", "COMPLETED", "SOURCE_RECORD", "SUCCEEDED"),
    ],
)
def test_status_preserves_scientific_and_index_boundaries(source, raw, evidence, expected):
    assert normalize_status(source, raw, evidence) == expected


def task(identity="one"):
    return TaskSummary(
        id=f"bioagent:{identity}", source_id="bioagent", native_id=identity,
        kind="analysis", raw_status="RUNNING", status="RUNNING", stage="RUNNING",
        updated_at=datetime(2026, 11, 12, tzinfo=UTC), evidence_status="INDEX_ONLY",
    )


def test_source_failure_is_partial_and_never_serializes_exception():
    def broken():
        raise OSError("private-key /private/path")

    result = build_snapshot({"bioagent": lambda: SourceBatch(tasks=(task(),)), "rag": broken})
    assert len(result.tasks) == 1
    assert result.counts["RUNNING"] == 1
    assert result.sources[1].availability == "UNAVAILABLE"
    assert "private" not in result.model_dump_json()


def test_limit_stable_order_and_degraded_source():
    values = tuple(task(str(i).zfill(4)) for i in range(501))
    result = build_snapshot({"bioagent": lambda: SourceBatch(tasks=values, issue_count=1)})
    assert len(result.tasks) == 500
    assert result.tasks[0].id == "bioagent:0000"
    assert result.sources[0].truncated
    assert result.sources[0].availability == "DEGRADED"
    assert sum(result.counts.values()) == 500


def test_duplicate_ids_make_source_unavailable():
    result = build_snapshot({"bioagent": lambda: SourceBatch(tasks=(task(), task()))})
    assert not result.tasks
    assert result.sources[0].availability == "UNAVAILABLE"
