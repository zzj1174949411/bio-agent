"""Integration tests for conversation step artifacts and deterministic Agent audit context."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def _local_settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "data" / "checkpoints.sqlite",
        workbench_db=tmp_path / "data" / "workbench.sqlite",
    )


def _csrf_headers(client: TestClient) -> dict[str, str]:
    boot = client.get("/api/v1/workbench/bootstrap")
    assert boot.status_code == 200
    return {"X-CSRF-Token": boot.json()["csrf_token"]}


def test_conversation_step_artifacts_and_deterministic_audit_context(tmp_path: Path) -> None:
    app = create_app(settings=_local_settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        headers = _csrf_headers(client)
        proj = client.post(
            "/api/v1/workbench/projects", json={"title": "Unified Lab"}, headers=headers
        )
        assert proj.status_code == 201
        project_id = proj.json()["id"]

        chat_a = client.post(
            "/api/v1/workbench/conversations",
            json={"project_id": project_id, "title": "ABL1 + Omics"},
            headers=headers,
        ).json()["id"]
        chat_b = client.post(
            "/api/v1/workbench/conversations",
            json={"project_id": project_id, "title": "Other Chat"},
            headers=headers,
        ).json()["id"]

        # Run AIDD molecule demo and 1IEP 3D pocket run bound to chat_a
        demo = client.post(
            f"/api/v1/control-center/aidd/demo?conversation_id={chat_a}",
            json={},
            headers=headers,
        )
        assert demo.status_code == 201, demo.text
        aidd_run_id = demo.json()["run_id"]

        pocket = client.post(
            f"/api/v1/control-center/aidd/pocket-run?conversation_id={chat_a}",
            json={},
            headers=headers,
        )
        assert pocket.status_code == 201, pocket.text
        pocket_run_id = pocket.json()["run_id"]

        # List step artifacts for chat_a -> should contain both steps in order
        steps_resp = client.get(f"/api/v1/workbench/conversations/{chat_a}/step-artifacts")
        assert steps_resp.status_code == 200, steps_resp.text
        steps = steps_resp.json()["steps"]
        assert len(steps) == 2
        assert steps[0]["step_index"] == 1
        assert steps[0]["run_id"] == aidd_run_id
        assert steps[1]["step_index"] == 2
        assert steps[1]["run_id"] == pocket_run_id

        aidd_files = {f["name"]: f for f in steps[0]["artifacts"]}
        assert "aidd_audit_results.csv" in aidd_files
        assert aidd_files["aidd_audit_results.csv"]["preview_kind"] == "aidd_molecules_2d"
        assert aidd_files["aidd_audit_results.csv"]["sha256"]

        pocket_files = {f["name"]: f for f in steps[1]["artifacts"]}
        assert "pocket_3d.json" in pocket_files
        assert pocket_files["pocket_3d.json"]["preview_kind"] == "pocket_3d"

        # chat_b must not see chat_a's bound AIDD steps
        other_steps = client.get(f"/api/v1/workbench/conversations/{chat_b}/step-artifacts")
        assert other_steps.status_code == 200
        assert other_steps.json()["steps"] == []

        # Build deterministic audit context for selected files
        ctx_resp = client.post(
            f"/api/v1/workbench/conversations/{chat_a}/artifact-audit-context",
            json={
                "items": [
                    {
                        "source_kind": "aidd",
                        "run_id": aidd_run_id,
                        "filename": "aidd_audit_results.csv",
                    },
                    {"source_kind": "aidd", "run_id": pocket_run_id, "filename": "pocket_3d.json"},
                ]
            },
            headers=headers,
        )
        assert ctx_resp.status_code == 200, ctx_resp.text
        ctx = ctx_resp.json()
        assert len(ctx["items"]) == 2
        md = ctx["audit_context_markdown"]
        assert aidd_run_id in md
        assert "HIGH_SCORE_OUT_OF_DOMAIN_RISK" in md
        assert "1IEP" in md
        assert ctx["items"][0]["sha256"] == aidd_files["aidd_audit_results.csv"]["sha256"]

        # Cross-conversation audit context request must be rejected with 404
        forbidden_ctx = client.post(
            f"/api/v1/workbench/conversations/{chat_b}/artifact-audit-context",
            json={
                "items": [
                    {
                        "source_kind": "aidd",
                        "run_id": aidd_run_id,
                        "filename": "aidd_audit_results.csv",
                    },
                ]
            },
            headers=headers,
        )
        assert forbidden_ctx.status_code == 404
