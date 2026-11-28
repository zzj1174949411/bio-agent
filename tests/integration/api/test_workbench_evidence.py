import sys
from pathlib import Path

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.services import PlanningServices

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
        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "EVIDENCE_NOT_FOUND"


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
            client.cookies.clear()  # Legacy binding above must not restrict this workspace.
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
            other = TestClient(app, base_url="http://localhost")
            other.portal = client.portal
            try:
                other.headers["X-CSRF-Token"] = other.get("/api/v1/workbench/bootstrap").json()[
                    "csrf_token"
                ]
                assert other.get(route + "/" + bundle["id"]).json() == bundle
                assert (
                    other.get(
                        f"/api/v1/workbench/conversations/{f.chat.id}/turns/{f.turn.id}/knowledge"
                    ).status_code
                    == 200
                )
                foreign = f.wb.create_conversation(f.chat.project_id, "another chat")
                foreign_route = f"/api/v1/workbench/conversations/{foreign.id}"
                assert (
                    other.get(foreign_route + "/evidence-bundles/" + bundle["id"]).status_code
                    != 200
                )
                assert (
                    other.post(foreign_route + "/evidence-bundles", json=payload).status_code != 201
                )
                assert (
                    other.patch(
                        foreign_route, json={"selected_evidence_bundle_ids": [bundle["id"]]}
                    ).status_code
                    != 200
                )
                assert other.get(foreign_route + f"/turns/{f.turn.id}/knowledge").status_code != 200
                selected = other.patch(
                    f"/api/v1/workbench/conversations/{f.chat.id}",
                    json={"selected_evidence_bundle_ids": [bundle["id"]]},
                )
                assert selected.status_code == 200
            finally:
                other.close()
            selection_route = f"/api/v1/workbench/conversations/{f.chat.id}"
            selected = client.patch(
                selection_route, json={"selected_evidence_bundle_ids": [bundle["id"]]}
            )
            assert selected.status_code == 200, selected.text
            assert client.get(selection_route + "/evidence-selection").json()[
                "selected_evidence_bundle_ids"
            ] == [bundle["id"]]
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
            research = client.post(
                note_route,
                json={
                    "kind": "research",
                    "body": "my interpretation",
                    "conversation_id": str(f.chat.id),
                    "bundle_id": bundle["id"],
                    "turn_id": str(f.turn.id),
                    "ask_id": str(f.task.id),
                },
            )
            assert research.status_code == 201, research.text
            assert research.json()["source_content"]["answer"] == f.task.answer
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
            import asyncio
            import json
            from uuid import uuid4

            from bioagent.workbench.models import TurnModelSnapshot
            from bioagent.workbench.turns import PreparedChat, TurnService

            async def stream(messages):
                raise AssertionError("Selected bundles cannot invoke tools or ordinary chat")
                yield ""

            class Model:
                async def ainvoke(self, messages):
                    evidence = json.loads(messages[-1].content)["evidence"]
                    assert [e["chunk_id"] for e in evidence] == [str(f.cited_chunk_id)]
                    return SimpleNamespace(
                        content=json.dumps(
                            {
                                "answer": "selected discussion",
                                "citations": [str(f.cited_chunk_id)],
                            }
                        )
                    )

            fixed = TurnModelSnapshot.model_validate(f.task.snapshot.model_dump())
            service = TurnService(
                f.wb,
                lambda *_: PreparedChat(fixed, stream, answer_model=Model()),
                services=PlanningServices(knowledge=f.service.bridge),
            )
            original_turns = deps.turn_service
            deps.turn_service = service
            f.wb.update_turn(f.turn.id, "RUNNING")
            f.wb.complete_output(f.turn.id)
            client.portal.call(service.start)
            try:
                submitted = client.post(
                    selection_route + "/turns",
                    json={
                        "client_request_id": str(uuid4()),
                        "text": "Discuss selected evidence",
                        "profile_id": str(uuid4()),
                    },
                )
                assert submitted.status_code == 202, submitted.text
                new_turn = submitted.json()
                assert new_turn["frozen_evidence_bundle_ids"] == [bundle["id"]]

                async def finished():
                    for _ in range(200):
                        turn = f.wb.get_turn(new_turn["id"])
                        if turn.status in {"COMPLETED", "FAILED"}:
                            return turn
                        await asyncio.sleep(0.02)
                    raise AssertionError("turn did not finish")

                final = client.portal.call(finished)
                assert final.status == "COMPLETED" and final.run_id is None
                assert (
                    client.get(selection_route + f"/turns/{final.id}/knowledge").json()["answer"]
                    == "selected discussion"
                )
                assert all(
                    not m["content"]
                    for m in client.get(selection_route + "/messages").json()["items"]
                    if m["role"] == "assistant"
                )
            finally:
                client.portal.call(service.close)
                deps.turn_service = original_turns
            f.rebuild_source()
            revoked = client.get(selection_route + f"/turns/{final.id}/knowledge").json()
            assert revoked["answer"] is None and revoked["error_code"] == "EVIDENCE_STALE"
            assert client.get(route + "/" + bundle["id"]).status_code == 409
            visible = next(
                n for n in client.get(note_route).json()["items"] if n["body"] == "check"
            )
            assert visible["body"] == "check" and visible["source_status"] == "stale"
            assert visible["source_content"] is None
            assert all(n["source_content"] is None for n in client.get(note_route).json()["items"])
            client.cookies.clear()
            assert client.get(route + "/" + bundle["id"]).status_code == 409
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
