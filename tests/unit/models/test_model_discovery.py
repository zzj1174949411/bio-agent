import asyncio
import json

import httpx
import pytest
from pydantic import SecretStr

from bioagent.config import Settings
from bioagent.models.store import ModelProfileStore


class MemorySecrets:
    def __init__(self):
        self.values = {}
        self.reads = 0

    def get(self, ref):
        self.reads += 1
        return self.values.get(ref)

    def set(self, ref, value):
        self.values[ref] = value

    def delete(self, ref):
        self.values.pop(ref, None)


def config():
    return Settings(_env_file=None, deepseek_api_key=None)


@pytest.mark.parametrize(
    "provider,url,path,body,ids",
    [
        (
            "auto",
            "https://api.deepseek.com",
            "/models",
            {"data": [{"id": "flash", "name": "Flash", "context_window": 128000}]},
            ["flash"],
        ),
        (
            "auto",
            "https://gateway.invalid/v1",
            "/v1/models",
            {"data": [{"id": "a"}, {"id": "b"}, {"id": "a"}]},
            ["a", "b"],
        ),
        (
            "auto",
            "http://localhost:11434",
            "/api/tags",
            {"models": [{"name": "qwen:8b", "details": {"parameter_size": "8B"}}]},
            ["qwen:8b"],
        ),
    ],
)
def test_catalog_uses_shared_key_and_metadata_only(tmp_path, provider, url, path, body, ids):
    from bioagent.models.discovery import refresh_catalog

    async def exercise():
        requests = []

        def respond(request):
            requests.append(request)
            assert request.method == "GET" and request.url.path == path
            return httpx.Response(200, json=body)

        secrets = MemorySecrets()
        with ModelProfileStore(tmp_path / "wb.sqlite", config(), secrets) as store:
            connection = store.connections.create(label="fixture", provider=provider, base_url=url)
            if connection.provider != "ollama":
                connection = store.connections.set_credential(
                    connection.id, SecretStr("synthetic-list-key"), expected_revision=1
                )
            record = await refresh_catalog(
                store, connection.id, connection.revision, transport=httpx.MockTransport(respond)
            )
            assert [item["id"] for item in record["items"]] == ids
            assert record["items"][0]["tools_supported"] is None
            assert len(requests) == 1 and "synthetic-list-key" not in json.dumps(record)
            if connection.provider != "ollama":
                assert requests[0].headers["authorization"] == "Bearer synthetic-list-key"
            assert store.connections.catalog(connection.id) == record
            profile = store.add_model(connection.id, ids[0], expected_revision=connection.revision)
            assert profile.catalog_metadata["id"] == ids[0]
            assert secrets.reads <= 1

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "status,body,code",
    [
        (401, {"error": "private-server-body"}, "MODEL_AUTH_FAILED"),
        (404, {}, "MODEL_CATALOG_UNSUPPORTED"),
        (302, {}, "MODEL_CATALOG_REDIRECT"),
        (200, {"data": [{"id": ""}]}, "MODEL_CATALOG_INVALID"),
        (200, {"data": [{"id": str(i)} for i in range(1001)]}, "MODEL_CATALOG_TOO_LARGE"),
    ],
)
def test_failures_do_not_replace_cached_or_enabled_models(tmp_path, status, body, code):
    from bioagent.models.discovery import refresh_catalog

    async def exercise():
        with ModelProfileStore(tmp_path / "wb.sqlite", config(), MemorySecrets()) as store:
            connection = store.connections.create(
                label="local", provider="ollama", base_url="http://localhost:11434"
            )
            existing = store.add_model(connection.id, "existing", expected_revision=1)
            cached = {"items": [{"id": "existing"}], "observed_at": "fixture"}
            store.connections.save_catalog(connection.id, 1, cached)

            def respond(_):
                if status == 200 and "data" in body:
                    return httpx.Response(
                        200, json={"models": [{"name": m["id"]} for m in body["data"]]}
                    )
                return httpx.Response(
                    status, json=body, headers={"location": "https://other.invalid"}
                )

            with pytest.raises(ValueError, match=code):
                await refresh_catalog(
                    store, connection.id, 1, transport=httpx.MockTransport(respond)
                )
            assert store.connections.catalog(connection.id) == cached
            assert store.get(existing.id).model == "existing"

    asyncio.run(exercise())


def test_catalog_rejects_oversized_and_late_response(tmp_path):
    from bioagent.models.discovery import refresh_catalog

    async def exercise():
        with ModelProfileStore(tmp_path / "wb.sqlite", config(), MemorySecrets()) as store:
            connection = store.connections.create(
                label="local", provider="ollama", base_url="http://localhost:11434"
            )

            def oversized(_):
                return httpx.Response(200, content=b" " * 1048577)

            with pytest.raises(ValueError, match="MODEL_CATALOG_TOO_LARGE"):
                await refresh_catalog(
                    store, connection.id, 1, transport=httpx.MockTransport(oversized)
                )

            def late(_):
                store.connections.update(connection.id, expected_revision=1, label="edited")
                return httpx.Response(200, json={"models": [{"name": "late"}]})

            with pytest.raises(ValueError, match="CONNECTION_REVISION_CONFLICT"):
                await refresh_catalog(store, connection.id, 1, transport=httpx.MockTransport(late))
            assert store.connections.catalog(connection.id) is None

    asyncio.run(exercise())
