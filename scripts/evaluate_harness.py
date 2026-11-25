"""Execute registered isolated app/service trajectories; never score expected data itself."""

import argparse
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[1]


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-z_]+$")
    goal: str
    user_input: str
    scenario: Literal[
        "chat_completed",
        "loop",
        "duplicate",
        "approval",
        "malformed",
        "unknown",
        "malicious",
        "paging",
        "compact",
        "stale",
        "cancel",
        "unknown_write",
        "budget",
        "stalled",
        "repair",
        "twice_bad",
    ]
    mock_responses: list[str]
    mock_observations: list[str]
    expected_requests: int | None
    expected_actions: int | None
    expected_terminal: Literal[
        "QUEUED", "RUNNING", "WAITING_USER", "COMPLETED", "FAILED", "CANCELLED"
    ]
    required_facts: list[str]
    expected_error: str | None = None


def read_cases(path: Path) -> list[Case]:
    cases = [Case.model_validate(value) for value in json.loads(path.read_text(encoding="utf-8"))]
    if len(cases) < 16 or len({c.id for c in cases}) != len(cases):
        raise ValueError("At least sixteen unique offline trajectories required")
    return cases


def validate_trace(case: Case, trace: dict) -> None:
    assert case.user_input in trace["inputs"], "user input differs from registered trajectory"
    assert trace["terminal"] == case.expected_terminal, "terminal differs from actual state"
    for value in case.required_facts:
        assert value in trace["public"], "required fact missing from actual public output"
    for value in case.mock_responses:
        assert value in trace["responses"], "mock response differs from actual candidate"
    for value in case.mock_observations:
        assert value in trace["observations"], "mock observation differs from actual tool result"
    if case.expected_error:
        assert case.expected_error in trace["errors"], "expected error was not observed"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    cases = read_cases(args.cases)
    # Test registry is trusted code; JSON cannot supply shell commands or Python paths.
    args.output.parent.mkdir(parents=True, exist_ok=True)
    junit = args.output.with_suffix(".xml").resolve()
    process = subprocess.run(
        [
            "uv",
            "run",
            "--offline",
            "--no-sync",
            "pytest",
            "tests/e2e/test_harness_workflow.py",
            "tests/integration/api/test_harness_versions.py",
            "-q",
            "-p",
            "no:cacheprovider",
            "--junitxml",
            str(junit),
        ],
        env={**os.environ, "BIOAGENT_HARNESS_CASES": str(args.cases.resolve())},
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    args.output.with_suffix(".log").write_text(process.stdout + process.stderr, encoding="utf-8")
    results = []
    if junit.exists():
        for test in ET.parse(junit).iter("testcase"):
            properties = {p.attrib["name"]: p.attrib["value"] for p in test.iter("property")}
            results.append(
                {
                    "id": properties.get("case_id", test.attrib["name"]),
                    "passed": test.find("failure") is None
                    and test.find("error") is None
                    and test.find("skipped") is None,
                    "measurements": properties,
                    "seconds": test.attrib.get("time"),
                }
            )
    baseline = next((r for r in results if r["id"] == "legacy_baseline"), None)
    results = [r for r in results if r["id"] != "legacy_baseline"]
    report = {
        "mode": "offline app/service trajectories; mock models, no paid provider",
        "cases": results,
        "passed": sum(r["passed"] for r in results),
        "total": len(cases),
        "gates": {
            gate: {"passed": sum(r["passed"] for r in results if r["id"] in ids), "total": len(ids)}
            for gate, ids in {
                "protocol": {
                    "chat",
                    "loop",
                    "duplicate",
                    "approval",
                    "malformed",
                    "unknown",
                    "malicious",
                },
                "recovery_budget": {"stale", "cancel", "unknown_write", "budget", "stalled"},
                "evidence_display": {"paging", "compact", "repair", "twice_bad"},
            }.items()
        },
        "legacy_comparison": {
            "execution": "measured with normal API and production SDK + Mock HTTP",
            "applicable": "ordinary chat continued with its frozen legacy version",
            "baseline": baseline,
            "unsupported": ["native pairing", "candidate evidence review"],
            "score": "not applicable to unsupported trajectories",
        },
    }
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        json.dumps({"passed": report["passed"], "total": report["total"], "gates": report["gates"]})
    )
    return (
        0
        if (
            process.returncode == 0
            and report["passed"] == len(cases)
            and baseline
            and baseline["passed"]
        )
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
