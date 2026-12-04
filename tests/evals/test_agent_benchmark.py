"""Tests for the unified Bio-Agent quantitative benchmark scorecard and Bad Case attribution."""

from __future__ import annotations

import json
from pathlib import Path

from bioagent.control_center.agent_benchmark import (
    CaseBenchmarkRecord,
    build_benchmark_scorecard,
    render_benchmark_markdown,
    run_planner_benchmark,
)


def test_planner_benchmark_includes_group_reversal_and_hallucination_cases() -> None:
    records = run_planner_benchmark()
    by_id = {record.case_id: record for record in records}

    assert len(records) >= 10
    assert "reversed_comparison_direction" in by_id
    assert "dataset_id_hallucination" in by_id
    assert all(record.passed for record in records), [
        (r.case_id, r.failure_reason) for r in records if not r.passed
    ]
    assert by_id["reversed_comparison_direction"].metric_group == "anomaly_interception"
    assert by_id["dataset_id_hallucination"].metric_group == "anomaly_interception"


def test_scorecard_aggregates_four_kpis_and_bad_case_attribution(tmp_path: Path) -> None:
    planner_records = run_planner_benchmark()
    fake_harness = {
        "mode": "offline app/service trajectories; mock models, no paid provider",
        "cases": [
            {"id": "chat", "passed": True, "seconds": "0.10", "measurements": {}},
            {"id": "loop", "passed": True, "seconds": "0.12", "measurements": {}},
            {"id": "malformed", "passed": True, "seconds": "0.08", "measurements": {}},
            {"id": "unknown", "passed": True, "seconds": "0.09", "measurements": {}},
            {"id": "repair", "passed": False, "seconds": "0.15", "measurements": {}},
        ],
    }
    scorecard = build_benchmark_scorecard(planner_records, harness_report=fake_harness)

    metrics = scorecard["metrics"]
    assert set(metrics) == {
        "task_success_rate",
        "tool_schema_accuracy",
        "anomaly_interception_rate",
        "recovery_rate",
    }
    assert scorecard["overall"]["total"] == len(planner_records) + 5
    assert scorecard["overall"]["passed"] == len(planner_records) + 4
    assert len(scorecard["bad_cases"]) == 1
    assert scorecard["bad_cases"][0]["case_id"] == "repair"
    assert scorecard["bad_cases"][0]["root_cause"] == "bounded_recovery_failure"

    markdown = render_benchmark_markdown(scorecard)
    assert "Bio-Agent Quantitative Benchmark Report" in markdown
    assert "Evidence Boundary" in markdown
    assert "Bad Case Attribution" in markdown
    assert "repair" in markdown

    out_json = tmp_path / "scorecard.json"
    out_json.write_text(json.dumps(scorecard, ensure_ascii=False, indent=2), encoding="utf-8")
    loaded = json.loads(out_json.read_text(encoding="utf-8"))
    assert loaded["metrics"]["anomaly_interception_rate"]["rate"] == 1.0


def test_scorecard_handles_zero_bad_cases_cleanly() -> None:
    records = [
        CaseBenchmarkRecord(
            case_id="c1",
            suite="planner_policy",
            metric_group="task_success",
            passed=True,
            expected="plan",
            observed="plan",
            duration_ms=1.5,
        )
    ]
    scorecard = build_benchmark_scorecard(records, harness_report=None)
    assert scorecard["bad_cases"] == []
    markdown = render_benchmark_markdown(scorecard)
    assert "No bad cases observed" in markdown
