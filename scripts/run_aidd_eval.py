"""CLI for deterministic AIDD model split evaluation and MD/MM-GBSA physical audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from bioagent.tools.aidd_eval import (
    audit_md_mmpbsa,
    audit_md_mmpbsa_demo,
    run_aidd_split_eval,
    run_aidd_split_eval_demo,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--oof-predictions",
        type=Path,
        default=None,
        help=(
            "Optional OOF predictions CSV "
            "(split,model,y_true,y_pred[,source_group,max_tanimoto])."
        ),
    )
    parser.add_argument(
        "--md-summary",
        type=Path,
        default=None,
        help="Optional MD/MM-GBSA summary CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Directory where JSON, Markdown, and SHA-256 manifest artifacts are written.",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run built-in verified ABL1_OpenCADD 13-fold split & 3.2 ns MD/MM-GBSA audit demos.",
    )
    args = parser.parse_args()

    out = args.output_dir.resolve() if args.output_dir is not None else None
    results: dict[str, object] = {}

    if args.oof_predictions is not None:
        results["split_eval"] = run_aidd_split_eval(
            args.oof_predictions,
            output_dir=out / "split_eval" if out is not None else None,
        )
    elif args.demo or args.md_summary is None:
        results["split_eval"] = run_aidd_split_eval_demo(
            output_dir=out / "split_eval" if out is not None else None,
        )

    if args.md_summary is not None:
        results["md_audit"] = audit_md_mmpbsa(
            args.md_summary,
            output_dir=out / "md_audit" if out is not None else None,
        )
    elif args.demo:
        results["md_audit"] = audit_md_mmpbsa_demo(
            output_dir=out / "md_audit" if out is not None else None,
        )

    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
