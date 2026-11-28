import time
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_catalog_and_constraint_check_are_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = create_app(Settings(
        _env_file=None, deepseek_api_key=None,
        data_dir=tmp_path / "data", runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "checkpoint.sqlite",
        workbench_db=tmp_path / "workbench.sqlite",
    ))
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        # Exercise unavailable research tools regardless of locally installed R packages.
        monkeypatch.setattr(app.state.dependencies.research._runner, "package_versions", lambda: {})
        root = "/api/v1/workflows"
        assert client.post(f"{root}/tool-check", json={
            "constraint": {"mode": "auto"},
        }).status_code == 403
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        listed = client.get(f"{root}/capabilities")
        assert listed.status_code == 200
        tools = {item["id"]: item for item in listed.json()["items"]}
        assert tools["deseq2"]["status"] == "verified"
        assert "entrypoint" not in listed.text and "renv.lock" not in listed.text
        blocked = client.post(f"{root}/tool-check", json={"constraint": {"tool_id": "edgeR"}})
        assert blocked.status_code == 200
        assert blocked.json() == {"selected": None, "reason": "TOOL_UNAVAILABLE"}
        assert not list((tmp_path / "runs").iterdir())
        foreign = client.post(f"{root}/tool-check", json={
            "constraint": {"tool_id": "deseq2", "method_evidence": [str(uuid4())]},
        })
        assert foreign.status_code == 422
        assert "METHOD_EVIDENCE_NOT_SELECTED" in foreign.text


def test_workflow_approval_and_restart_execute_two_real_deseq2_steps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    libraries = sorted((root / "renv" / "library").glob("*/R-*/**/DESeq2"))
    if libraries:
        monkeypatch.setenv("R_LIBS", str(libraries[0].parent))
    settings = Settings(
        _env_file=None, deepseek_api_key=None,
        data_dir=tmp_path / "data", runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "checkpoint.sqlite", workbench_db=tmp_path / "workbench.sqlite",
    )

    def csrf(client):
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]

    with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as client:
        csrf(client)
        uploaded = client.post("/api/v1/datasets", files={
            name: (f"{name}.csv", (root / "tests" / "fixtures" / f"{name}_deseq2.csv").read_bytes())
            for name in ("counts", "metadata")
        })
        assert uploaded.status_code == 201, uploaded.text
        step = {
            "id": "fit", "title": "Fit AD versus control",
            "input": {"kind": "raw_counts", "dataset_id": uploaded.json()["dataset_id"]},
            "tool": {"tool_id": "deseq2", "version": "1.50.2"},
            "comparison": {"factor": "condition", "numerator": "AD", "denominator": "Control"},
            "options": {"lfc_shrink": False},
            "outputs": [
                {"id": "table", "kind": "table", "name": "all_results.csv"},
                {"id": "pca", "kind": "figure", "name": "pca.png"},
                {"id": "html", "kind": "report", "name": "report.html"},
            ],
        }
        created = client.post("/api/v1/workflows/runs", json={"draft": {
            "title": "Two independently configured analyses",
            "steps": [step, {**step, "id": "sensitivity", "depends_on": ["fit"],
                             "options": {"lfc_shrink": False, "alpha": 0.1}}],
        }})
        assert created.status_code == 201, created.text
        record = created.json()
        address = f"/api/v1/workflows/runs/{record['id']}"
        assert record["status"] == "AWAITING_APPROVAL"
        assert client.post(f"{address}/advance", json={"revision": 1}).status_code == 409
        assert not list((tmp_path / "runs").iterdir())
        approved = client.post(f"{address}/approve", json={
            "revision": 1, "sha256": record["plan"]["sha256"],
        })
        assert approved.status_code == 200 and approved.json()["approved"]

    # A new app process would rebuild the same store and reuse the approval snapshot.
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as restarted:
        csrf(restarted)
        assert restarted.get(address).json()["status"] == "APPROVED"
        deadline = time.monotonic() + 130
        while time.monotonic() < deadline:
            result = restarted.post(f"{address}/advance", json={"revision": 1})
            assert result.status_code == 200, result.text
            observed = result.json()
            if observed["status"] == "COMPLETED":
                break
            assert observed["status"] == "RUNNING", observed
            time.sleep(0.15)
        else:
            pytest.fail("workflow did not complete")
        assert len({entry["child_run_id"] for entry in observed["steps"]}) == 2
        for entry in observed["steps"]:
            assert entry["state"] == "COMPLETED"
            assert len(entry["artifacts"]) == 3
            for artifact in entry["artifacts"]:
                artifact_id = artifact["artifact_id"]
                uri = f"/api/v1/runs/{entry['child_run_id']}/artifacts/{artifact_id}"
                downloaded = restarted.get(uri)
                assert downloaded.status_code == 200
                assert sha256(downloaded.content).hexdigest() == artifact["sha256"]
        events = restarted.get(f"{address}/events").json()
        assert sum(event["kind"] == "COMPLETED" for event in events) == 2
        assert len(list((tmp_path / "runs").iterdir())) == 2
