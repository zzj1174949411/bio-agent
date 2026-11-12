from uuid import uuid1, uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.knowledge.retrieval import RetrievalEngine
from bioagent.knowledge.service import KnowledgeService


@pytest.fixture(autouse=True)
def no_background_processing(monkeypatch):
    monkeypatch.setattr(KnowledgeService, "start", lambda *args, **kwargs: None)
    monkeypatch.setattr(RetrievalEngine, "start", lambda *args, **kwargs: None)


def app_for(tmp_path):
    return create_app(
        Settings(
            _env_file=None,
            deepseek_api_key=None,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            checkpoint_db=tmp_path / "cp.sqlite",
            workbench_db=tmp_path / "wb.sqlite",
            knowledge_dir=tmp_path / "knowledge",
        )
    )


def test_monitor_api_metadata_and_original_integrity(tmp_path):
    app = app_for(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        route = "/api/v1/control-center/knowledge"
        response = client.get(route)
        assert response.status_code == 200, response.text
        assert response.json()["scope_total"] == 0
        store = app.state.dependencies.knowledge_service.store
        base = store.create_base("library")
        content = b"%PDF-fixture"
        doc = store.import_pdf(base["id"], "<img>.pdf", content)["document"]
        data = client.get(route, params={"base_id": base["id"]}).json()
        assert data["scope_total"] == data["filtered_total"] == 1
        assert data["items"][0]["filename"] == "<img>.pdf"
        assert data["items"][0]["current_revision"] == doc["current_revision"]
        pdf = f"/api/v1/knowledge/documents/{doc['id']}/pdf"
        assert client.get(pdf).content == content
        store._path("documents", doc["id"], "original.pdf").write_bytes(b"tampered")
        assert client.get(route).status_code == 200  # metadata is not integrity proof
        assert client.get(pdf).status_code == 503
        assert store.job(doc["job"]["id"])["status"] == "QUEUED"


def test_boundary_invalid_query_and_deleted_base(tmp_path):
    app = app_for(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        route = "/api/v1/control-center/knowledge"
        assert client.get(route, headers={"host": "attacker.test"}).status_code == 403
        assert client.get(route, headers={"origin": "https://attacker.test"}).status_code == 403
        for params in (
            {"status": "private-key"},
            {"base_id": "private-key"},
            {"limit": 101},
            {"base_id": str(uuid1())},
        ):
            response = client.get(route, params=params)
            assert response.status_code == 422 and "private-key" not in response.text
        assert client.get(route, params={"base_id": str(uuid4())}).status_code == 404


def test_storage_error_is_safe(tmp_path, monkeypatch):
    from contextlib import contextmanager

    app = app_for(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:

        @contextmanager
        def broken():
            raise OSError("private-key /private/path")
            yield

        with monkeypatch.context() as patch:
            patch.setattr(app.state.dependencies.knowledge_service.store, "_db", broken)
            response = client.get("/api/v1/control-center/knowledge")
            assert response.status_code == 503
            assert response.json() == {"detail": {"code": "KNOWLEDGE_MONITOR_UNAVAILABLE"}}
