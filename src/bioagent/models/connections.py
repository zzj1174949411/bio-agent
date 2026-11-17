"""Connection ownership and shared credentials, independent of model selections."""

from __future__ import annotations

import json
import sqlite3
from builtins import list as List
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from bioagent.models.profiles import ModelError, ModelProfile

if TYPE_CHECKING:
    from bioagent.models.store import ModelProfileStore

Provider = Literal["deepseek", "openai_compatible", "ollama"]


def environment_connection(provider: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"bioagent:environment-connection:{provider}")


def infer_provider(provider: str, base_url: str) -> str:
    try:
        ModelProfile.safe_url(base_url)
    except (ValueError, TypeError):
        raise ModelError("PROFILE_INVALID") from None
    if provider != "auto":
        return provider
    parsed = urlsplit(base_url)
    if parsed.hostname == "api.deepseek.com":
        return "deepseek"
    if parsed.port == 11434 or parsed.path.rstrip("/").endswith("/api"):
        return "ollama"
    return "openai_compatible"


class ModelConnection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: UUID
    label: str = Field(min_length=1, max_length=80)
    provider: Provider
    base_url: str = Field(min_length=1, max_length=2048)
    revision: int = Field(ge=1, strict=True)
    credential_ref: str | None = Field(default=None, repr=False)
    read_only: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("base_url")
    @classmethod
    def safe_url(cls, value: str) -> str:
        return ModelProfile.safe_url(value)

    @field_validator("label")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("PROFILE_INVALID")
        return value


class ConnectionStore:
    def __init__(self, owner: ModelProfileStore) -> None:
        self.owner = owner

    @staticmethod
    def install(db: sqlite3.Connection) -> None:
        db.execute("CREATE TABLE IF NOT EXISTS model_connection_version(version INTEGER NOT NULL)")
        versions = db.execute("SELECT version FROM model_connection_version").fetchall()
        if not versions:
            db.execute("INSERT INTO model_connection_version VALUES(1)")
        elif versions != [(1,)]:
            raise ModelError("MODEL_SCHEMA_UNSUPPORTED")
        db.execute(
            "CREATE TABLE IF NOT EXISTS model_connections "
            "(id TEXT PRIMARY KEY,record TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS model_catalog "
            "(connection_id TEXT PRIMARY KEY,revision INTEGER NOT NULL,record TEXT NOT NULL)"
        )
        for identity, raw in db.execute(
            "SELECT id,record FROM model_profiles WHERE deleted=0"
        ).fetchall():
            record = json.loads(raw)
            if record.get("connection_id"):
                continue
            # Do not read Keyring or merge same-host accounts during migration.
            connection_id = uuid5(UUID(identity), "model-connection")
            connection = ModelConnection(
                id=connection_id,
                label=record["label"],
                provider=record["provider"],
                base_url=record["base_url"],
                revision=1,
                credential_ref=record.get("credential_ref"),
                created_at=record["created_at"],
                updated_at=record["updated_at"],
            )
            db.execute(
                "INSERT INTO model_connections(id,record) VALUES(?,?)",
                (str(connection_id), connection.model_dump_json()),
            )
            record["connection_id"] = str(connection_id)
            db.execute(
                "UPDATE model_profiles SET record=? WHERE id=?", (json.dumps(record), identity)
            )

    def get(self, identity: UUID) -> ModelConnection:
        for profile in self.owner._environment_profiles():
            if profile.connection_id == identity:
                return ModelConnection(
                    id=identity,
                    label=profile.label,
                    provider=profile.provider,
                    base_url=profile.base_url,
                    credential_ref=profile.credential_ref,
                    revision=1,
                    read_only=True,
                    created_at=profile.created_at,
                    updated_at=profile.updated_at,
                )
        with self.owner._lock:
            row = self.owner._db.execute(
                "SELECT record FROM model_connections WHERE id=? AND deleted=0", (str(identity),)
            ).fetchone()
        if row is None:
            raise ModelError("CONNECTION_NOT_FOUND")
        return ModelConnection.model_validate_json(row[0])

    def list(self) -> list[ModelConnection]:
        with self.owner._lock:
            rows = self.owner._db.execute(
                "SELECT record FROM model_connections WHERE deleted=0"
            ).fetchall()
        result = [ModelConnection.model_validate_json(r[0]) for r in rows]
        result.extend(
            self.get(environment_connection(p.provider)) for p in self.owner._environment_profiles()
        )
        return sorted(result, key=lambda c: (c.updated_at, c.id), reverse=True)

    @staticmethod
    def check(connection: ModelConnection, revision: int, *, writable: bool = True) -> None:
        if writable and connection.read_only:
            raise ModelError("PROFILE_READ_ONLY")
        if type(revision) is not int or revision != connection.revision:
            raise ModelError("CONNECTION_REVISION_CONFLICT")

    def _insert(self, **values: Any) -> ModelConnection:
        values["provider"] = infer_provider(values.get("provider", "auto"), values["base_url"])
        connection = ModelConnection(id=uuid4(), revision=1, **values)
        self.owner._db.execute(
            "INSERT INTO model_connections(id,record) VALUES(?,?)",
            (str(connection.id), connection.model_dump_json()),
        )
        return connection

    def create(self, **values: Any) -> ModelConnection:
        with self.owner._transaction():
            return self._insert(**values)

    def _save(self, connection: ModelConnection) -> None:
        self.owner._db.execute(
            "UPDATE model_connections SET record=? WHERE id=?",
            (connection.model_dump_json(), str(connection.id)),
        )

    def update(self, identity: UUID, *, expected_revision: int, **changes: Any) -> ModelConnection:
        if set(changes) - {"label", "provider", "base_url"} or any(
            v is None for v in changes.values()
        ):
            raise ModelError("PROFILE_INVALID")
        with self.owner._transaction():
            original = self.get(identity)
            self.check(original, expected_revision)
            data = {
                **original.model_dump(),
                **changes,
                "revision": original.revision + 1,
                "updated_at": datetime.now(UTC),
            }
            data["provider"] = infer_provider(data["provider"], data["base_url"])
            updated = ModelConnection.model_validate(data)
            self._save(updated)
            self._sync_routes(original, updated)
            return updated

    def _sync_routes(self, original: ModelConnection, updated: ModelConnection) -> None:
        if (original.provider, original.base_url) == (updated.provider, updated.base_url):
            return
        for identity, raw in self.owner._db.execute(
            "SELECT id,record FROM model_profiles WHERE deleted=0"
        ).fetchall():
            record = json.loads(raw)
            if record.get("connection_id") == str(updated.id):
                record.update(
                    provider=updated.provider,
                    base_url=updated.base_url,
                    revision=record["revision"] + 1,
                    updated_at=updated.updated_at.isoformat(),
                )
                if updated.provider == "deepseek":
                    record.update(thinking="disabled", structured_method="function_calling")
                elif updated.provider == "ollama":
                    record["structured_method"] = "function_calling"
                self.owner._db.execute(
                    "UPDATE model_profiles SET record=? WHERE id=?", (json.dumps(record), identity)
                )

    def models(self, identity: UUID) -> List[ModelProfile]:
        self.get(identity)
        with self.owner._lock:
            rows = self.owner._db.execute(
                "SELECT record FROM model_profiles WHERE deleted=0"
            ).fetchall()
        models = [ModelProfile.model_validate_json(r[0]) for r in rows]
        models.extend(self.owner._environment_profiles())
        return [p for p in models if p.connection_id == identity]

    def credential(self, connection: ModelConnection) -> SecretStr | None:
        if connection.credential_ref == "env:deepseek":
            value = self.owner._settings.deepseek_api_key
        elif connection.credential_ref is None:
            value = None
        else:
            try:
                value = self.owner._secrets.get(connection.credential_ref)
            except Exception:
                raise ModelError("SECRET_STORE_UNAVAILABLE") from None
        return value if value is not None and value.get_secret_value().strip() else None

    def request_config(
        self, identity: UUID, revision: int
    ) -> tuple[ModelConnection, SecretStr | None]:
        with self.owner._transaction():
            connection = self.get(identity)
            self.check(connection, revision, writable=False)
            credential = None if connection.provider == "ollama" else self.credential(connection)
            if connection.provider != "ollama" and credential is None:
                raise ModelError("MODEL_NOT_CONFIGURED")
            return connection, credential

    def public(self, connection: ModelConnection) -> dict[str, Any]:
        result = connection.model_dump(mode="json", exclude={"credential_ref"})
        result["model_count"] = len(self.models(connection.id))
        try:
            result["credential_configured"] = self.credential(connection) is not None
        except ModelError:
            result.update(credential_configured=False, credential_error="SECRET_STORE_UNAVAILABLE")
        return result

    def _set_credential(
        self, connection: ModelConnection, value: SecretStr | None
    ) -> ModelConnection:
        if value is not None and (
            not value.get_secret_value().strip() or len(value.get_secret_value()) > 8192
        ):
            raise ModelError("CREDENTIAL_INVALID")
        ref = connection.credential_ref or f"keyring:connection:{connection.id}"
        try:
            if value is None:
                if connection.credential_ref:
                    self.owner._secrets.delete(ref)
            else:
                self.owner._secrets.set(ref, value)
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None
        updated = connection.model_copy(
            update={
                "credential_ref": ref if value is not None else None,
                "revision": connection.revision + 1,
                "updated_at": datetime.now(UTC),
            }
        )
        self._save(updated)
        return updated

    def set_credential(
        self, identity: UUID, value: SecretStr | None, *, expected_revision: int
    ) -> ModelConnection:
        with self.owner._transaction():
            connection = self.get(identity)
            self.check(connection, expected_revision)
            return self._set_credential(connection, value)

    def delete(self, identity: UUID, *, expected_revision: int) -> None:
        with self.owner._transaction():
            connection = self.get(identity)
            self.check(connection, expected_revision)
            if self.models(identity):
                raise ModelError("CONNECTION_IN_USE")
            self._set_credential(connection, None)
            self.owner._db.execute(
                "UPDATE model_connections SET deleted=1 WHERE id=?", (str(identity),)
            )
            self.owner._db.execute(
                "DELETE FROM model_catalog WHERE connection_id=?", (str(identity),)
            )

    def catalog(self, identity: UUID) -> dict[str, Any] | None:
        connection = self.get(identity)
        with self.owner._lock:
            row = self.owner._db.execute(
                "SELECT revision,record FROM model_catalog WHERE connection_id=?", (str(identity),)
            ).fetchone()
        return json.loads(row[1]) if row and row[0] == connection.revision else None

    def save_catalog(self, identity: UUID, revision: int, record: dict[str, Any]) -> None:
        with self.owner._transaction():
            self.check(self.get(identity), revision, writable=False)
            self.owner._db.execute(
                "INSERT INTO model_catalog VALUES(?,?,?) ON CONFLICT(connection_id) "
                "DO UPDATE SET revision=excluded.revision,record=excluded.record",
                (str(identity), revision, json.dumps(record)),
            )
