"""Integration tests for the AIDD molecular audit API routes."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings

IMATINIB = "Cc1ccc(NC(=O)c2ccc(CN3CCN(C)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1"
IMATINIB_ANALOG = "Cc1ccc(NC(=O)c2ccc(CN3CCN(CC)CC3)cc2)cc1Nc1nccc(-c2cccnc2)n1"
DISTANT = "CCCCCCCCCCCC(=O)O"


def test_aidd_demo_upload_history_and_artifact_download(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        deepseek_api_key=None,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
        knowledge_dir=tmp_path / "knowledge",
    )
    app = create_app(settings, {"planner": object(), "executor": object(), "graph": object()})
    with TestClient(app, base_url="http://localhost") as client:
        root = "/api/v1/control-center/aidd"
        assert client.get(f"{root}/runs").status_code == 200
        assert client.get(f"{root}/runs").json()["items"] == []
        # CSRF required for POST
        assert client.post(f"{root}/demo").status_code == 403

        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        demo_res = client.post(f"{root}/demo")
        assert demo_res.status_code == 201, demo_res.text
        demo = demo_res.json()
        assert demo["run_id"]
        assert demo["chemistry_backend"] in {"rdkit", "builtin_smiles_graph"}
        assert demo["counts"]["input_molecules"] >= 8
        assert demo["counts"]["recommended"] >= 1
        assert demo["counts"]["pains_excluded"] >= 1
        assert demo["counts"]["ood_excluded"] >= 1
        assert demo["counts"]["training_overlap_excluded"] >= 1

        # Download and verify SHA-256 against manifest
        manifest_res = client.get(f"{root}/runs/{demo['run_id']}/artifacts/manifest.json")
        assert manifest_res.status_code == 200
        manifest = manifest_res.json()
        report_res = client.get(f"{root}/runs/{demo['run_id']}/artifacts/aidd_audit_report.md")
        assert report_res.status_code == 200
        expected_report_hash = manifest["artifacts"]["aidd_audit_report.md"]
        assert sha256(report_res.content).hexdigest() == expected_report_hash
        assert client.get(f"{root}/runs/{demo['run_id']}/artifacts/secret.txt").status_code == 404

        # Custom CSV upload audit
        cand_csv = (
            "molecule_id,smiles,predicted_pic50\n"
            f"HIT_1,{IMATINIB_ANALOG},8.0\n"
            f"OOD_1,{DISTANT},8.3\n"
        )
        train_csv = f"molecule_id,smiles\nCHEMBL941,{IMATINIB}\n"
        upload_res = client.post(
            f"{root}/audit",
            data={"label": "ABL1 Custom Batch", "in_domain": "0.4", "borderline": "0.3"},
            files={
                "candidates": ("candidates.csv", cand_csv.encode("utf-8"), "text/csv"),
                "training": ("training.csv", train_csv.encode("utf-8"), "text/csv"),
            },
        )
        assert upload_res.status_code == 201, upload_res.text
        uploaded = upload_res.json()
        assert uploaded["label"] == "ABL1 Custom Batch"
        assert uploaded["counts"]["recommended"] == 1
        assert uploaded["counts"]["ood_excluded"] == 1

        listed = client.get(f"{root}/runs").json()["items"]
        assert len(listed) == 2
        fetched = client.get(f"{root}/runs/{uploaded['run_id']}").json()
        assert fetched["run_id"] == uploaded["run_id"]

        # Layer 1 split evaluation & Layer 3 MD/MM-GBSA physical audit demo routes
        eval_res = client.post(f"{root}/eval-demo")
        assert eval_res.status_code == 200, eval_res.text
        eval_body = eval_res.json()
        assert eval_body["architecture_inversion"]["detected"] is True
        assert eval_body["architecture_inversion"]["source_shift_best_model"] == "Morgan3_RF"
        assert len(eval_body["source_bias_attribution"]) >= 3

        md_res = client.post(f"{root}/md-demo")
        assert md_res.status_code == 200, md_res.text
        md_body = md_res.json()
        assert md_body["evidence_boundary"]["short_md_warning"] is True
        assert md_body["evidence_boundary"]["net_charge_comparability_caution"] is True
        assert len(md_body["complexes"]) == 3
