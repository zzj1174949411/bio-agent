from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_context_preview_is_private_non_persistent_and_never_constructs_a_model(tmp_path):
    secrets, adapter = Mock(), Mock()
    app = create_app(Settings(
        _env_file=None, deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", workbench_db=tmp_path / "wb.sqlite",
        checkpoint_db=tmp_path / "checkpoint.sqlite",
    ), {"graph": object(), "planner": object(), "executor": object(),
        "secret_store": secrets, "model_adapter": adapter})
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        csrf = client.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        client.headers["X-CSRF-Token"] = csrf
        deps = app.state.dependencies
        profile = deps.model_profiles.create(
            label="mock", provider="deepseek", model="deepseek-flash",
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
        other = client.post(
            f"/api/v1/workbench/conversations/{uuid4()}/context", json=body
        )
        assert other.status_code == 404
