import json
from datetime import UTC, datetime

from bioagent.services.research_progress import (
    load_progress,
    record_progress,
    research_steps,
)


def test_progress_uses_actual_events_and_preserves_the_failed_step(tmp_path):
    for step in ("check_inputs", "load", "qc"):
        record_progress(tmp_path, step)
    progress = load_progress(tmp_path, "genome", "RUNNING")
    assert progress.completed_steps == 2
    assert progress.total_steps == len(research_steps("genome"))
    assert progress.steps[2].state == "RUNNING"
    assert progress.steps[2].title == "校验 VCF 并逐位点质控"
    assert progress.steps[3].state == "PENDING"
    failed = load_progress(tmp_path, "genome", "FAILED")
    assert failed.steps[2].state == "FAILED"
    assert failed.completed_steps == 2
    assert failed.steps[3].started_at is None


def test_completed_progress_requires_the_actual_full_event_sequence(tmp_path):
    assert load_progress(tmp_path, "genome", "COMPLETED") is None
    for step in research_steps("genome"):
        record_progress(tmp_path, step.id)
    ended = datetime.now(UTC)
    progress = load_progress(tmp_path, "genome", "COMPLETED", finished_at=ended)
    assert progress.completed_steps == progress.total_steps
    assert all(step.state == "COMPLETED" for step in progress.steps)
    assert progress.steps[-1].finished_at == ended


def test_invalid_or_partial_progress_does_not_invent_completion(tmp_path):
    path = tmp_path / "progress.jsonl"
    path.write_text(json.dumps({
        "step": "untrusted-code", "at": datetime.now(UTC).isoformat(),
    }) + "\n")
    assert load_progress(tmp_path, "genome", "RUNNING") is None
    path.write_text("")
    record_progress(tmp_path, "check_inputs")
    with path.open("a") as output:
        output.write('{"step":')
    progress = load_progress(tmp_path, "genome", "RUNNING")
    assert progress.completed_steps == 0
    assert progress.steps[0].state == "RUNNING"


def test_workflow_specific_steps_include_only_requested_optional_operations():
    plain = [step.id for step in research_steps("edger")]
    enriched = [step.id for step in research_steps("edger", with_gene_sets=True)]
    assert "pathways" not in plain and "pathways" in enriched
    assert "markers" in [step.id for step in research_steps("scrna")]
    assert "figure8" in [step.id for step in research_steps("paper")]
