import json
import time
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_context_preview_is_private_non_persistent_and_never_constructs_a_model(tmp_path):
    secrets, adapter = Mock(), Mock()
    app = create_app(
        Settings(
            _env_file=None,
            deepseek_api_key=None,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            workbench_db=tmp_path / "wb.sqlite",
            checkpoint_db=tmp_path / "checkpoint.sqlite",
        ),
        {
            "graph": object(),
            "planner": object(),
            "executor": object(),
            "secret_store": secrets,
            "model_adapter": adapter,
        },
    )
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        csrf = client.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        client.headers["X-CSRF-Token"] = csrf
        deps = app.state.dependencies
        profile = deps.model_profiles.create(
            label="mock",
            provider="deepseek",
            model="deepseek-flash",
            base_url="https://api.deepseek.com",
        )
        chat = deps.workbench.create_conversation(deps.workbench.create_project("RNA").id, "chat")
        deps.workbench.update_conversation(chat.id, selected_profile_id=profile.id)
        url = f"/api/v1/workbench/conversations/{chat.id}/context"
        body = {"text": "未发送草稿", "dataset_ids": [], "profile_id": str(profile.id)}
        secrets.reset_mock()
        result = client.post(url, json=body)
        assert result.status_code == 200, result.text
        meter = result.json()
        assert result.headers["cache-control"] == "no-store"
        assert meter["context_window"] == 1048576
        assert meter["message_count"] == 1
        assert meter["phase"] == "preview"
        assert "未发送草稿" not in result.text
        assert deps.workbench.list_messages(chat.id).items == ()
        assert deps.workbench.list_events(chat.id) == ()
        adapter.prepare.assert_not_called()
        secrets.get.assert_not_called()
        foreign = client.post(url, json=body, headers={"Origin": "https://foreign.example"})
        assert foreign.status_code == 403
        assert client.post(url, json={**body, "profile_id": str(uuid4())}).status_code == 404
        other = client.post(f"/api/v1/workbench/conversations/{uuid4()}/context", json=body)
        assert other.status_code == 404


def test_manual_compaction_is_durable_and_sent_projection_matches_preview(tmp_path):
    from bioagent.workbench.models import TurnStatus

    seen = []

    class Model:
        def bind_tools(self, tools):
            return self

        async def astream(self, prompt, **kwargs):
            if "Summarize historical chat" in str(prompt[0].content):
                history = json.loads(prompt[-1].content)
                payload = {
                    key: []
                    for key in (
                        "goals",
                        "constraints",
                        "decisions",
                        "references",
                        "todos",
                        "questions",
                    )
                }
                payload["goals"] = [
                    {
                        "text": "original research goal",
                        "message_ids": [history["messages"][0]["id"]],
                    }
                ]
                text = json.dumps(payload)
            else:
                seen.extend(prompt)
                text = "done"
            yield SimpleNamespace(content=text, response_metadata={"finish_reason": "stop"})

    adapter = Mock()
    app = create_app(
        Settings(
            _env_file=None,
            harness_v2=False,  # This fixture asserts the legacy compaction contract.
            deepseek_api_key=None,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            workbench_db=tmp_path / "wb.sqlite",
            checkpoint_db=tmp_path / "checkpoint.sqlite",
        ),
        {
            "graph": object(),
            "planner": object(),
            "executor": object(),
            "secret_store": Mock(),
            "model_adapter": adapter,
        },
    )
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        deps = app.state.dependencies
        profile = deps.model_profiles.create(
            label="mock",
            provider="deepseek",
            model="deepseek-flash",
            base_url="https://api.deepseek.com",
        )
        adapter.prepare.return_value = Model(), profile.snapshot()
        chat = deps.workbench.create_conversation(deps.workbench.create_project("RNA").id, "chat")
        deps.workbench.update_conversation(
            chat.id, selected_profile_id=profile.id, select_profile=True
        )
        for i in range(15):
            turn = deps.workbench.begin_turn(
                chat.id, uuid4(), str(i) + "x" * 8000, profile.snapshot()
            )
            deps.workbench.update_turn(turn.id, TurnStatus.RUNNING)
            deps.workbench.complete_output(turn.id)
        original = deps.workbench.context_messages(chat.id)
        url = f"/api/v1/workbench/conversations/{chat.id}"
        body = {"profile_id": str(profile.id)}
        assert (
            client.post(
                url + "/compact", json=body, headers={"Origin": "https://foreign.example"}
            ).status_code
            == 403
        )
        result = client.post(url + "/compact", json=body)
        assert result.status_code == 200, result.text
        assert result.headers["cache-control"] == "no-store"
        assert result.json()["after_tokens"] < result.json()["before_tokens"]
        assert "original research goal" not in result.text
        assert deps.workbench.context_messages(chat.id) == original
        assert result.json()["usage"]["summary_revision"] == 1
        preview = client.post(url + "/context", json={**body, "text": "follow up"}).json()
        cursor = deps.workbench.list_events(chat.id, limit=100)[-1].seq
        turn = client.post(
            url + "/turns", json={**body, "client_request_id": str(uuid4()), "text": "follow up"}
        )
        assert turn.status_code == 202, turn.text
        for _ in range(100):
            state = deps.workbench.get_turn(turn.json()["id"])
            if state.status in {TurnStatus.COMPLETED, TurnStatus.FAILED}:
                break
            time.sleep(0.02)
        assert state.status == TurnStatus.COMPLETED
        assert any("original research goal" in str(m.content) for m in seen)
        # Draft and persisted current-turn authority differ, but every retained chat byte matches.
        event = [e for e in deps.workbench.list_events(chat.id, after=cursor)
                 if e.kind == "context.updated" and e.turn_id == state.id
                 and e.payload.get("phase") == "prepared"][-1]
        assert event.payload["summary_revision"] == preview["summary_revision"]
        assert event.payload["breakdown"]["history"] == preview["breakdown"]["history"]
        assert event.payload["breakdown"]["summary"] == preview["breakdown"]["summary"]
