"""The default API entry and persisted version remain stable across rollback."""

import json
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.harness.contracts import AssistantStep
from bioagent.workbench.models import TurnModelSnapshot, TurnStatus


def test_default_api_and_rollback_keep_each_turn_version(tmp_path, record_property):
    requests = []
    snapshot = TurnModelSnapshot(
        provider="openai_compatible",
        model="fixture",
        base_url="https://fixture.invalid/v1",
        revision=1,
        structured_method="function_calling",
        thinking="disabled",
    )

    def respond(request):
        requests.append(json.loads(request.content))
        chunk = dict(
            id="fixture",
            model="fixture",
            choices=[
                dict(index=0, delta=dict(role="assistant", content="hello"), finish_reason="stop")
            ],
        )
        return httpx.Response(
            200,
            text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
            headers={"content-type": "text/event-stream"},
        )

    def app(flag=None):
        options = {} if flag is None else {"harness_v2": flag}
        settings = Settings(
            _env_file=None,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            checkpoint_db=tmp_path / "cp.sqlite",
            workbench_db=tmp_path / "w.sqlite",
            **options,
        )
        model = ChatOpenAI(
            model="fixture",
            api_key="fixture-value",
            max_retries=0,
            base_url=snapshot.base_url,
            http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(respond)),
        )
        return create_app(
            settings,
            {
                "graph": object(),
                "planner": object(),
                "executor": object(),
                "model_adapter": SimpleNamespace(prepare=lambda *args: (model, snapshot)),
                "readiness": lambda: True,
            },
        )

    def open_api(application):
        return TestClient(application, base_url="http://127.0.0.1:8000")

    def bootstrap(api, application):
        boot = api.get("/api/v1/workbench/bootstrap").json()
        api.headers["X-CSRF-Token"] = boot["csrf_token"]
        application.state.dependencies.research.refresh_capabilities = lambda: None
        application.state.dependencies.research.capabilities = lambda: {}
        return boot

    def finish(api, identity):
        for _ in range(500):
            turn = api.get(f"/api/v1/workbench/turns/{identity}").json()
            if turn["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.01)
        assert turn["status"] == "COMPLETED", turn
        return turn

    current = app()
    with open_api(current) as api:
        assert bootstrap(api, current)["harness_v2_enabled"] is True
        project = api.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = api.post(
            "/api/v1/workbench/conversations", json={"title": "c", "project_id": project["id"]}
        ).json()["id"]
        profile = api.post(
            "/api/v1/model-profiles",
            json={
                "label": "fixture",
                "provider": snapshot.provider,
                "model": snapshot.model,
                "base_url": snapshot.base_url,
                "thinking": "disabled",
            },
        ).json()["id"]
        url = f"/api/v1/workbench/conversations/{chat}/turns"
        # Legacy in-flight continuation stays legacy when the new-turn flag changes.
        store = current.state.dependencies.workbench
        store.harness_v2 = False
        old = store.begin_turn(UUID(chat), uuid4(), "hello", snapshot, profile_id=UUID(profile))
        store.update_turn(old.id, TurnStatus.RUNNING)
        store.require_input(old.id, "continue?")
        old = store.get_turn(old.id)
        store.harness_v2 = True
        response = api.post(
            f"/api/v1/workbench/turns/{old.id}/responses",
            json={
                "request_id": str(old.pending_input.request_id),
                "revision": old.pending_input.revision,
                "action": "clarify",
                "value": "continue",
            },
        )
        assert response.status_code == 202, response.text
        assert finish(api, old.id)["harness_version"] == "legacy"
        assert len(requests) == 1
        legacy_repairs = store._db.execute(
            "SELECT count(*) FROM harness_attempts WHERE turn_id=? AND purpose='repair'",
            (str(old.id),),
        ).fetchone()[0]
        assert legacy_repairs == 0
        record_property("case_id", "legacy_baseline")
        record_property("model_requests", len(requests))
        record_property("repair_requests", legacy_repairs)
        record_property("frozen_version", store.get_turn(old.id).harness_version)
        created = api.post(
            url, json={"text": "hello", "client_request_id": str(uuid4()), "profile_id": profile}
        )
        assert created.status_code == 202, created.text
        new = finish(api, created.json()["id"])
        assert new["harness_version"] == "v2"
        assert (
            store._db.execute(
                "SELECT count(*) FROM harness_reviews WHERE turn_id=? AND published=1", (new["id"],)
            ).fetchone()[0]
            == 1
        )
        saved = store.begin_turn(UUID(chat), uuid4(), "hello", snapshot, profile_id=UUID(profile))
        store.update_turn(saved.id, TurnStatus.RUNNING)
        step = store.harness.reserve_request(saved.id, {})
        store.harness.settle_step(step, AssistantStep(step_id=step, content="saved answer"))
    count = len(requests)
    rollback = app(False)
    with open_api(rollback) as api:
        assert bootstrap(api, rollback)["harness_v2_enabled"] is False
        store = rollback.state.dependencies.workbench
        interrupted = store.get_turn(saved.id)
        response = api.post(
            f"/api/v1/workbench/turns/{saved.id}/resume",
            json={
                "expected_revision": interrupted.recovery_revision,
                "client_request_id": str(uuid4()),
            },
        )
        assert response.status_code == 202, response.text
        assert finish(api, saved.id)["harness_version"] == "v2"
        assert len(requests) == count
        messages = api.get(f"/api/v1/workbench/conversations/{chat}/messages").json()["items"]
        assert (
            len([m for m in messages if m["turn_id"] == str(saved.id) and m["role"] == "assistant"])
            == 1
        )
        assert (
            store._db.execute(
                "SELECT count(*) FROM harness_reviews WHERE turn_id=? AND published=1",
                (str(saved.id),),
            ).fetchone()[0]
            == 1
        )
        response = api.post(
            url, json={"text": "hello", "client_request_id": str(uuid4()), "profile_id": profile}
        )
        assert response.status_code == 202, response.text
        assert finish(api, response.json()["id"])["harness_version"] == "legacy"
        assert store.get_turn(new["id"]).harness_version == "v2"
        assert len(requests) == count + 1
