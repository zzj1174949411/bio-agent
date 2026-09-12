"""Versioned persistence for enabled Skill records and their immutable snapshots."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Self
from uuid import UUID

from bioagent.extensions.models import McpServerConfig, SkillRecord, SkillSnapshot
from bioagent.extensions.skills import SkillValidationError, validate_turn_snapshots
from bioagent.workbench.store import WorkbenchStore


class SkillStore:
    """Persist Skill configuration without modifying workbench or checkpoint tables."""

    def __init__(self, path: Path) -> None:
        with WorkbenchStore(path):
            pass
        self._lock = RLock()
        self._db = sqlite3.connect(path, timeout=10, isolation_level=None, check_same_thread=False)
        try:
            with self._transaction() as db:
                exists = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='skill_schema_version'"
                ).fetchone()
                if exists is None:
                    db.execute("CREATE TABLE skill_schema_version (version INTEGER NOT NULL)")
                    db.execute("INSERT INTO skill_schema_version VALUES (1)")
                    db.execute("CREATE TABLE skills (id TEXT PRIMARY KEY, record TEXT NOT NULL)")
                    db.execute(
                        """CREATE TABLE skill_snapshots (
                            skill_id TEXT NOT NULL, sha256 TEXT NOT NULL, record TEXT NOT NULL,
                            PRIMARY KEY (skill_id, sha256))"""
                    )
                versions = db.execute("SELECT version FROM skill_schema_version").fetchall()
                if versions != [(1,)]:
                    raise SkillValidationError("SKILL_SCHEMA_UNSUPPORTED")
                mcp_exists = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='mcp_schema_version'"
                ).fetchone()
                if mcp_exists is None:
                    db.execute("CREATE TABLE mcp_schema_version (version INTEGER NOT NULL)")
                    db.execute("INSERT INTO mcp_schema_version VALUES (1)")
                    db.execute(
                        "CREATE TABLE mcp_servers (id TEXT PRIMARY KEY, record TEXT NOT NULL)"
                    )
                mcp_versions = db.execute("SELECT version FROM mcp_schema_version").fetchall()
                if mcp_versions != [(1,)]:
                    raise SkillValidationError("MCP_SCHEMA_UNSUPPORTED")
        except BaseException:
            self._db.close()
            raise

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
                self._db.commit()
            except BaseException:
                self._db.rollback()
                raise

    def sync(self, records: tuple[SkillRecord, ...]) -> tuple[SkillRecord, ...]:
        """Refresh scanned metadata; changed content always revokes current enablement."""
        synced: list[SkillRecord] = []
        with self._transaction() as db:
            for incoming in records:
                row = db.execute(
                    "SELECT record FROM skills WHERE id=?", (str(incoming.id),)
                ).fetchone()
                previous = SkillRecord.model_validate_json(row[0]) if row is not None else None
                enabled = bool(previous and previous.enabled and previous.sha256 == incoming.sha256)
                record = SkillRecord.model_validate({**incoming.model_dump(), "enabled": enabled})
                db.execute(
                    """INSERT INTO skills (id, record) VALUES (?, ?)
                       ON CONFLICT(id) DO UPDATE SET record=excluded.record""",
                    (str(record.id), record.model_dump_json()),
                )
                synced.append(record)
        return tuple(synced)

    def enable(self, identity: UUID, *, expected_hash: str, snapshot: SkillSnapshot) -> SkillRecord:
        with self._transaction() as db:
            record = self._get(db, identity)
            if (
                expected_hash != record.sha256
                or snapshot.skill_id != record.id
                or snapshot.sha256 != record.sha256
            ):
                raise SkillValidationError("SKILL_HASH_CONFLICT")
            enabled = SkillRecord.model_validate({**record.model_dump(), "enabled": True})
            db.execute(
                "UPDATE skills SET record=? WHERE id=?", (enabled.model_dump_json(), str(record.id))
            )
            db.execute(
                """INSERT OR IGNORE INTO skill_snapshots (skill_id, sha256, record)
                   VALUES (?, ?, ?)""",
                (str(record.id), snapshot.sha256, snapshot.model_dump_json()),
            )
        return enabled

    def disable(self, identity: UUID) -> SkillRecord:
        with self._transaction() as db:
            record = self._get(db, identity)
            disabled = SkillRecord.model_validate({**record.model_dump(), "enabled": False})
            db.execute(
                "UPDATE skills SET record=? WHERE id=?",
                (disabled.model_dump_json(), str(record.id)),
            )
        return disabled

    def enabled_directory(self) -> tuple[SkillRecord, ...]:
        with self._lock:
            rows = self._db.execute("SELECT record FROM skills").fetchall()
        records = [SkillRecord.model_validate_json(row[0]) for row in rows]
        enabled = (record for record in records if record.enabled)
        return tuple(sorted(enabled, key=lambda item: item.name))

    def load_enabled(self, identity: UUID) -> SkillSnapshot:
        with self._lock:
            record = self._get(self._db, identity)
            if not record.enabled:
                raise SkillValidationError("SKILL_DISABLED")
            row = self._db.execute(
                "SELECT record FROM skill_snapshots WHERE skill_id=? AND sha256=?",
                (str(record.id), record.sha256),
            ).fetchone()
        if row is None:
            raise SkillValidationError("SKILL_SNAPSHOT_MISSING")
        return SkillSnapshot.model_validate_json(row[0])

    def load_turn_snapshots(self, identities: tuple[UUID, ...]) -> tuple[SkillSnapshot, ...]:
        snapshots = tuple(self.load_enabled(identity) for identity in identities)
        return validate_turn_snapshots(snapshots)

    def load_snapshot(self, identity: UUID, sha256: str) -> SkillSnapshot:
        """Resolve a persisted historical snapshot for an already-created turn only."""
        with self._lock:
            row = self._db.execute(
                "SELECT record FROM skill_snapshots WHERE skill_id=? AND sha256=?",
                (str(identity), sha256),
            ).fetchone()
        if row is None:
            raise SkillValidationError("SKILL_SNAPSHOT_MISSING")
        return SkillSnapshot.model_validate_json(row[0])

    def save_server(self, config: McpServerConfig) -> McpServerConfig:
        """Persist configuration only; credentials remain in the caller's secret store."""
        with self._transaction() as db:
            db.execute(
                """INSERT INTO mcp_servers (id, record) VALUES (?, ?)
                   ON CONFLICT(id) DO UPDATE SET record=excluded.record""",
                (str(config.id), config.model_dump_json()),
            )
        return config

    def get_server(self, identity: UUID) -> McpServerConfig:
        with self._lock:
            row = self._db.execute(
                "SELECT record FROM mcp_servers WHERE id=?", (str(identity),)
            ).fetchone()
        if row is None:
            raise SkillValidationError("MCP_SERVER_NOT_FOUND")
        return McpServerConfig.model_validate_json(row[0])

    def list_servers(self) -> tuple[McpServerConfig, ...]:
        with self._lock:
            rows = self._db.execute("SELECT record FROM mcp_servers").fetchall()
        servers = [McpServerConfig.model_validate_json(row[0]) for row in rows]
        return tuple(sorted(servers, key=lambda item: str(item.id)))

    @staticmethod
    def _get(db: sqlite3.Connection, identity: UUID) -> SkillRecord:
        row = db.execute("SELECT record FROM skills WHERE id=?", (str(identity),)).fetchone()
        if row is None:
            raise SkillValidationError("SKILL_NOT_FOUND")
        return SkillRecord.model_validate_json(row[0])
