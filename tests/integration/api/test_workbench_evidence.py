import sys
from pathlib import Path

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings

sys.path.insert(0, str(Path(__file__).parents[2] / "unit" / "knowledge"))
from test_evidence import evidence_fixture  # noqa: E402, F401
from test_retrieval import engine, prepared  # noqa: E402, F401


def test_evidence_routes_owner_and_csrf(tmp_path):
    settings = Settings(
        _env_file=None,
        deepseek_api_key=None,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    )
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        token = client.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        client.headers["X-CSRF-Token"] = token
        project = client.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = client.post(
            "/api/v1/workbench/conversations", json={"title": "c", "project_id": project["id"]}
        ).json()
        prefix = f"/api/v1/workbench/conversations/{chat['id']}/evidence-bundles"
        client.cookies.clear()
        response = client.get(prefix + "/00000000-0000-0000-0000-000000000001")
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "KNOWLEDGE_TURN_MISMATCH"


def test_local_api_bundle_annotation_and_revocation(evidence_fixture, tmp_path):  # noqa: F811
    from hashlib import sha256
    from types import SimpleNamespace

    f = evidence_fixture
    app = create_app(
        Settings(
            _env_file=None,
            deepseek_api_key=None,
            data_dir=tmp_path / "api",
            runs_dir=tmp_path / "runs",
            checkpoint_db=tmp_path / "cp",
            workbench_db=tmp_path / "apiwb",
        )
    )
    with TestClient(app, base_url="http://localhost") as client:
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        project = client.post("/api/v1/workbench/projects", json={"title": "cookie"}).json()
        client.post(
            "/api/v1/workbench/conversations", json={"project_id": project["id"], "title": "cookie"}
        )
        token = client.cookies.get("bioagent_workbench_owner")
        f.wb.bind_conversation_owner(f.chat.id, sha256(token.encode()).hexdigest())
        deps = app.state.dependencies
        original = deps.workbench, deps.answer_service, deps.knowledge_service
        deps.workbench, deps.answer_service = f.wb, f.service.bridge.answers
        deps.knowledge_service = SimpleNamespace(store=f.engine.store)
        try:
            route = f"/api/v1/workbench/conversations/{f.chat.id}/evidence-bundles"
            payload = {
                "turn_id": str(f.turn.id),
                "ask_id": str(f.task.id),
                "chunk_ids": [str(f.cited_chunk_id)],
            }
            response = client.post(route, json=payload)
            assert response.status_code == 201, response.text
            bundle = response.json()
            assert client.get(route + "/" + bundle["id"]).json() == bundle
            note_route = f"/api/v1/knowledge/documents/{f.doc['id']}/notes"
            response = client.post(
                note_route,
                json={
                    "kind": "source_comment",
                    "body": "check",
                    "conversation_id": str(f.chat.id),
                    "bundle_id": bundle["id"],
                    "chunk_id": str(f.cited_chunk_id),
                },
            )
            assert response.status_code == 201, response.text
            assert response.json()["source_status"] == "valid"
            assert client.post(route, json={**payload, "path": "forged"}).status_code == 422
            assert (
                client.post(
                    route, json={**payload, "chunk_ids": [str(f.uncited_chunk_id)]}
                ).status_code
                == 422
            )
            assert (
                client.post(
                    route, json=payload, headers={"Origin": "https://evil.example"}
                ).status_code
                == 403
            )
            assert (
                client.post(route, json=payload, headers={"X-CSRF-Token": "wrong"}).status_code
                == 403
            )
            f.rebuild_source()
            assert client.get(route + "/" + bundle["id"]).status_code == 409
            visible = client.get(note_route).json()["items"][0]
            assert visible["body"] == "check" and visible["source_status"] == "stale"
            assert visible["source_content"] is None
            client.cookies.clear()
            assert client.get(route + "/" + bundle["id"]).status_code == 403
        finally:
            deps.workbench, deps.answer_service, deps.knowledge_service = original


def test_research_run_integrity_uses_real_manifest_and_hashes(evidence_fixture, tmp_path):  # noqa: F811
    import json
    from hashlib import sha256
    from types import SimpleNamespace
    from uuid import UUID

    import pytest
    from starlette.requests import Request
    sys.path.insert(0, str(Path(__file__).parent))
    from test_artifacts import _completed_app

    from bioagent.api.knowledge_article_routes import articles
    from bioagent.artifacts.manager import ArtifactManager
    from bioagent.artifacts.manifest import RunManifest
    from bioagent.domain.plans import AnalysisPlan
    from bioagent.execution.controller import calculate_plan_hash
    from bioagent.knowledge.evidence_models import SourceNoteCreate
    from bioagent.knowledge.store import KnowledgeError

    f = evidence_fixture
    _, run_id, _ = _completed_app(tmp_path / "synthetic")
    manager = ArtifactManager(tmp_path / "synthetic" / "runs")
    path = manager.resolve(run_id, "manifest.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    plan = AnalysisPlan(dataset_id=raw["dataset_id"], comparison=raw["comparison"])
    raw["plan_hash"] = calculate_plan_hash(plan)
    raw["approvals"][0]["plan_hash"] = raw["plan_hash"]
    report = manager.write_bytes(run_id, "report/report.html", b"<p>synthetic, no R executed</p>")
    raw["artifacts"].append(report.model_dump(mode="json"))
    manifest = RunManifest.model_validate(raw)
    path.write_text(manifest.model_dump_json(), encoding="utf-8")
    state = {
        "status": "COMPLETED",
        "dataset_id": raw["dataset_id"],
        "plan_revision": 1,
        "plan": plan.model_dump(mode="json"),
    }
    f.wb.set_run_id(f.turn.id, UUID(run_id))
    cookie = "a" * 43
    f.wb.bind_conversation_owner(f.chat.id, sha256(cookie.encode()).hexdigest())
    request = Request(
        {"type": "http", "headers": [(b"cookie", ("bioagent_workbench_owner=" + cookie).encode())]}
    )
    deps = SimpleNamespace(
        workbench=f.wb,
        answer_service=f.service.bridge.answers,
        knowledge_service=SimpleNamespace(store=f.engine.store),
        artifact_manager=manager,
        analysis_service=SimpleNamespace(read_run=lambda _: state),
        geo_repository=None,
        geo_search_repository=None,
    )
    service = articles(deps, request)
    payload = SourceNoteCreate(
        kind="research",
        body="interpret carefully",
        conversation_id=f.chat.id,
        turn_id=f.turn.id,
        ask_id=f.task.id,
        run_id=UUID(run_id),
    )
    note = service.create_note(f.doc["id"], payload)
    assert note.source_status == "valid"
    manager.resolve(run_id, "attempts/result/results.csv").write_bytes(b"tampered results")
    with pytest.raises(KnowledgeError, match="EVIDENCE_STALE"):
        service.create_note(f.doc["id"], payload)
    visible = service.list_notes(f.doc["id"]).items[0]
    assert visible.body == "interpret carefully" and visible.source_content is None
