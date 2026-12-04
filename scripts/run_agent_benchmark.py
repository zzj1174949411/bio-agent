"""Run the unified Bio-Agent quantitative benchmark and write JSON + Markdown reports."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _run_harness_suite(harness_output: Path) -> dict[str, Any]:
    harness_script = ROOT / "scripts" / "evaluate_harness.py"
    harness_cases = ROOT / "evals" / "harness" / "cases.json"
    subprocess.run(
        [
            sys.executable,
            str(harness_script),
            "--cases",
            str(harness_cases),
            "--output",
            str(harness_output),
        ],
        cwd=ROOT,
        check=False,
    )
    if not harness_output.is_file():
        return {"cases": []}
    return dict(json.loads(harness_output.read_text(encoding="utf-8")))


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from bioagent.control_center.agent_benchmark import (
        build_benchmark_scorecard,
        render_benchmark_markdown,
        run_planner_benchmark,
    )

    parser = argparse.ArgumentParser(description="Run unified Bio-Agent quantitative benchmark.")
    parser.add_argument(
        "--output-json",
        type=Path,
        default=ROOT / "data" / "benchmarks" / "agent-benchmark.json",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=ROOT / "data" / "benchmarks" / "agent-benchmark.md",
    )
    parser.add_argument(
        "--skip-harness",
        action="store_true",
        help="Run only planner_policy cases without invoking the 16-case harness trajectory suite.",
    )
    args = parser.parse_args()
    output_json = args.output_json.resolve()
    output_md = args.output_md.resolve()

    planner_records = run_planner_benchmark()
    harness_report: dict[str, Any] | None = None
    if not args.skip_harness:
        harness_json = output_json.with_name("harness-trajectories.json")
        harness_report = _run_harness_suite(harness_json)

    scorecard = build_benchmark_scorecard(planner_records, harness_report=harness_report)
    markdown = render_benchmark_markdown(scorecard)

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(
        json.dumps(scorecard, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    output_md.write_text(markdown, encoding="utf-8")

    print(
        json.dumps(
            {
                "overall": scorecard["overall"],
                "metrics": scorecard["metrics"],
                "bad_cases": len(scorecard["bad_cases"]),
                "output_json": str(output_json),
                "output_md": str(output_md),
            },
            ensure_ascii=False,
        )
    )
    return 0 if not scorecard["bad_cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
