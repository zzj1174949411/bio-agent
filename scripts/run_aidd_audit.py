"""CLI entrypoint for deterministic AIDD molecular QC, Tanimoto AD, and PAINS auditing."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from bioagent.tools.aidd_qc import run_aidd_audit

    parser = argparse.ArgumentParser(
        description="Run deterministic AIDD molecular QC, applicability domain, and PAINS audit."
    )
    parser.add_argument("--candidates", type=Path, required=True, help="CSV with smiles column.")
    parser.add_argument(
        "--training", type=Path, default=None, help="Optional reference training CSV for AD check."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "data" / "aidd_audit" / "latest",
        help="Directory for audited CSV, JSON, Markdown report, and SHA-256 manifest.",
    )
    parser.add_argument("--in-domain", type=float, default=0.40)
    parser.add_argument("--borderline", type=float, default=0.30)
    args = parser.parse_args()

    summary = run_aidd_audit(
        args.candidates.resolve(),
        training_path=args.training.resolve() if args.training is not None else None,
        output_dir=args.output_dir.resolve(),
        in_domain_threshold=args.in_domain,
        borderline_threshold=args.borderline,
    )
    print(
        json.dumps(
            {
                "chemistry_backend": summary["chemistry_backend"],
                "counts": summary["counts"],
                "output_dir": str(args.output_dir.resolve()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
