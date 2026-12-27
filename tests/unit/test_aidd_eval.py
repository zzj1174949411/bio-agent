"""Unit tests for AIDD split evaluation, MD/MM-GBSA audit, and ADMET/disagreement guardrails."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from bioagent.tools.aidd_eval import (
    AiddEvalError,
    audit_md_mmpbsa,
    audit_md_mmpbsa_demo,
    run_aidd_split_eval,
    run_aidd_split_eval_demo,
)
from bioagent.tools.aidd_qc import (
    DEMO_ABL1_TRAINING_CSV,
    audit_single_smiles,
    load_training_index_from_csv_text,
    run_aidd_audit,
)


def test_split_eval_computes_metrics_source_attribution_and_architecture_inversion(
    tmp_path: Path,
) -> None:
    oof_csv = tmp_path / "oof_predictions.csv"
    rows = [
        "split,model,molecule_id,source_group,y_true,y_pred,max_tanimoto",
        # Random split: neural MLP beats RF
        "random,Morgan3_RF,M1,G1,8.0,7.5,0.85",
        "random,Morgan3_RF,M2,G1,7.0,7.4,0.80",
        "random,Morgan3_RF,M3,G2,6.0,6.5,0.75",
        "random,Morgan3_RF,M4,G2,5.0,5.4,0.70",
        "random,PyTorch_MLP,M1,G1,8.0,7.9,0.85",
        "random,PyTorch_MLP,M2,G1,7.0,7.1,0.80",
        "random,PyTorch_MLP,M3,G2,6.0,6.1,0.75",
        "random,PyTorch_MLP,M4,G2,5.0,5.1,0.70",
        # Source split: +2.0 offset in S_BIAS; RF stays bounded while MLP drifts badly
        "source,Morgan3_RF,M5,S_BIAS,5.0,6.8,0.22",
        "source,Morgan3_RF,M6,S_BIAS,5.5,7.4,0.25",
        "source,Morgan3_RF,M7,S_BIAS,6.0,7.9,0.28",
        "source,Morgan3_RF,M8,S_OK,7.5,7.7,0.55",
        "source,Morgan3_RF,M9,S_OK,8.2,8.0,0.60",
        "source,PyTorch_MLP,M5,S_BIAS,5.0,8.5,0.22",
        "source,PyTorch_MLP,M6,S_BIAS,5.5,8.9,0.25",
        "source,PyTorch_MLP,M7,S_BIAS,6.0,9.2,0.28",
        "source,PyTorch_MLP,M8,S_OK,7.5,8.4,0.55",
        "source,PyTorch_MLP,M9,S_OK,8.2,7.1,0.60",
    ]
    oof_csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    out_dir = tmp_path / "eval_out"

    report = run_aidd_split_eval(oof_csv, output_dir=out_dir, min_group_size=3)

    assert report["schema_version"] == "aidd-split-eval.v1"
    assert report["architecture_inversion"]["detected"] is True
    assert report["architecture_inversion"]["in_distribution_best_model"] == "PyTorch_MLP"
    assert report["architecture_inversion"]["source_shift_best_model"] == "Morgan3_RF"

    source_rf = next(
        m for m in report["split_metrics"] if m["split"] == "source" and m["model"] == "Morgan3_RF"
    )
    assert source_rf["n"] == 5
    assert source_rf["out_of_ad_rate"] == pytest.approx(0.6, abs=1e-4)
    assert source_rf["debiased_mae"] < source_rf["mae"]

    bias_groups = report["source_bias_attribution"]
    assert len(bias_groups) >= 1
    top_group = bias_groups[0]
    assert top_group["source_group"] == "S_BIAS"
    assert top_group["bias_to_mae_ratio"] >= 0.95
    assert top_group["dominant_error_mode"] == "systematic_group_offset"

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "aidd-split-eval-manifest.v1"
    assert set(manifest["artifacts"]) == {
        "aidd_split_eval_summary.json",
        "aidd_split_eval_report.md",
    }


def test_split_eval_demo_matches_verified_abl1_benchmark_and_boundaries() -> None:
    report = run_aidd_split_eval_demo()
    assert report["mode"] == "demo_abl1_opencadd"
    assert report["architecture_inversion"]["detected"] is True
    assert report["architecture_inversion"]["source_shift_best_model"] == "Morgan3_RF"
    assert any(
        item["split"] == "source" and item["model"] == "Morgan3_RF"
        for item in report["split_metrics"]
    )
    assert len(report["source_bias_attribution"]) >= 3


def test_md_mmpbsa_demo_flags_pose_drift_desolvation_charge_and_short_md(
    tmp_path: Path,
) -> None:
    out_dir = tmp_path / "md_out"
    report = audit_md_mmpbsa_demo(output_dir=out_dir)

    assert report["schema_version"] == "aidd-md-mmpbsa-audit.v1"
    assert report["evidence_boundary"]["short_md_warning"] is True
    assert report["evidence_boundary"]["omits_conformational_entropy"] is True
    assert report["evidence_boundary"]["net_charge_comparability_caution"] is True

    by_id = {row["complex_id"]: row for row in report["complexes"]}
    assert set(by_id) == {"Imatinib", "Regorafenib", "Cabozantinib"}

    reg = by_id["Regorafenib"]
    cabo = by_id["Cabozantinib"]
    imat = by_id["Imatinib"]

    assert reg["decision"] == "PASS_STABLE"
    assert reg["net_polar_kcal"] == pytest.approx(11.29, abs=0.05)

    assert cabo["decision"] == "FLAG_UNSTABLE_OR_POLAR_LOSS"
    assert "LIGAND_POSE_DRIFT" in cabo["audit_flags"]
    assert "HIGH_POLAR_DESOLVATION_PENALTY" in cabo["audit_flags"]
    assert cabo["net_polar_kcal"] == pytest.approx(24.77, abs=0.05)

    assert "NET_CHARGE_COMPARABILITY_CAUTION" in imat["audit_flags"]
    assert (out_dir / "manifest.json").is_file()


def test_md_mmpbsa_rejects_missing_required_columns(tmp_path: Path) -> None:
    bad_csv = tmp_path / "bad_md.csv"
    bad_csv.write_text("complex_id,dg_bind\nCompA,-45.0\n", encoding="utf-8")
    with pytest.raises(AiddEvalError, match="AIDD_MD_MISSING_COLUMNS"):
        audit_md_mmpbsa(bad_csv)


def test_aidd_qc_flags_cross_architecture_disagreement_and_admet_risks(tmp_path: Path) -> None:
    index = load_training_index_from_csv_text(DEMO_ABL1_TRAINING_CSV)

    # High cross-architecture disagreement routes an in-domain molecule to REVIEW_BORDERLINE
    disagree = audit_single_smiles(
        "Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1",
        molecule_id="ABL1_DISAGREE",
        training_index=index,
        predicted_pic50=7.50,
        arch_disagreement=0.733,
    )
    assert disagree["result"]["decision"] == "REVIEW_BORDERLINE"
    assert "HIGH_ARCH_DISAGREEMENT" in disagree["result"]["audit_flags"]

    # Batch CSV with ADMET columns flags hERG/Ames/DILI/LogS risks deterministically
    cand_csv = tmp_path / "admet_cands.csv"
    cand_csv.write_text(
        "molecule_id,smiles,predicted_pic50,arch_disagreement,herg_prob,ames_prob,dili_prob,log_s\n"
        "CAND_ADMET_RISK,Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1,7.90,0.12,0.82,0.65,0.71,-6.5\n",
        encoding="utf-8",
    )
    summary = run_aidd_audit(cand_csv, training_index=index)
    row = summary["rows"][0]
    assert row["decision"] == "REVIEW_BORDERLINE"
    assert "ADMET_HERG_RISK" in row["audit_flags"]
    assert "ADMET_AMES_RISK" in row["audit_flags"]
    assert "ADMET_DILI_RISK" in row["audit_flags"]
    assert "ADMET_LOW_SOLUBILITY" in row["audit_flags"]

    # OOD molecule without predicted_pic50 must still emit OUT_OF_DOMAIN flag (not CLEAN)
    ood_no_score = audit_single_smiles(
        "CCCCCCCCCCCC(=O)O",
        molecule_id="OOD_ACID",
        training_index=index,
    )
    assert ood_no_score["result"]["decision"] == "REJECT_OOD"
    assert "OUT_OF_DOMAIN" in ood_no_score["result"]["audit_flags"]
