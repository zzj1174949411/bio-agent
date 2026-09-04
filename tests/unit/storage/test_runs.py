from __future__ import annotations

import os
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import JsonValue

from bioagent.storage.runs import RunRepository


def _state(run_id: str, status: str) -> dict[str, JsonValue]:
    return {
        "run_id": run_id,
        "dataset_id": str(uuid4()),
        "status": status,
    }


def test_list_entries_returns_empty_collections_for_missing_root(tmp_path: Path) -> None:
    repository = RunRepository(tmp_path / "runs")

    assert repository.list_entries() == ((), ())


def test_list_entries_orders_valid_runs_and_isolates_corrupt_index(
    tmp_path: Path,
) -> None:
    runs_dir = tmp_path / "runs"
    repository = RunRepository(runs_dir)
    older = str(uuid4())
    newer = str(uuid4())
    corrupt = str(uuid4())
    repository.write(older, _state(older, "FAILED"))
    repository.write(newer, _state(newer, "RUNNING"))
    os.utime(runs_dir / older / "run.json", (1, 1))
    os.utime(runs_dir / newer / "run.json", (2, 2))
    corrupt_dir = runs_dir / corrupt
    corrupt_dir.mkdir()
    (corrupt_dir / "run.json").write_text("not-json", encoding="utf-8")

    entries, issues = repository.list_entries()

    assert [entry.run_id for entry in entries] == [newer, older]
    assert [entry.state["status"] for entry in entries] == ["RUNNING", "FAILED"]
    assert all(entry.updated_at.tzinfo is not None for entry in entries)
    assert [(issue.run_id, issue.code) for issue in issues] == [
        (corrupt, "RUN_INDEX_INVALID")
    ]


def test_list_entries_ignores_non_uuid_directories(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    repository = RunRepository(runs_dir)
    valid = str(uuid4())
    repository.write(valid, _state(valid, "CANCELLED"))
    invalid_dir = runs_dir / "not-a-run"
    invalid_dir.mkdir()
    (invalid_dir / "run.json").write_text("not-json", encoding="utf-8")

    entries, issues = repository.list_entries()

    assert [entry.run_id for entry in entries] == [valid]
    assert issues == ()


def test_list_entries_rejects_run_directory_resolving_outside_root(
    tmp_path: Path,
) -> None:
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    repository = RunRepository(runs_dir)
    run_id = str(uuid4())
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "run.json").write_text(
        '{"run_id":"' + run_id + '","status":"FAILED"}',
        encoding="utf-8",
    )
    try:
        (runs_dir / run_id).symlink_to(outside, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"directory symlinks unavailable: {error}")

    entries, issues = repository.list_entries()

    assert entries == ()
    assert [(issue.run_id, issue.code) for issue in issues] == [
        (run_id, "RUN_INDEX_INVALID")
    ]
