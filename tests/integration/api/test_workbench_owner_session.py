from http.cookies import SimpleCookie
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.models import TurnModelSnapshot
from bioagent.workbench.turns import PreparedChat


@pytest.fixture
def client(tmp_path):
    calls = []

    def prepare(profile_id, fixed=None):
        async def answer(messages):
            calls.append(messages[-1].content)
            yield "hello\n\nid: 99"

        return PreparedChat(
            fixed
            or TurnModelSnapshot(
                provider="ollama",
                model="mock",
                base_url="http://localhost:11434",
                revision=1,
                structured_method="function_calling",
                thinking="default",
            ),
            answer,
        )

    app = create_app(
        Settings(
            _env_file=None,
            deepseek_api_key=None,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            workbench_db=tmp_path / "wb.sqlite",
            local_allowed_hosts=("127.0.0.1", "localhost"),
        ),
        {
            "graph": object(),
            "planner": object(),
            "executor": object(),
            "secret_store": Mock(),
            "chat_model_factory": prepare,
        },
    )
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        token = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        api.headers["X-CSRF-Token"] = token
        api.calls = calls
        yield api


def conversation(client):
    p = client.post("/api/v1/workbench/projects", json={"title": "RNA"})
    assert p.status_code == 201
    c = client.post(
        "/api/v1/workbench/conversations", json={"project_id": p.json()["id"], "title": "chat"}
    )
    assert c.status_code == 201
    cookie = SimpleCookie(c.headers["set-cookie"])[COOKIE]
    assert cookie["max-age"] == "31536000"
    return c.json()


COOKIE = "bioagent_workbench_owner"


def test_owner_initialization_persists_and_renews_existing_cookie(client):
    first = client.get("/api/v1/workbench/owner-session")
    assert first.status_code == 204
    token = client.cookies.get(COOKIE)
    for response in (first, client.get("/api/v1/workbench/owner-session")):
        cookie = SimpleCookie(response.headers["set-cookie"])[COOKIE]
        assert cookie["max-age"] == "31536000"
        assert cookie["httponly"]
        assert cookie["samesite"] == "strict"
        assert cookie.value == token
        assert response.headers["cache-control"] == "no-store"
    # Explicit pre-existing session cookie is upgraded, never rotated.
    response = client.get(
        "/api/v1/workbench/owner-session", headers={"Cookie": f"{COOKIE}={token}"}
    )
    assert SimpleCookie(response.headers["set-cookie"])[COOKIE].value == token


def test_foreign_owner_submit_conflict_keeps_original_access(client):
    chat = conversation(client)
    path = f"/api/v1/workbench/conversations/{chat['id']}"
    token = client.cookies.get(COOKIE)
    client.cookies.clear()
    client.get("/api/v1/workbench/owner-session")
    result = client.post(
        path + "/turns",
        json={"client_request_id": str(uuid4()), "text": "hello", "profile_id": str(uuid4())},
    )
    assert result.status_code == 409
    assert result.json()["detail"]["code"] == "CONVERSATION_OWNER_CONFLICT"
    assert client.get(path + "/evidence-selection").status_code == 403
    client.cookies.clear()
    client.cookies.set(COOKIE, token)
    assert client.get(path + "/evidence-selection").status_code == 200
    assert client.get(path + "/messages").json()["items"] == []
    result = client.post(
        path + "/turns",
        json={"client_request_id": str(uuid4()), "text": "hello", "profile_id": str(uuid4())},
    )
    assert result.status_code == 202


def test_owner_initialization_rejects_cross_site(client):
    response = client.get(
        "/api/v1/workbench/owner-session", headers={"Origin": "https://foreign.invalid"}
    )
    assert response.status_code == 403
    assert "set-cookie" not in response.headers


def test_owner_conflict_on_knowledge_selection_and_local_help(client):
    chat = conversation(client)
    path = f"/api/v1/workbench/conversations/{chat['id']}"
    client.cookies.clear()
    client.get("/api/v1/workbench/owner-session")
    result = client.patch(path, json={"selected_knowledge_base_ids": []})
    assert result.status_code == 409
    assert result.json()["detail"]["code"] == "CONVERSATION_OWNER_CONFLICT"
    help_page = client.get("/api/v1/workbench/owner-help")
    assert help_page.status_code == 200
    assert "聊天访问授权恢复" in help_page.text
    assert "owner_recovery" in help_page.text
    assert help_page.headers["cache-control"] == "no-store"
