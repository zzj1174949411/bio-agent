"""Expected output fields must be checked against an actually executed trace."""

import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("change", ["terminal", "fact", "input", "response"])
def test_changed_case_requirement_fails_actual_app_trace(tmp_path, monkeypatch, change):
    module = runpy.run_path(str(ROOT / "tests/e2e/test_harness_workflow.py"))
    case = next(c for c in module["CASES"] if c.id == "chat")
    altered = case.model_copy(
        update={
            "terminal": {"expected_terminal": "FAILED"},
            "fact": {"required_facts": ["NONEXISTENT_FACT"]},
            "input": {"user_input": "NONEXISTENT_INPUT"},
            "response": {"mock_responses": ["NONEXISTENT_MOCK_RESPONSE"]},
        }[change]
    )
    with pytest.raises(
        AssertionError,
        match={
            "terminal": "terminal differs",
            "fact": "required fact missing",
            "input": "user input differs",
            "response": "mock response differs",
        }[change],
    ):
        module["test_offline_trajectory"](altered, tmp_path, monkeypatch, lambda *args: None)


def test_cli_uses_the_supplied_case_file_and_rejects_changed_fact(tmp_path):
    import json
    import subprocess

    registry = runpy.run_path(str(ROOT / "scripts/evaluate_harness.py"))
    values = [c.model_dump() for c in registry["read_cases"](ROOT / "evals/harness/cases.json")]
    values[0]["required_facts"] = ["NONEXISTENT_CLI_FACT"]
    source = tmp_path / "altered.json"
    source.write_text(json.dumps(values), encoding="utf-8")
    output = tmp_path / "report.json"
    process = subprocess.run(
        [
            "uv",
            "run",
            "--offline",
            "--no-sync",
            "python",
            str(ROOT / "scripts/evaluate_harness.py"),
            "--cases",
            str(source),
            "--output",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert process.returncode == 1, process.stdout + process.stderr
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["total"] == 16
    assert (
        next(r for r in report["cases"] if r["id"].endswith("chat]") or r["id"] == "chat")["passed"]
        is False
    )
    assert "required fact missing" in output.with_suffix(".log").read_text(encoding="utf-8")
