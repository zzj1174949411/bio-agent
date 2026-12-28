"""Deterministic tests for the AIDD molecule QC, AD, PAINS audit tool and Skill package."""

from __future__ import annotations

import csv
import json
from hashlib import sha256
from pathlib import Path

from bioagent.extensions.skills import SkillCatalog
from bioagent.tools.aidd_qc import run_aidd_audit

ROOT = Path(__file__).resolve().parents[3]

# Kinase hinge-binder reference molecules (Imatinib & close analog)
IMATINIB = "Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1"
IMATINIB_ANALOG = "Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1"
IMATINIB_ALT_ORDER = "CN1CCN(Cc2ccc(C(=O)Nc3ccc(C)c(Nc4nccc(-c5cccnc5)n4)c3)cc2)CC1"
DISTANT_DRUG = "CCCCCCCCCCCC(=O)O"  # Lauric acid — distant aliphatic chain, OOD for kinase set
PAINS_QUINONE = "O=C1C=CC(=O)C=C1CCc1ccccc1"
PAINS_CATECHOL = "Oc1c(O)ccc(CCC(=O)O)c1"


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_aidd_audit_cleans_invalid_multicomponent_inorganic_and_duplicates(tmp_path: Path) -> None:
    candidates = _write_csv(
        tmp_path / "candidates.csv",
        ["molecule_id", "smiles"],
        [
            ["CAND_1", IMATINIB_ANALOG],
            ["CAND_DUP", IMATINIB_ANALOG],
            ["CAND_BAD", "C1CC"],  # unclosed ring
            ["CAND_SALT", "CC(=O)Oc1ccccc1C(=O)O.[Na+]"],  # multi-component salt
            ["CAND_INORG", "[Pt](Cl)(Cl)(N)N"],  # inorganic / no carbon
            ["CAND_TINY", "CCO"],  # too few heavy atoms (< 6)
        ],
    )
    summary = run_aidd_audit(candidates)

    counts = summary["counts"]
    assert counts["input_molecules"] == 6
    assert counts["invalid_smiles"] == 1
    assert counts["multicomponent_excluded"] == 1
    assert counts["non_small_molecule_excluded"] == 2
    assert counts["duplicates_excluded"] == 1
    assert counts["retained_candidates"] == 1
    assert summary["chemistry_backend"] in {"rdkit", "builtin_smiles_graph"}

    by_id = {row["molecule_id"]: row for row in summary["rows"]}
    assert by_id["CAND_1"]["decision"] == "RECOMMEND"
    assert by_id["CAND_DUP"]["decision"] == "REJECT_DUPLICATE"
    assert by_id["CAND_DUP"]["duplicate_of"] == "CAND_1"
    assert by_id["CAND_BAD"]["decision"] == "REJECT_QC"
    assert by_id["CAND_SALT"]["decision"] == "REJECT_QC"
    assert by_id["CAND_INORG"]["decision"] == "REJECT_QC"


def test_aidd_audit_detects_training_overlap_ad_pains_and_docking_risks(tmp_path: Path) -> None:
    training = _write_csv(
        tmp_path / "training.csv",
        ["molecule_id", "smiles", "pic50"],
        [
            ["CHEMBL941", IMATINIB, 8.1],
            ["TRAIN_2", "COc1cc2ncnc(Nc3ccc(F)c(Cl)c3)c2cc1OCCCN1CCOCC1", 7.6],
        ],
    )
    candidates = _write_csv(
        tmp_path / "candidates.csv",
        ["molecule_id", "smiles", "predicted_pic50", "active_prob", "vina_score", "redock_rmsd"],
        [
            ["CAND_OVERLAP", IMATINIB_ALT_ORDER, 8.2, 0.95, -13.1, 0.35],
            ["CAND_GOOD", IMATINIB_ANALOG, 7.9, 0.92, -11.8, 0.42],
            ["CAND_OOD_TRAP", DISTANT_DRUG, 8.4, 0.91, -6.2, 0.90],
            ["CAND_QUINONE", PAINS_QUINONE, 7.5, 0.85, -8.5, 0.70],
            ["CAND_CATECHOL", PAINS_CATECHOL, 7.2, 0.80, -8.1, 0.80],
            [
                "CAND_BAD_RMSD",
                "Cc1ccc(NC(=O)c2ccc(CN3CCN(CCC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1",
                7.4,
                0.88,
                -10.5,
                3.40,
            ],
        ],
    )

    summary = run_aidd_audit(candidates, training_path=training)
    by_id = {row["molecule_id"]: row for row in summary["rows"]}

    assert by_id["CAND_OVERLAP"]["in_training_set"] is True
    assert by_id["CAND_OVERLAP"]["decision"] == "REJECT_TRAINING_OVERLAP"

    assert by_id["CAND_GOOD"]["applicability_domain"] == "IN_DOMAIN"
    assert by_id["CAND_GOOD"]["max_tanimoto"] >= 0.40
    assert by_id["CAND_GOOD"]["pains_clean"] is True
    assert by_id["CAND_GOOD"]["decision"] == "RECOMMEND"

    assert by_id["CAND_OOD_TRAP"]["applicability_domain"] == "OUT_OF_DOMAIN"
    assert by_id["CAND_OOD_TRAP"]["max_tanimoto"] < 0.30
    assert "HIGH_SCORE_OUT_OF_DOMAIN_RISK" in by_id["CAND_OOD_TRAP"]["audit_flags"]
    assert by_id["CAND_OOD_TRAP"]["decision"] == "REJECT_OOD"

    assert by_id["CAND_QUINONE"]["pains_clean"] is False
    assert "quinone" in by_id["CAND_QUINONE"]["pains_alerts"]
    assert by_id["CAND_QUINONE"]["decision"] == "REJECT_PAINS"

    assert by_id["CAND_CATECHOL"]["pains_clean"] is False
    assert "catechol" in by_id["CAND_CATECHOL"]["pains_alerts"]
    assert by_id["CAND_CATECHOL"]["decision"] == "REJECT_PAINS"

    assert "REDOCK_RMSD_FAIL" in by_id["CAND_BAD_RMSD"]["audit_flags"]


def test_aidd_audit_parses_sdf_molecular_library(tmp_path: Path) -> None:
    import importlib

    chem = importlib.import_module("rdkit.Chem")
    sdf_path = tmp_path / "library.sdf"
    writer = chem.SDWriter(str(sdf_path))
    for mid, smi, pic50 in (
        ("SDF_IMATINIB_ET", IMATINIB_ANALOG, "8.05"),
        ("SDF_QUINONE", PAINS_QUINONE, "7.20"),
    ):
        mol = chem.MolFromSmiles(smi)
        assert mol is not None
        mol.SetProp("_Name", mid)
        mol.SetProp("predicted_pic50", pic50)
        writer.write(mol)
    writer.close()

    summary = run_aidd_audit(sdf_path)
    assert summary["chemistry_backend"] == "rdkit"
    by_id = {row["molecule_id"]: row for row in summary["rows"]}
    assert by_id["SDF_IMATINIB_ET"]["decision"] == "RECOMMEND"
    assert by_id["SDF_QUINONE"]["decision"] == "REJECT_PAINS"


def test_aidd_audit_writes_sha256_manifest_and_markdown_report(tmp_path: Path) -> None:
    training = _write_csv(tmp_path / "train.csv", ["molecule_id", "smiles"], [["T1", IMATINIB]])
    candidates = _write_csv(
        tmp_path / "cand.csv",
        ["molecule_id", "smiles", "predicted_pic50"],
        [["C1", IMATINIB_ANALOG, 7.8], ["C2", DISTANT_DRUG, 8.1]],
    )
    out_dir = tmp_path / "audit_out"
    summary = run_aidd_audit(candidates, training_path=training, output_dir=out_dir)

    expected_files = {
        "aidd_audit_results.csv",
        "aidd_audit_summary.json",
        "aidd_audit_report.md",
        "manifest.json",
    }
    assert expected_files <= {p.name for p in out_dir.iterdir()}

    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["inputs"]["candidates_sha256"] == sha256(candidates.read_bytes()).hexdigest()
    assert manifest["inputs"]["training_sha256"] == sha256(training.read_bytes()).hexdigest()
    for name, expected_hash in manifest["artifacts"].items():
        actual_hash = sha256((out_dir / name).read_bytes()).hexdigest()
        assert actual_hash == expected_hash
    assert manifest["chemistry_backend"] == summary["chemistry_backend"]

    report_md = (out_dir / "aidd_audit_report.md").read_text(encoding="utf-8")
    assert "AIDD Molecular QC & Applicability Domain Audit Report" in report_md
    assert "Evidence Boundary" in report_md
    assert "C1" in report_md


def test_aidd_skill_is_discoverable_and_verifiable_by_skill_catalog() -> None:
    catalog = SkillCatalog(ROOT / "skills", root_id="builtin")
    scan = catalog.scan()
    assert scan.errors == ()
    record = next((r for r in scan.records if r.name == "aidd-molecule-audit"), None)
    assert record is not None

    snapshot = catalog.snapshot(
        record,
        locally_authorized_tools={"aidd_molecule_audit", "read_context_record"},
    )
    assert snapshot.name == "aidd-molecule-audit"
    assert snapshot.granted_tools == frozenset({"aidd_molecule_audit", "read_context_record"})
    assert any(ref.relative_path == "protocol.md" for ref in snapshot.references)
    assert "Tanimoto" in snapshot.content or any(
        "Tanimoto" in r.content for r in snapshot.references
    )
