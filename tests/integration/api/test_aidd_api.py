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
        assert eval_body["run_id"]
        assert eval_body["architecture_inversion"]["detected"] is True
        assert eval_body["architecture_inversion"]["source_shift_best_model"] == "Morgan3_RF"
        assert len(eval_body["source_bias_attribution"]) >= 3
        assert (
            client.get(
                f"{root}/runs/{eval_body['run_id']}/artifacts/aidd_split_eval_report.md"
            ).status_code
            == 200
        )

        md_res = client.post(f"{root}/md-demo")
        assert md_res.status_code == 200, md_res.text
        md_body = md_res.json()
        assert md_body["run_id"]
        assert md_body["evidence_boundary"]["short_md_warning"] is True
        assert md_body["evidence_boundary"]["net_charge_comparability_caution"] is True
        assert len(md_body["complexes"]) == 3
        assert (
            client.get(
                f"{root}/runs/{md_body['run_id']}/artifacts/aidd_md_audit_report.md"
            ).status_code
            == 200
        )

        # Inline multiline SMILES batch audit (no CSV packaging required)
        smiles_res = client.post(
            f"{root}/smiles",
            json={
                "smiles_text": f"MOL_A,{IMATINIB_ANALOG}\nMOL_OOD,{DISTANT}",
                "use_demo_training": True,
                "label": "Inline SMILES Check",
            },
        )
        assert smiles_res.status_code == 201, smiles_res.text
        smiles_body = smiles_res.json()
        assert smiles_body["run_id"]
        assert smiles_body["counts"]["input_molecules"] == 2
        assert smiles_body["counts"]["recommended"] == 1
        assert smiles_body["counts"]["ood_excluded"] == 1

        # Custom OOF CSV upload for Layer 1 split evaluation
        oof_csv = (
            "split,model,molecule_id,source_group,y_true,y_pred,max_tanimoto\n"
            "random,RF,M1,G1,8.0,7.5,0.85\n"
            "random,RF,M2,G1,6.0,6.5,0.80\n"
            "random,MLP,M1,G1,8.0,7.9,0.85\n"
            "random,MLP,M2,G1,6.0,6.1,0.80\n"
            "source,RF,M3,S1,5.0,6.5,0.22\n"
            "source,RF,M4,S1,6.0,7.5,0.25\n"
            "source,MLP,M3,S1,5.0,8.8,0.22\n"
            "source,MLP,M4,S1,6.0,9.5,0.25\n"
        )
        oof_res = client.post(
            f"{root}/eval-splits",
            data={"ad_threshold": "0.30", "min_group_size": "2"},
            files={"oof_predictions": ("oof.csv", oof_csv.encode("utf-8"), "text/csv")},
        )
        assert oof_res.status_code == 201, oof_res.text
        oof_body = oof_res.json()
        assert oof_body["run_id"]
        assert oof_body["mode"] == "configured_oof_csv"
        assert oof_body["architecture_inversion"]["detected"] is True
        assert (
            client.get(f"{root}/runs/{oof_body['run_id']}/artifacts/manifest.json").status_code
            == 200
        )

        # Custom MD/MM-GBSA CSV upload for Layer 3 physical audit
        md_csv = (
            "complex_id,role,net_charge,simulation_ns,ligand_rmsd_last_half,"
            "persistent_hbond_count,dvdw,deel,degb,desurf,dg_bind\n"
            "CompA,candidate,0,5.0,1.2,3,-55.0,-30.0,40.0,-8.0,-53.0\n"
            "CompB,candidate,0,5.0,2.6,0,-58.0,-5.0,32.0,-7.5,-38.5\n"
        )
        md_upload_res = client.post(
            f"{root}/md-audit",
            data={"max_ligand_rmsd": "2.0", "min_persistent_hbonds": "2"},
            files={"md_summary": ("md.csv", md_csv.encode("utf-8"), "text/csv")},
        )
        assert md_upload_res.status_code == 201, md_upload_res.text
        md_upload_body = md_upload_res.json()
        assert md_upload_body["run_id"]
        assert md_upload_body["mode"] == "configured_md_csv"
        assert (
            client.get(
                f"{root}/runs/{md_upload_body['run_id']}/artifacts/manifest.json"
            ).status_code
            == 200
        )

        # 2D molecule SVG depiction endpoint
        svg_res = client.get(f"{root}/depict", params={"smiles": IMATINIB})
        assert svg_res.status_code == 200
        assert "image/svg+xml" in svg_res.headers["content-type"]
        assert "<svg" in svg_res.text
        assert client.get(f"{root}/depict", params={"smiles": "C1CC"}).status_code == 422

        # 3D crystal pocket demo & custom PDB upload
        pocket_res = client.get(f"{root}/pocket-demo")
        assert pocket_res.status_code == 200
        pocket_body = pocket_res.json()
        assert pocket_body["pdb_id"] == "1IEP"
        assert pocket_body["summary"]["ligand_atoms"] == 37

        # Large (> 64 KB) CSV upload must not be blocked by LocalAccessMiddleware's 32 KB default
        big_rows = ["molecule_id,smiles,predicted_pic50"] + [
            f"BIG_{idx},{IMATINIB_ANALOG},7.50" for idx in range(950)
        ]
        big_csv = ("\n".join(big_rows) + "\n").encode("utf-8")
        assert len(big_csv) > 64 * 1024
        big_res = client.post(
            f"{root}/audit",
            data={"label": "Large >64KB Batch"},
            files={"candidates": ("big.csv", big_csv, "text/csv")},
        )
        assert big_res.status_code == 201, big_res.text
        assert big_res.json()["counts"]["input_molecules"] == 950
