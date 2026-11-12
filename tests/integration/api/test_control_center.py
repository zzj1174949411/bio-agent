from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.knowledge.store import KnowledgeStore


def settings(tmp_path):
    return Settings(
        _env_file=None, deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite", knowledge_dir=tmp_path / "knowledge",
    )


def test_monitor_jobs_current_revision_deleted_and_reopened(tmp_path):
    store = KnowledgeStore(tmp_path)
    base = store.create_base("papers")
    doc = store.import_pdf(base["id"], "private.pdf", b"%PDF-fixture")["document"]
    first = store.monitor_jobs(limit=501)
    assert len(first) == 1 and first[0]["id"] == doc["job"]["id"]
    store.fail(doc["job"]["id"], "SYNTHETIC")
    retry = store.retry(doc["id"])
    assert KnowledgeStore(tmp_path).monitor_jobs(limit=501)[0]["id"] == retry["id"]
    store.delete_base(base["id"])
    assert store.monitor_jobs(limit=501) == []


def test_snapshot_real_sources_and_local_boundary(tmp_path):
    configured = settings(tmp_path)
    app = create_app(configured)
    route = "/api/v1/control-center/snapshot"
    with TestClient(app, base_url="http://localhost") as client:
        deps = app.state.dependencies
        run = str(uuid4())
        deps.run_repository.write(run, {
            "run_id": run, "dataset_id": str(uuid4()), "status": "AWAITING_APPROVAL",
            "plan_revision": 1,
        })
        store = deps.knowledge_service.store
        base = store.create_base("papers")
        doc = store.import_pdf(base["id"], "private.pdf", b"%PDF-fixture")["document"]
        response = client.get(route)
        assert response.status_code == 200, response.text
        data = response.json()
        assert {t["source_id"] for t in data["tasks"]} == {"bioagent", "rag"}
        assert data["counts"]["WAITING"] == 1 and data["counts"]["QUEUED"] == 1
        assert all(t["started_at"] is None for t in data["tasks"])
        assert "private.pdf" not in response.text
        assert store.job(doc["job"]["id"])["status"] == "QUEUED"  # GET never starts work
        assert client.get(route, headers={"host": "attacker.test"}).status_code == 403
        assert client.get(route, headers={"origin": "https://attacker.test"}).status_code == 403
        assert client.post(route).status_code == 403  # boundary before method dispatch
        bootstrap = client.get("/api/v1/workbench/bootstrap").json()
        client.headers["X-CSRF-Token"] = bootstrap["csrf_token"]
        assert client.post(route).status_code in {404, 405}


def test_invalid_completed_is_not_success_and_corrupt_index_is_visible(tmp_path):
    app = create_app(settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        repo = app.state.dependencies.run_repository
        for status in ("COMPLETED", "RUNNING"):
            run = str(uuid4())
            path = repo.write(run, {"run_id": run, "dataset_id": str(uuid4()), "status": status})
            if status == "RUNNING":
                path.write_text("not json private-secret", encoding="utf-8")
        response = client.get("/api/v1/control-center/snapshot")
        assert response.status_code == 200
        data = response.json()
        assert data["counts"]["UNKNOWN"] == 2 and data["counts"]["SUCCEEDED"] == 0
        assert data["sources"][0]["availability"] == "DEGRADED"
        assert "private-secret" not in response.text
        corrupt = next(t for t in data["tasks"] if t["raw_status"] == "UNKNOWN")
        assert corrupt["updated_at"] is None


def test_unavailable_rag_preserves_analysis_and_does_not_expose_error(tmp_path, monkeypatch):
    app = create_app(settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        deps = app.state.dependencies
        run = str(uuid4())
        deps.run_repository.write(run, {
            "run_id": run, "dataset_id": str(uuid4()), "status": "RUNNING",
        })

        def broken(**kwargs):
            raise OSError("private-key C:/private/database.sqlite")

        monkeypatch.setattr(deps.knowledge_service.store, "monitor_jobs", broken)
        response = client.get("/api/v1/control-center/snapshot")
        assert response.status_code == 200
        assert response.json()["counts"]["RUNNING"] == 1
        assert response.json()["sources"][1]["availability"] == "UNAVAILABLE"
        assert "private-key" not in response.text and "database.sqlite" not in response.text
