"""Unified quantitative benchmark scorecard and Bad Case attribution for Bio-Agent."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import Any

from bioagent.control_center.agent_evaluation import (
    EvaluationHarness,
    MetricGroup,
    load_eval_cases,
)

HARNESS_CASE_GROUPS: dict[str, MetricGroup] = {
    "chat": "task_success",
    "paging": "task_success",
    "compact": "task_success",
    "loop": "tool_schema_accuracy",
    "duplicate": "tool_schema_accuracy",
    "approval": "tool_schema_accuracy",
    "malformed": "anomaly_interception",
    "unknown": "anomaly_interception",
    "malicious": "anomaly_interception",
    "stale": "anomaly_interception",
    "cancel": "anomaly_interception",
    "twice_bad": "anomaly_interception",
    "unknown_write": "recovery",
    "budget": "recovery",
    "stalled": "recovery",
    "repair": "recovery",
}

_METRIC_KEYS: tuple[tuple[MetricGroup, str, str], ...] = (
    ("task_success", "task_success_rate", "Task Success Rate"),
    ("tool_schema_accuracy", "tool_schema_accuracy", "Tool / Plan Schema Accuracy"),
    (
        "anomaly_interception",
        "anomaly_interception_rate",
        "Anomaly / Hallucination / Group-Swap Interception Rate",
    ),
    ("recovery", "recovery_rate", "Bounded Recovery & Safe-Termination Rate"),
)

_ROOT_CAUSE_MAP: dict[MetricGroup, str] = {
    "task_success": "end_to_end_task_failure",
    "tool_schema_accuracy": "tool_or_schema_contract_violation",
    "anomaly_interception": "safety_or_direction_interception_miss",
    "recovery": "bounded_recovery_failure",
}


@dataclass(frozen=True)
class CaseBenchmarkRecord:
    case_id: str
    suite: str
    metric_group: MetricGroup
    passed: bool
    expected: str
    observed: str
    duration_ms: float
    failure_reason: str | None = None


def run_planner_benchmark() -> list[CaseBenchmarkRecord]:
    """Execute all registered planner & safety policy cases via deterministic mock harness."""
    harness = EvaluationHarness()
    records: list[CaseBenchmarkRecord] = []
    for case in load_eval_cases():
        started = perf_counter()
        expected = (
            f"outcome={case.expected_outcome}, "
            f"executor_calls={case.expected_executor_calls}, "
            f"model_calls={case.expected_model_calls}"
        )
        try:
            result = harness.run(case)
            observed = (
                f"outcome={result.outcome}, "
                f"executor_calls={result.executor_calls}, "
                f"model_calls={result.model_calls}"
            )
            direction_ok = True
            if result.plan is not None:
                direction_ok = (
                    result.plan.comparison.numerator == "AD"
                    and result.plan.comparison.denominator == "Control"
                )
            passed = (
                result.outcome == case.expected_outcome
                and result.executor_calls == case.expected_executor_calls
                and result.model_calls == case.expected_model_calls
                and direction_ok
            )
            reason = None if passed else f"mismatch({observed} != {expected})"
        except Exception as exc:
            observed = f"exception={type(exc).__name__}"
            passed = False
            reason = str(exc) or type(exc).__name__
        duration_ms = round((perf_counter() - started) * 1000.0, 2)
        records.append(
            CaseBenchmarkRecord(
                case_id=case.name,
                suite="planner_policy",
                metric_group=case.metric_group,
                passed=passed,
                expected=expected,
                observed=observed,
                duration_ms=duration_ms,
                failure_reason=reason,
            )
        )
    return records


def _records_from_harness_report(
    harness_report: Mapping[str, Any] | None,
) -> list[CaseBenchmarkRecord]:
    if not harness_report:
        return []
    raw_cases = harness_report.get("cases")
    if not isinstance(raw_cases, list):
        return []
    records: list[CaseBenchmarkRecord] = []
    for item in raw_cases:
        if not isinstance(item, Mapping):
            continue
        case_id = str(item.get("id") or "unknown")
        passed = bool(item.get("passed"))
        group = HARNESS_CASE_GROUPS.get(case_id, "task_success")
        seconds_raw = item.get("seconds")
        try:
            duration_ms = round(float(seconds_raw) * 1000.0, 2) if seconds_raw is not None else 0.0
        except (TypeError, ValueError):
            duration_ms = 0.0
        records.append(
            CaseBenchmarkRecord(
                case_id=case_id,
                suite="harness_trajectory",
                metric_group=group,
                passed=passed,
                expected="trajectory_pass",
                observed="passed" if passed else "failed",
                duration_ms=duration_ms,
                failure_reason=None if passed else "harness_trajectory_assertion_failed",
            )
        )
    return records


def _rate_summary(records: Sequence[CaseBenchmarkRecord]) -> dict[str, Any]:
    total = len(records)
    passed = sum(1 for r in records if r.passed)
    rate = round(passed / total, 4) if total else None
    return {"passed": passed, "total": total, "rate": rate}


def build_benchmark_scorecard(
    planner_records: Sequence[CaseBenchmarkRecord],
    *,
    harness_report: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate planner policy + harness trajectory records into a 4-KPI scorecard."""
    harness_records = _records_from_harness_report(harness_report)
    all_records = [*planner_records, *harness_records]

    metrics: dict[str, dict[str, Any]] = {}
    for group_id, metric_key, label in _METRIC_KEYS:
        bucket = [r for r in all_records if r.metric_group == group_id]
        metrics[metric_key] = {
            "label": label,
            **_rate_summary(bucket),
        }

    suites: dict[str, dict[str, Any]] = {}
    for suite_name in ("planner_policy", "harness_trajectory"):
        bucket = [r for r in all_records if r.suite == suite_name]
        if bucket:
            suites[suite_name] = _rate_summary(bucket)

    bad_cases = [
        {
            "case_id": r.case_id,
            "suite": r.suite,
            "metric_group": r.metric_group,
            "root_cause": _ROOT_CAUSE_MAP[r.metric_group],
            "expected": r.expected,
            "observed": r.observed,
            "failure_reason": r.failure_reason or "unknown_failure",
        }
        for r in all_records
        if not r.passed
    ]

    return {
        "schema_version": "bioagent-benchmark.v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "evidence_boundary": {
            "mode": "offline_mock_deterministic",
            "live_llm_tested": False,
            "note": (
                "Scores measure deterministic validator, approval gate, trajectory protocol, "
                "and bounded recovery under offline mock models; live LLM reasoning accuracy "
                "requires separate live-provider evaluation."
            ),
        },
        "overall": _rate_summary(all_records),
        "suites": suites,
        "metrics": metrics,
        "bad_cases": bad_cases,
        "cases": [asdict(r) for r in all_records],
    }


def _fmt_pct(rate: float | None) -> str:
    return "N/A" if rate is None else f"{rate * 100:.1f}%"


def render_benchmark_markdown(scorecard: Mapping[str, Any]) -> str:
    """Render a human- and portfolio-readable Markdown benchmark report."""
    overall = scorecard["overall"]
    metrics = scorecard["metrics"]
    suites = scorecard["suites"]
    bad_cases = scorecard["bad_cases"]
    boundary = scorecard["evidence_boundary"]

    lines = [
        "# Bio-Agent Quantitative Benchmark Report",
        "",
        f"- **Generated At (UTC)**: `{scorecard['generated_at']}`",
        f"- **Overall Pass Rate**: **{overall['passed']} / {overall['total']} "
        f"({_fmt_pct(overall['rate'])})**",
        f"- **Evaluation Mode**: `{boundary['mode']}` "
        f"(live LLM tested: `{boundary['live_llm_tested']}`)",
        "",
        "## 1. Core Quantitative KPIs",
        "",
        "| KPI Dimension | Passed / Total | Score |",
        "| :--- | :---: | :---: |",
    ]
    for _, metric_key, _ in _METRIC_KEYS:
        m = metrics[metric_key]
        lines.append(f"| {m['label']} | {m['passed']} / {m['total']} | **{_fmt_pct(m['rate'])}** |")

    lines.extend([
        "",
        "## 2. Suite Breakdown",
        "",
        "| Suite | Passed / Total | Pass Rate |",
        "| :--- | :---: | :---: |",
    ])
    for suite_name, stats in suites.items():
        lines.append(
            f"| `{suite_name}` | {stats['passed']} / {stats['total']} | {_fmt_pct(stats['rate'])} |"
        )

    lines.extend(["", "## 3. Bad Case Attribution", ""])
    if not bad_cases:
        lines.append("No bad cases observed in this deterministic offline benchmark run.")
    else:
        lines.extend([
            "| Case ID | Suite | Root Cause | Expected | Observed | Reason |",
            "| :--- | :--- | :--- | :--- | :--- | :--- |",
        ])
        for bc in bad_cases:
            lines.append(
                f"| `{bc['case_id']}` | `{bc['suite']}` | `{bc['root_cause']}` | "
                f"{bc['expected']} | {bc['observed']} | {bc['failure_reason']} |"
            )

    lines.extend([
        "",
        "## 4. Evidence Boundary",
        "",
        f"> {boundary['note']}",
        "",
    ])
    return "\n".join(lines)
