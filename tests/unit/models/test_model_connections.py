import json
import sqlite3
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest
from pydantic import SecretStr

from bioagent.config import Settings
from bioagent.models.adapters import ModelAdapter
from bioagent.models.profiles import ModelProfile
from bioagent.models.store import ModelProfileStore
from bioagent.workbench.store import WorkbenchStore


class MemorySecrets:
    def __init__(self):
        self.values = {}
        self.reads = 0

    def set(self, ref, value):
        self.values[ref] = value

    def get(self, ref):
        self.reads += 1
        return self.values.get(ref)

    def delete(self, ref):
        self.values.pop(ref, None)


def config():
    return Settings(_env_file=None, deepseek_api_key=None)


def test_old_profiles_migrate_without_reading_keys_or_merging_accounts(tmp_path):
    path = tmp_path / "wb.sqlite"
    with WorkbenchStore(path):
        pass
    old = [
        ModelProfile(
            id=uuid4(),
            label=f"old-{i}",
            provider="openai_compatible",
            model=f"model-{i}",
            base_url="https://fixture.invalid/v1",
            revision=7,
            structured_method="function_calling",
            thinking="default",
            credential_ref=f"keyring:old-{i}",
        )
        for i in range(2)
    ]
    with sqlite3.connect(path) as db:
        db.executescript(
            "CREATE TABLE model_schema_version(version INTEGER NOT NULL);"
            "INSERT INTO model_schema_version VALUES(1);"
            "CREATE TABLE model_profiles(id TEXT PRIMARY KEY,record TEXT NOT NULL,"
            "deleted INTEGER NOT NULL DEFAULT 0);"
        )
        for profile in old:
            record = profile.model_dump(mode="json")
            record.pop("connection_id", None)
            record.pop("catalog_metadata", None)
            db.execute(
                "INSERT INTO model_profiles(id,record) VALUES(?,?)",
                (str(profile.id), json.dumps(record)),
            )
    secrets = MemorySecrets()
    with ModelProfileStore(path, config(), secrets) as store:
        migrated = [store.get(p.id) for p in old]
        assert store._db.execute("SELECT version FROM model_schema_version").fetchall() == [(2,)]
        assert secrets.reads == 0
        assert all(
            p.id == q.id and p.revision == q.revision for p, q in zip(migrated, old, strict=True)
        )
        identities = [p.connection_id for p in migrated]
        assert len(set(identities)) == 2
        assert [store.connections.get(i).credential_ref for i in identities] == [
            "keyring:old-0",
            "keyring:old-1",
        ]
    with ModelProfileStore(path, config(), secrets) as store:
        assert [store.get(p.id).connection_id for p in old] == identities


def test_one_connection_multiple_models_share_rotation_and_independent_deletion(tmp_path):
    secrets = MemorySecrets()
    with ModelProfileStore(tmp_path / "wb.sqlite", config(), secrets) as store:
        connection = store.connections.create(
            label="gateway", provider="openai_compatible", base_url="https://fixture.invalid/v1"
        )
        connection = store.connections.set_credential(
            connection.id, SecretStr("synthetic-first"), expected_revision=1
        )
        first = store.add_model(connection.id, "model-a", expected_revision=connection.revision)
        second = store.add_model(connection.id, "model-b", expected_revision=connection.revision)
        long_model = "vendor/" + ("x" * 100)
        long_profile = store.add_model(
            connection.id, long_model, expected_revision=connection.revision
        )
        assert long_profile.model == long_model and len(long_profile.label) <= 80
        store.delete(long_profile.id, expected_revision=1)
        assert (
            store.add_model(connection.id, "model-a", expected_revision=connection.revision).id
            == first.id
        )
        assert store.request_config(first.id)[1].get_secret_value() == "synthetic-first"
        assert store.request_config(second.id)[1].get_secret_value() == "synthetic-first"
        store.set_credential(first.id, SecretStr("synthetic-rotated"))
        assert store.request_config(second.id)[1].get_secret_value() == "synthetic-rotated"
        assert len(secrets.values) == 1
        store.delete(first.id, expected_revision=first.revision)
        assert store.request_config(second.id)[1].get_secret_value() == "synthetic-rotated"
        connection = store.connections.get(connection.id)
        with pytest.raises(ValueError, match="CONNECTION_IN_USE"):
            store.connections.delete(connection.id, expected_revision=connection.revision)
        store.delete(second.id, expected_revision=second.revision)
        store.connections.delete(connection.id, expected_revision=connection.revision)
        assert secrets.values == {}
    assert b"synthetic-first" not in (tmp_path / "wb.sqlite").read_bytes()
    assert b"synthetic-rotated" not in (tmp_path / "wb.sqlite").read_bytes()


def test_connection_route_update_invalidates_models_but_not_historical_snapshots(tmp_path):
    with ModelProfileStore(tmp_path / "wb.sqlite", config(), MemorySecrets()) as store:
        connection = store.connections.create(
            label="local", provider="ollama", base_url="http://localhost:11434"
        )
        profile = store.add_model(connection.id, "a", expected_revision=1)
        frozen = profile.snapshot()
        store.connections.update(
            connection.id, expected_revision=1, base_url="http://localhost:11435"
        )
        updated = store.get(profile.id)
        assert updated.revision == 2 and updated.base_url.endswith("11435")
        assert frozen.base_url.endswith("11434") and frozen.revision == 1
        with pytest.raises(ValueError, match="MODEL_CONNECTION_CHANGED"):
            store.request_config(profile.id, frozen)
        with pytest.raises(ValueError, match="CONNECTION_REVISION_CONFLICT"):
            store.connections.update(connection.id, expected_revision=1, label="stale")


@pytest.mark.parametrize("provider", ["deepseek", "ollama"])
def test_environment_entries_stay_removed_without_changing_saved_models_or_history(
    tmp_path, provider
):
    path = tmp_path / "wb.sqlite"
    settings = config()
    settings.deepseek_api_key = SecretStr("synthetic-environment")
    secrets = MemorySecrets()
    old = ModelProfile(
        id=uuid5(NAMESPACE_URL, f"bioagent:environment:{provider}"),
        label=f"Environment / {provider}",
        provider=provider,
        model=getattr(settings, f"{provider}_model"),
        base_url=getattr(settings, f"{provider}_base_url"),
        connection_id=uuid5(NAMESPACE_URL, f"bioagent:environment-connection:{provider}"),
        revision=1,
        structured_method="function_calling",
        thinking="default",
        read_only=True,
    )
    with WorkbenchStore(path) as wb:
        chat = wb.create_conversation(wb.create_project("p").id, "old chat")
        turn = wb.begin_turn(chat.id, uuid4(), "hello", old.snapshot())
    with ModelProfileStore(path, settings, secrets) as store:
        connection = store.connections.create(
            label="deepseek", provider="deepseek", base_url="https://api.deepseek.com"
        )
        connection = store.connections.set_credential(
            connection.id, SecretStr("synthetic-managed"), expected_revision=1
        )
        models = [
            store.add_model(connection.id, model, expected_revision=connection.revision)
            for model in ("model-a", "model-b", "model-c")
        ]
    for _ in range(2):
        with ModelProfileStore(path, settings, secrets) as store:
            assert store.connections.list() == [connection]
            assert {p.id for p in store.list().items} == {p.id for p in models}
            for action in (lambda: store.get(old.id), lambda: store.request_config(old.id)):
                with pytest.raises(ValueError, match="MODEL_NOT_CONFIGURED"):
                    action()
            with pytest.raises(ValueError, match="CONNECTION_NOT_FOUND"):
                store.add_model(old.connection_id, "hidden", expected_revision=1)
            for model in models:
                assert store.get(model.id) == model
                assert store.request_config(model.id)[1].get_secret_value() == "synthetic-managed"
        with WorkbenchStore(path) as wb:
            assert wb.get_turn(turn.id).model_snapshot == old.snapshot()
    assert len(secrets.values) == 1


def test_failed_migration_rolls_back_schema_and_profile_records(tmp_path):
    path = tmp_path / "wb.sqlite"
    with WorkbenchStore(path):
        pass
    identity = str(uuid4())
    raw = json.dumps(
        {
            "id": identity,
            "label": "",
            "model": "a",
            "provider": "ollama",
            "base_url": "http://localhost:11434",
            "revision": 1,
            "created_at": "2026-11-17T00:00:00Z",
            "updated_at": "2026-11-17T00:00:00Z",
        }
    )
    with sqlite3.connect(path) as db:
        db.executescript(
            "CREATE TABLE model_schema_version(version INTEGER NOT NULL);"
            "INSERT INTO model_schema_version VALUES(1);"
            "CREATE TABLE model_profiles(id TEXT PRIMARY KEY,record TEXT NOT NULL,"
            "deleted INTEGER NOT NULL DEFAULT 0);"
        )
        db.execute("INSERT INTO model_profiles(id,record) VALUES(?,?)", (identity, raw))
    with pytest.raises(ValueError):
        ModelProfileStore(path, config(), MemorySecrets())
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT version FROM model_schema_version").fetchall() == [(1,)]
        assert db.execute("SELECT record FROM model_profiles").fetchone()[0] == raw
        assert (
            db.execute("SELECT name FROM sqlite_master WHERE name='model_connections'").fetchone()
            is None
        )


def test_adapter_selects_distinct_models_and_refuses_old_route_before_key_access(
    tmp_path, monkeypatch
):
    from unittest.mock import Mock

    secrets = MemorySecrets()
    captured = []

    def construct(**kwargs):
        captured.append(kwargs)
        return Mock()

    monkeypatch.setattr("bioagent.models.adapters.ChatOpenAI", construct)
    with ModelProfileStore(tmp_path / "wb.sqlite", config(), secrets) as store:
        connection = store.connections.create(
            label="shared", provider="openai_compatible", base_url="https://old.invalid/v1"
        )
        connection = store.connections.set_credential(
            connection.id, SecretStr("synthetic-shared"), expected_revision=1
        )
        a = store.add_model(connection.id, "a", expected_revision=connection.revision)
        b = store.add_model(connection.id, "b", expected_revision=connection.revision)
        adapter = ModelAdapter(store)
        adapter.prepare(a.id)
        adapter.prepare(b.id)
        assert [item["model"] for item in captured] == ["a", "b"]
        assert all(item["api_key"].get_secret_value() == "synthetic-shared" for item in captured)
        frozen = a.snapshot()
        store.connections.update(
            connection.id, expected_revision=connection.revision, base_url="https://new.invalid/v1"
        )
        reads = secrets.reads
        with pytest.raises(ValueError, match="MODEL_CONNECTION_CHANGED"):
            adapter.prepare(a.id, frozen)
        assert secrets.reads == reads and len(captured) == 2


@pytest.mark.parametrize("operation", ["model", "catalog"])
def test_endpoint_and_credential_resolution_blocks_concurrent_database_edit(tmp_path, operation):
    import asyncio

    import httpx

    from bioagent.models.discovery import refresh_catalog

    path = tmp_path / "wb.sqlite"
    attempts = []

    class CheckedSecrets(MemorySecrets):
        def get(self, ref):
            try:
                with sqlite3.connect(path, timeout=0) as other:
                    other.execute("UPDATE model_connections SET record=record")
                attempts.append("changed")
            except sqlite3.OperationalError:
                attempts.append("blocked")
            return super().get(ref)

    with ModelProfileStore(path, config(), CheckedSecrets()) as store:
        connection = store.connections.create(
            label="shared", provider="openai_compatible", base_url="https://fixture.invalid/v1"
        )
        connection = store.connections.set_credential(
            connection.id, SecretStr("synthetic"), expected_revision=1
        )
        profile = store.add_model(connection.id, "a", expected_revision=connection.revision)
        if operation == "model":
            store.request_config(profile.id)
        else:
            asyncio.run(
                refresh_catalog(
                    store,
                    connection.id,
                    connection.revision,
                    transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"data": []})),
                )
            )
        assert attempts == ["blocked"]
