"""Run a path-pinned, deterministic AIDD molecular audit MCP server over stdio."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

from bioagent.tools.aidd_eval import (
    AiddEvalError,
    audit_md_mmpbsa,
    audit_md_mmpbsa_demo,
    run_aidd_split_eval,
    run_aidd_split_eval_demo,
)
from bioagent.tools.aidd_qc import (
    DEMO_ABL1_TRAINING_CSV,
    AiddAuditError,
    audit_single_smiles,
    load_training_index,
    load_training_index_from_csv_text,
    run_aidd_audit,
    run_aidd_demo_audit,
)

_MAX_RECOMMENDED_ITEMS = 10
_MAX_FLAGGED_ITEMS = 15
_ARTIFACT_NAMES = (
    "aidd_audit_results.csv",
    "aidd_audit_summary.json",
    "aidd_audit_report.md",
    "manifest.json",
)


def _compact_recommended(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "molecule_id": row["molecule_id"],
        "decision": row["decision"],
        "molecular_weight": row["molecular_weight"],
        "lipinski_violations": row["lipinski_violations"],
        "max_tanimoto": row["max_tanimoto"],
        "nearest_train_id": row["nearest_train_id"],
        "applicability_domain": row["applicability_domain"],
        "predicted_pic50": row["predicted_pic50"],
        "vina_score": row["vina_score"],
        "redock_rmsd": row["redock_rmsd"],
        "audit_flags": row["audit_flags"],
    }


def _compact_flagged(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "molecule_id": row["molecule_id"],
        "decision": row["decision"],
        "applicability_domain": row["applicability_domain"],
        "max_tanimoto": row["max_tanimoto"],
        "pains_alerts": row["pains_alerts"],
        "duplicate_of": row["duplicate_of"],
        "audit_flags": row["audit_flags"],
    }


def _format_batch_response(
    summary: dict[str, Any], *, mode: str, wrote_artifacts: bool
) -> dict[str, object]:
    rows = summary["rows"]
    recommended = [r for r in rows if r["decision"] == "RECOMMEND"]
    flagged = [r for r in rows if r["decision"] != "RECOMMEND"]
    return {
        "status": "completed",
        "mode": mode,
        "schema_version": summary["schema_version"],
        "chemistry_backend": summary["chemistry_backend"],
        "inputs": summary["inputs"],
        "thresholds": summary["thresholds"],
        "counts": summary["counts"],
        "recommended_top": [_compact_recommended(r) for r in recommended[:_MAX_RECOMMENDED_ITEMS]],
        "flagged_risks": [_compact_flagged(r) for r in flagged[:_MAX_FLAGGED_ITEMS]],
        "truncated": {
            "recommended_omitted": max(0, len(recommended) - _MAX_RECOMMENDED_ITEMS),
            "flagged_omitted": max(0, len(flagged) - _MAX_FLAGGED_ITEMS),
        },
        "artifacts_written": list(_ARTIFACT_NAMES) if wrote_artifacts else [],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--candidates",
        type=Path,
        default=None,
        help=(
            "Optional pinned candidate CSV (omit to audit the built-in 10-molecule ABL1 demo)."
        ),
    )
    parser.add_argument(
        "--training",
        type=Path,
        default=None,
        help="Optional pinned training-set CSV for structural overlap and Tanimoto AD gating.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional pinned directory where CSV/JSON/MD/manifest artifacts are written.",
    )
    parser.add_argument(
        "--oof-predictions",
        type=Path,
        default=None,
        help=(
            "Optional pinned OOF predictions CSV for aidd_eval_splits "
            "(omit to use the verified ABL1_OpenCADD 13-fold benchmark summary)."
        ),
    )
    parser.add_argument(
        "--md-summary",
        type=Path,
        default=None,
        help=(
            "Optional pinned MD/MM-GBSA summary CSV for aidd_audit_md_mmpbsa "
            "(omit to audit the verified ABL1_OpenCADD 3.2 ns Amber 18 summary)."
        ),
    )
    args = parser.parse_args()

    candidates_path = args.candidates.resolve(strict=True) if args.candidates is not None else None
    training_path = args.training.resolve(strict=True) if args.training is not None else None
    output_dir = args.output_dir.resolve() if args.output_dir is not None else None
    oof_path = (
        args.oof_predictions.resolve(strict=True) if args.oof_predictions is not None else None
    )
    md_path = args.md_summary.resolve(strict=True) if args.md_summary is not None else None

    mode = "configured_files" if candidates_path is not None else "demo_abl1_cohort"
    if training_path is not None:
        training_index = load_training_index(training_path)
    elif candidates_path is None:
        training_index = load_training_index_from_csv_text(DEMO_ABL1_TRAINING_CSV)
    else:
        training_index = load_training_index(None)

    server = MCPServer("bioagent-aidd-audit", version="1.0.0")

    @server.tool(
        name="aidd_molecule_audit",
        description=(
            "Run deterministic AIDD molecular QC, structural deduplication, training-set leakage "
            "detection, PAINS alert screening, nearest-neighbor Tanimoto Applicability Domain (AD) "
            "gating, and docking RMSD checks on the user-configured candidate CSV (or built-in "
            "10-molecule ABL1 demo cohort when started without --candidates)."
        ),
        structured_output=True,
    )
    def audit_batch(
        in_domain_threshold: float = 0.40,
        borderline_threshold: float = 0.30,
        max_redock_rmsd: float = 2.0,
    ) -> dict[str, object]:
        try:
            if candidates_path is not None:
                summary = run_aidd_audit(
                    candidates_path,
                    training_index=training_index,
                    output_dir=output_dir,
                    in_domain_threshold=in_domain_threshold,
                    borderline_threshold=borderline_threshold,
                    max_redock_rmsd=max_redock_rmsd,
                )
            else:
                summary = run_aidd_demo_audit(
                    training_index=training_index,
                    output_dir=output_dir,
                    in_domain_threshold=in_domain_threshold,
                    borderline_threshold=borderline_threshold,
                    max_redock_rmsd=max_redock_rmsd,
                )
        except AiddAuditError as error:
            return {"status": "failed", "error_code": str(error)}
        return _format_batch_response(
            summary, mode=mode, wrote_artifacts=output_dir is not None
        )

    @server.tool(
        name="aidd_audit_smiles",
        description=(
            "Deterministically audit a single inline SMILES for validity, small-molecule QC, "
            "PAINS alerts, training-set structural leakage, and nearest-neighbor Tanimoto "
            "Applicability Domain against the configured reference training set."
        ),
        structured_output=True,
    )
    def audit_smiles(
        smiles: str,
        molecule_id: str = "QUERY_MOL",
        in_domain_threshold: float = 0.40,
        borderline_threshold: float = 0.30,
        predicted_pic50: float | None = None,
        active_prob: float | None = None,
        vina_score: float | None = None,
        redock_rmsd: float | None = None,
        max_redock_rmsd: float = 2.0,
    ) -> dict[str, object]:
        try:
            payload = audit_single_smiles(
                smiles,
                molecule_id=molecule_id,
                training_index=training_index,
                in_domain_threshold=in_domain_threshold,
                borderline_threshold=borderline_threshold,
                predicted_pic50=predicted_pic50,
                active_prob=active_prob,
                vina_score=vina_score,
                redock_rmsd=redock_rmsd,
                max_redock_rmsd=max_redock_rmsd,
            )
        except AiddAuditError as error:
            return {"status": "failed", "error_code": str(error)}
        return {**payload, "mode": mode}

    @server.tool(
        name="aidd_eval_splits",
        description=(
            "Deterministically evaluate Random/Scaffold/Source OOF model predictions, detect "
            "architecture inversion under distribution shift, and attribute high-error source "
            "groups (systematic assay offset vs ranking collapse)."
        ),
        structured_output=True,
    )
    def eval_splits(
        ad_threshold: float = 0.30,
        min_group_size: int = 10,
    ) -> dict[str, object]:
        try:
            if oof_path is not None:
                return run_aidd_split_eval(
                    oof_path,
                    output_dir=output_dir / "split_eval" if output_dir is not None else None,
                    ad_threshold=ad_threshold,
                    min_group_size=min_group_size,
                )
            return run_aidd_split_eval_demo(
                output_dir=output_dir / "split_eval" if output_dir is not None else None,
            )
        except AiddEvalError as error:
            return {"status": "failed", "error_code": str(error)}

    @server.tool(
        name="aidd_audit_md_mmpbsa",
        description=(
            "Deterministically audit MD pose stability (ligand RMSD drift, persistent H-bonds) "
            "and MM-GBSA energy decomposition (vdW vs polar desolvation penalty, net-charge "
            "comparability, and explicit short-MD duration evidence boundaries)."
        ),
        structured_output=True,
    )
    def audit_md(
        max_ligand_rmsd: float = 2.0,
        min_persistent_hbonds: int = 2,
        max_net_polar_kcal: float = 18.0,
    ) -> dict[str, object]:
        try:
            if md_path is not None:
                return audit_md_mmpbsa(
                    md_path,
                    output_dir=output_dir / "md_audit" if output_dir is not None else None,
                    max_ligand_rmsd=max_ligand_rmsd,
                    min_persistent_hbonds=min_persistent_hbonds,
                    max_net_polar_kcal=max_net_polar_kcal,
                )
            return audit_md_mmpbsa_demo(
                output_dir=output_dir / "md_audit" if output_dir is not None else None,
                max_ligand_rmsd=max_ligand_rmsd,
                min_persistent_hbonds=min_persistent_hbonds,
                max_net_polar_kcal=max_net_polar_kcal,
            )
        except AiddEvalError as error:
            return {"status": "failed", "error_code": str(error)}

    server.run("stdio")


if __name__ == "__main__":
    main()
