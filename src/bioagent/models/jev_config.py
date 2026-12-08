"""Revisioned TypeSafe settings and write-only OS keyring credentials."""

import sqlite3
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Literal, NamedTuple, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, SecretStr

from bioagent.models.jev import DEFAULT_JEV_MODEL, JevModel
from bioagent.models.store import ModelProfileStore

ConfigStatus = Literal["disabled", "missing_credential", "secret_store_unavailable", "configured"]


class JevConfigError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class JevSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider: Literal["typesafe"] = "typesafe"
    enabled: bool
    model: JevModel
    revision: int
    credential_configured: bool
    status: ConfigStatus
    credential_cleanup_pending: bool


@dataclass(frozen=True)
class FrozenJevSettings:
    model: JevModel
    revision: int
    status: ConfigStatus
    credential: SecretStr | None = field(default=None, repr=False)


class _SettingsRow(NamedTuple):
    enabled: bool
    model: JevModel
    revision: int
    credential_ref: str | None


class JevSettingsStore:
    def __init__(self, owner: ModelProfileStore) -> None:
        self._owner = owner
        self._secrets = owner._secrets
        with owner._transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS jev_settings (
                    id INTEGER PRIMARY KEY CHECK(id=1), enabled INTEGER NOT NULL,
                    model TEXT NOT NULL, revision INTEGER NOT NULL, credential_ref TEXT
                )
            """)
            db.execute(
                "INSERT OR IGNORE INTO jev_settings VALUES (1,0,?,1,NULL)", (DEFAULT_JEV_MODEL,)
            )
            db.execute("CREATE TABLE IF NOT EXISTS jev_key_cleanup (ref TEXT PRIMARY KEY)")
        self._cleanup()

    @staticmethod
    def _row(db: sqlite3.Connection) -> _SettingsRow:
        row = db.execute(
            "SELECT enabled,model,revision,credential_ref FROM jev_settings WHERE id=1"
        ).fetchone()
        return _SettingsRow(bool(row[0]), cast(JevModel, row[1]), row[2], row[3])

    def _credential(self, ref: str | None) -> tuple[SecretStr | None, bool]:
        if ref is None:
            return None, False
        try:
            return self._secrets.get(ref), False
        except Exception:
            return None, True

    @staticmethod
    def _status(enabled: bool, key: SecretStr | None, unavailable: bool) -> ConfigStatus:
        if not enabled:
            return "disabled"
        if unavailable:
            return "secret_store_unavailable"
        return "configured" if key is not None else "missing_credential"

    def freeze(self) -> FrozenJevSettings:
        """Capture model, revision and the referenced key together on the config owner."""
        with self._owner._transaction() as db:
            row = self._row(db)
            key, unavailable = (
                self._credential(row.credential_ref) if row.enabled else (None, False)
            )
            return FrozenJevSettings(
                row.model, row.revision, self._status(row.enabled, key, unavailable), key
            )

    def status(self) -> JevSettings:
        with self._owner._transaction() as db:
            row = self._row(db)
            key, unavailable = self._credential(row.credential_ref)
            pending = db.execute("SELECT 1 FROM jev_key_cleanup LIMIT 1").fetchone()
            return JevSettings(
                enabled=row.enabled, model=row.model, revision=row.revision,
                credential_configured=key is not None,
                status=self._status(row.enabled, key, unavailable),
                credential_cleanup_pending=pending is not None,
            )

    def _check(self, db: sqlite3.Connection, revision: int) -> _SettingsRow:
        row = self._row(db)
        if row.revision != revision:
            raise JevConfigError("JEV_REVISION_CONFLICT")
        return row

    def update(self, revision: int, *, enabled: bool, model: JevModel) -> JevSettings:
        with self._owner._transaction() as db:
            self._check(db, revision)
            db.execute(
                "UPDATE jev_settings SET enabled=?, model=?, revision=revision+1 WHERE id=1",
                (int(enabled), model),
            )
        return self.status()

    def _cleanup(self) -> None:
        with self._owner._transaction() as db:
            active = self._row(db).credential_ref
            retired = db.execute("SELECT ref FROM jev_key_cleanup").fetchall()
            for (ref,) in retired:
                if ref == active:
                    continue
                try:
                    self._secrets.delete(ref)
                except Exception:
                    continue
                db.execute("DELETE FROM jev_key_cleanup WHERE ref=?", (ref,))

    def _recover_candidate(self, candidate: str) -> None:
        with self._owner._transaction() as db:
            if self._row(db).credential_ref != candidate:
                db.execute("INSERT OR IGNORE INTO jev_key_cleanup VALUES (?)", (candidate,))
        self._cleanup()

    def set_credential(self, revision: int, key: SecretStr | None) -> JevSettings:
        candidate: str | None = None
        if key is not None:
            value = key.get_secret_value()
            if not value or len(value) > 8192 or any(not 32 < ord(char) < 127 for char in value):
                raise JevConfigError("JEV_CREDENTIAL_INVALID")
        try:
            with self._owner._transaction() as db:
                row = self._check(db, revision)
                if key is not None:
                    candidate = f"keyring:jev-routing:{uuid4()}"
                    try:
                        self._secrets.set(candidate, key)
                    except Exception:
                        raise JevConfigError("SECRET_STORE_UNAVAILABLE") from None
                old_ref = row.credential_ref
                if old_ref is not None:
                    db.execute("INSERT OR IGNORE INTO jev_key_cleanup VALUES (?)", (old_ref,))
                db.execute(
                    "UPDATE jev_settings SET credential_ref=?, revision=revision+1 WHERE id=1",
                    (candidate,),
                )
        except (JevConfigError, sqlite3.Error) as error:
            if candidate is not None:
                try:
                    self._recover_candidate(candidate)
                except sqlite3.Error:
                    raise JevConfigError("JEV_CREDENTIAL_UPDATE_UNKNOWN") from None
            if isinstance(error, JevConfigError):
                raise
            raise JevConfigError("JEV_CREDENTIAL_UPDATE_FAILED") from None
        # The pointer has committed. The durable queue remains available for recovery.
        with suppress(sqlite3.Error):
            self._cleanup()
        return self.status()
