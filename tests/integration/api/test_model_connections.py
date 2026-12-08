import json
from unittest.mock import Mock

import httpx
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


class Secrets:
    def __init__(self):
        self.values = {}

    def get(self, ref):
        return self.values.get(ref)

    def set(self, ref, value):
        self.values[ref] = value

    def delete(self, ref):
        self.values.pop(ref, None)


def test_connections_api_shared_models_csrf_and_sanitized_discovery(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        deepseek_api_key=None,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    )
    app = create_app(
        settings,
        {"planner": Mock(), "executor": Mock(), "graph": Mock(), "secret_store": Secrets()},
    )
    with TestClient(app, base_url="http://localhost") as api:
        root = "/api/v1/model-connections"
        assert api.get(root).status_code == 200
        payload = {"label": "gateway", "provider": "auto", "base_url": "https://fixture.invalid/v1"}
        assert api.post(root, json=payload).status_code == 403
        api.headers["X-CSRF-Token"] = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        assert (
            api.post(
                root, json={**payload, "base_url": "https://user:secret@fixture.invalid/v1"}
            ).status_code
            == 422
        )
        created = api.post(root, json=payload)
        assert created.status_code == 201, created.text
        connection = created.json()
        identity = connection["id"]
        assert connection["provider"] == "openai_compatible" and "credential_ref" not in connection
        response = api.put(
            root + "/" + identity + "/credential",
            json={"expected_revision": 1, "key": "synthetic-shared-key"},
        )
        assert response.status_code == 200 and response.json()["revision"] == 2
        assert "synthetic-shared-key" not in response.text
        assert (
            api.put(
                root + "/" + identity + "/credential", json={"expected_revision": 1, "key": "stale"}
            ).status_code
            == 409
        )
        from bioagent.models.discovery import refresh_catalog

        requests = []

        def respond(request):
            requests.append(request)
            return httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}]})

        async def refresh(store, identity, revision):
            return await refresh_catalog(
                store, identity, revision, transport=httpx.MockTransport(respond)
            )

        monkeypatch.setattr("bioagent.api.connection_routes.refresh_catalog", refresh)
        result = api.post(root + "/" + identity + "/discover", json={"expected_revision": 2})
        assert result.status_code == 200 and len(result.json()["items"]) == 2
        assert len(requests) == 1 and requests[0].method == "GET"
        a = api.post(
            root + "/" + identity + "/models", json={"expected_revision": 2, "model": "a"}
        ).json()
        b = api.post(
            root + "/" + identity + "/models", json={"expected_revision": 2, "model": "b"}
        ).json()
        assert a["id"] != b["id"] and a["connection_id"] == b["connection_id"] == identity
        assert a["credential_configured"] and b["credential_configured"]
        assert "synthetic-shared-key" not in json.dumps(api.get("/api/v1/model-profiles").json())
        assert api.delete(root + "/" + identity + "?expected_revision=2").status_code == 409
        assert api.get(root, headers={"origin": "https://attacker.invalid"}).status_code == 403
        assert (
            api.delete("/api/v1/model-profiles/" + a["id"] + "?expected_revision=1").status_code
            == 204
        )
        store = app.state.dependencies.model_profiles
        assert (
            store.request_config(__import__("uuid").UUID(b["id"]))[1].get_secret_value()
            == "synthetic-shared-key"
        )
        assert api.get(root + "/" + identity + "/catalog").json()["items"][0]["id"] == "a"
