from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.knowledge.service import KnowledgeService


def test_articles_api_revision_security_and_notes(tmp_path, monkeypatch):
    monkeypatch.setattr(KnowledgeService, "start", lambda *a, **kw: None)
    app = create_app(
        Settings(
            _env_file=None,
            deepseek_api_key=None,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            checkpoint_db=tmp_path / "cp",
            workbench_db=tmp_path / "wb",
            knowledge_dir=tmp_path / "kb",
        )
    )
    with TestClient(app, base_url="http://localhost") as c:
        p = "/api/v1/knowledge"
        c.headers["X-CSRF-Token"] = c.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        base = c.post(p + "/bases", json={"name": "papers"}).json()["id"]
        doc = c.post(
            p + f"/bases/{base}/documents",
            files={"files": ("a.pdf", b"%PDF-fixture", "application/pdf")},
        ).json()["items"][0]["document"]["id"]
        route = p + f"/documents/{doc}"
        assert c.get(route + "/metadata").json()["revision"] == 0
        assert (
            c.patch(route + "/metadata", json={"expected_revision": 0, "title": " A "}).status_code
            == 200
        )
        assert c.patch(route + "/metadata", json={"expected_revision": 0}).status_code == 409
        assert c.get(p + f"/bases/{base}/articles?text=A").json()["total"] == 1
        assert c.get(p + f"/bases/{base}/articles?limit=101").status_code == 422
        assert (
            c.patch(
                route + "/metadata",
                json={"expected_revision": 1},
                headers={"origin": "https://evil.test"},
            ).status_code
            == 403
        )
        assert c.get(route + "/metadata", headers={"host": "evil.test"}).status_code == 403
        unsupported = c.post(route + "/notes", json={"body": "x", "kind": "research"})
        assert unsupported.json()["detail"]["code"] == "NOTE_KIND_UNSUPPORTED"
        note = c.post(route + "/notes", json={"body": "<b>text</b>"}).json()
        assert note["revision"] == 1
        assert (
            c.post(route + "/notes", json={"body": "x", "kind": "source_comment"}).status_code
            == 422
        )
        assert (
            c.patch(
                route + f"/notes/{note['id']}", json={"body": "new", "expected_revision": 1}
            ).status_code
            == 200
        )
        assert c.delete(route + f"/notes/{note['id']}?expected_revision=1").status_code == 409
        assert c.delete(route + f"/notes/{note['id']}?expected_revision=2").status_code == 204
        c.delete(p + f"/bases/{base}")
        assert c.get(route + "/metadata").status_code == 404
        assert c.get(route + "/notes").status_code == 404
