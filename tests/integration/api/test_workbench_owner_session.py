from http.cookies import SimpleCookie
from pathlib import Path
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
            harness_v2=False,  # Legacy text/dict adapter fixture.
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


def test_workspace_access_survives_independent_browsers_and_clear(client):
    chat = conversation(client)
    path = f"/api/v1/workbench/conversations/{chat['id']}"
    # This is a distinct cookie jar, against the same running app (no second lifespan).
    other = TestClient(client.app, base_url="http://127.0.0.1:8000")
    other.portal = client.portal
    try:
        other.headers["X-CSRF-Token"] = other.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        for cookie in (None, "malformed", "b" * 43):
            other.cookies.clear()
            if cookie:
                other.cookies.set(COOKIE, cookie)
            assert other.get(path + "/evidence-selection").status_code == 200
            assert other.patch(path, json={"selected_knowledge_base_ids": []}).status_code == 200
        assert client.get(path + "/evidence-selection").status_code == 200
        result = other.post(
            path + "/turns",
            json={"client_request_id": str(uuid4()), "text": "hello", "profile_id": str(uuid4())},
        )
        assert result.status_code == 202, result.text
        assert client.get(path + "/messages").status_code == 200
    finally:
        other.close()


def test_owner_initialization_rejects_cross_site(client):
    response = client.get(
        "/api/v1/workbench/owner-session", headers={"Origin": "https://foreign.invalid"}
    )
    assert response.status_code == 403
    assert "set-cookie" not in response.headers


def test_cookie_change_allows_knowledge_selection_and_local_help(client):
    chat = conversation(client)
    path = f"/api/v1/workbench/conversations/{chat['id']}"
    client.cookies.clear()
    client.get("/api/v1/workbench/owner-session")
    result = client.patch(path, json={"selected_knowledge_base_ids": []})
    assert result.status_code == 200
    help_page = client.get("/api/v1/workbench/owner-help")
    assert help_page.status_code == 200
    assert "本机工作区" in help_page.text
    assert "owner_recovery" in help_page.text
    assert help_page.headers["cache-control"] == "no-store"


def test_legacy_and_unbound_chats_after_restart(client):
    from bioagent.workbench.store import WorkbenchStore

    db = client.app.state.dependencies.workbench
    project = db.create_project("legacy")
    chats = [db.create_conversation(project.id, title) for title in ("old", "unbound")]
    db.bind_conversation_owner(chats[0].id, "a" * 64)
    # A reopened SQLite connection models process restart without changing private data.
    reopened = WorkbenchStore(Path(db._db.execute("PRAGMA database_list").fetchone()[2]))
    client.app.state.dependencies.workbench = reopened
    try:
        client.cookies.clear()
        for chat in chats:
            path = f"/api/v1/workbench/conversations/{chat.id}"
            assert client.get(path + "/evidence-selection").status_code == 200
            assert client.patch(path, json={"selected_knowledge_base_ids": []}).status_code == 200
        assert (
            reopened._db.execute(
                "SELECT owner_token_sha256 FROM conversation_owners WHERE conversation_id=?",
                (str(chats[0].id),),
            ).fetchone()[0]
            == "a" * 64
        )
        assert (
            client.get(f"/api/v1/workbench/conversations/{uuid4()}/evidence-selection").status_code
            != 200
        )
    finally:
        client.app.state.dependencies.workbench = db
        reopened.close()


@pytest.mark.parametrize(
    "headers",
    [
        {"X-CSRF-Token": ""},
        {"Origin": "https://evil.invalid"},
        {"Host": "evil.invalid"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_workspace_mutations_keep_request_guards(client, headers):
    chat = conversation(client)
    response = client.patch(
        f"/api/v1/workbench/conversations/{chat['id']}",
        json={"selected_knowledge_base_ids": []},
        headers=headers,
    )
    assert response.status_code in (400, 403)


@pytest.mark.parametrize("standalone_owner", [False, True])
def test_chat_geo_access_ignores_unrelated_search_cookie_but_checks_lineage(
    client, standalone_owner
):
    from types import SimpleNamespace
    from uuid import UUID

    chat = conversation(client)
    other = conversation(client)
    deps = client.app.state.dependencies
    search = uuid4()
    deps.workbench.set_geo_search(chat["id"], search)
    previous = deps.geo_search_service
    deps.geo_search_service = SimpleNamespace(
        is_conversation_search=lambda identity, owner: (
            identity == search and str(owner) == chat["id"]
        ),
        owns=lambda *_: standalone_owner,
        get=lambda _: {"id": str(search)},
    )
    try:
        for cookie in (None, "broken", "a" * 43):
            client.cookies.clear()
            if cookie:
                client.cookies.set("bioagent_geo_search_owner", cookie)
            path = f"/api/v1/geo/searches/{search}"
            assert client.get(path, params={"conversation_id": chat["id"]}).status_code == 200
            assert client.get(path, params={"conversation_id": other["id"]}).status_code == 404
            assert client.get(path).status_code == (
                200 if standalone_owner and cookie == "a" * 43 else 404
            )
            assert (
                client.post(path + "/cancel", params={"conversation_id": other["id"]}).status_code
                == 404
            )
        deps.workbench.set_geo_search(UUID(other["id"]), search)
        # Matching chat pointer alone is insufficient: search record must agree.
        assert client.get(path, params={"conversation_id": other["id"]}).status_code == 404
    finally:
        deps.geo_search_service = previous
