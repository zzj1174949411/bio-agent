"""Durable SQLite job state store with ownership isolation, sharing grants, and recovery."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any
from uuid import uuid4

from bioagent.auth.store import UserRecord, UserRole


class ComputeStoreError(ValueError):
    """Stable deterministic error code for compute job state transitions."""


class ComputeJobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


_TERMINAL = frozenset(
    {ComputeJobStatus.COMPLETED, ComputeJobStatus.FAILED, ComputeJobStatus.CANCELLED}
)


@dataclass(frozen=True)
class ComputeJobRecord:
    job_id: str
    job_type: str
    status: ComputeJobStatus
    owner_user_id: str
    owner_username: str
    input_dir: str
    output_dir: str
    params: dict[str, Any]
    result: dict[str, Any] | None
    error_code: str | None
    error_message: str | None
    cancel_requested: bool
    worker_id: str | None
    heartbeat_at: str | None
    created_at: str
    updated_at: str
    started_at: str | None
    finished_at: str | None

    def to_public_dict(self, *, artifacts: list[str] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status.value,
            "owner_user_id": self.owner_user_id,
            "owner_username": self.owner_username,
            "params": self.params,
            "result": self.result,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "cancel_requested": self.cancel_requested,
            "worker_id": self.worker_id,
            "heartbeat_at": self.heartbeat_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }
        if artifacts is not None:
            payload["artifacts"] = artifacts
        return payload


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


class ComputeStore:
    """Persists compute jobs independently of Redis so job history survives broker restarts."""

    def __init__(self, db_path: Path, runs_root: Path) -> None:
        self._path = db_path
        self._runs_root = runs_root
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._runs_root.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @property
    def runs_root(self) -> Path:
        return self._runs_root

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS compute_jobs (
                    job_id TEXT PRIMARY KEY,
                    job_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL,
                    owner_username TEXT NOT NULL,
                    input_dir TEXT NOT NULL,
                    output_dir TEXT NOT NULL,
                    params_json TEXT NOT NULL,
                    result_json TEXT,
                    error_code TEXT,
                    error_message TEXT,
                    cancel_requested INTEGER NOT NULL DEFAULT 0,
                    worker_id TEXT,
                    heartbeat_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_compute_jobs_owner ON compute_jobs(owner_user_id);
                CREATE INDEX IF NOT EXISTS idx_compute_jobs_status ON compute_jobs(status);

                CREATE TABLE IF NOT EXISTS compute_job_grants (
                    job_id TEXT NOT NULL REFERENCES compute_jobs(job_id) ON DELETE CASCADE,
                    viewer_user_id TEXT NOT NULL,
                    granted_by_user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (job_id, viewer_user_id)
                );
                """
            )

    def create_job(
        self,
        *,
        job_type: str,
        owner_user_id: str,
        owner_username: str,
        params: dict[str, Any],
        job_id: str | None = None,
    ) -> ComputeJobRecord:
        jid = job_id or str(uuid4())
        base = self._runs_root / jid
        input_dir = base / "inputs"
        output_dir = base / "outputs"
        input_dir.mkdir(parents=True, exist_ok=True)
        output_dir.mkdir(parents=True, exist_ok=True)
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO compute_jobs (
                    job_id, job_type, status, owner_user_id, owner_username,
                    input_dir, output_dir, params_json, result_json,
                    error_code, error_message, cancel_requested, worker_id,
                    heartbeat_at, created_at, updated_at, started_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, 0, NULL, NULL, ?, ?, NULL, NULL)
                """,
                (
                    jid,
                    job_type,
                    ComputeJobStatus.QUEUED.value,
                    owner_user_id,
                    owner_username,
                    str(input_dir),
                    str(output_dir),
                    json.dumps(params, ensure_ascii=False),
                    now,
                    now,
                ),
            )
        record = self.get_job(jid)
        assert record is not None
        return record

    def get_job(self, job_id: str) -> ComputeJobRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM compute_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return self._row_to_job(row) if row is not None else None

    def list_jobs_for_user(self, user: UserRecord, *, limit: int = 50) -> list[ComputeJobRecord]:
        bounded = max(1, min(limit, 200))
        with self._connect() as conn:
            if user.role is UserRole.ADMIN:
                rows = conn.execute(
                    "SELECT * FROM compute_jobs ORDER BY created_at DESC LIMIT ?",
                    (bounded,),
                ).fetchall()
            elif user.role is UserRole.RESEARCHER:
                rows = conn.execute(
                    """
                    SELECT DISTINCT j.*
                    FROM compute_jobs j
                    LEFT JOIN compute_job_grants g ON g.job_id = j.job_id
                    WHERE j.owner_user_id = ? OR g.viewer_user_id = ?
                    ORDER BY j.created_at DESC
                    LIMIT ?
                    """,
                    (user.user_id, user.user_id, bounded),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT j.*
                    FROM compute_jobs j
                    JOIN compute_job_grants g ON g.job_id = j.job_id
                    WHERE g.viewer_user_id = ?
                    ORDER BY j.created_at DESC
                    LIMIT ?
                    """,
                    (user.user_id, bounded),
                ).fetchall()
        return [self._row_to_job(row) for row in rows]

    def can_read_job(self, job: ComputeJobRecord, user: UserRecord) -> bool:
        if user.role is UserRole.ADMIN or job.owner_user_id == user.user_id:
            return True
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT 1 FROM compute_job_grants
                WHERE job_id = ? AND viewer_user_id = ?
                """,
                (job.job_id, user.user_id),
            ).fetchone()
        return row is not None

    def can_manage_job(self, job: ComputeJobRecord, user: UserRecord) -> bool:
        if user.role is UserRole.ADMIN:
            return True
        return user.role is UserRole.RESEARCHER and job.owner_user_id == user.user_id

    def grant_viewer(self, job_id: str, viewer_user_id: str, granted_by_user_id: str) -> None:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO compute_job_grants
                    (job_id, viewer_user_id, granted_by_user_id, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (job_id, viewer_user_id, granted_by_user_id, now),
            )

    def mark_running(self, job_id: str, worker_id: str) -> ComputeJobRecord | None:
        now = _iso(_utc_now())
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE compute_jobs
                SET status = ?, worker_id = ?, heartbeat_at = ?, started_at = ?, updated_at = ?
                WHERE job_id = ? AND status = ? AND cancel_requested = 0
                """,
                (
                    ComputeJobStatus.RUNNING.value,
                    worker_id,
                    now,
                    now,
                    now,
                    job_id,
                    ComputeJobStatus.QUEUED.value,
                ),
            )
            if cur.rowcount == 0:
                return None
        return self.get_job(job_id)

    def touch_heartbeat(self, job_id: str, worker_id: str) -> None:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE compute_jobs
                SET heartbeat_at = ?, updated_at = ?
                WHERE job_id = ? AND worker_id = ? AND status = ?
                """,
                (now, now, job_id, worker_id, ComputeJobStatus.RUNNING.value),
            )

    def mark_completed(self, job_id: str, result: dict[str, Any]) -> ComputeJobRecord:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE compute_jobs
                SET status = ?, result_json = ?, error_code = NULL, error_message = NULL,
                    finished_at = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (
                    ComputeJobStatus.COMPLETED.value,
                    json.dumps(result, ensure_ascii=False),
                    now,
                    now,
                    job_id,
                ),
            )
        record = self.get_job(job_id)
        assert record is not None
        return record

    def mark_failed(self, job_id: str, error_code: str, error_message: str) -> ComputeJobRecord:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE compute_jobs
                SET status = ?, error_code = ?, error_message = ?, finished_at = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (
                    ComputeJobStatus.FAILED.value,
                    error_code,
                    error_message[:500],
                    now,
                    now,
                    job_id,
                ),
            )
        record = self.get_job(job_id)
        assert record is not None
        return record

    def request_cancel(self, job_id: str) -> ComputeJobRecord:
        job = self.get_job(job_id)
        if job is None:
            raise ComputeStoreError("JOB_NOT_FOUND")
        if job.status in _TERMINAL:
            return job
        now = _iso(_utc_now())
        with self._connect() as conn:
            if job.status is ComputeJobStatus.QUEUED:
                conn.execute(
                    """
                    UPDATE compute_jobs
                    SET status = ?, cancel_requested = 1, finished_at = ?, updated_at = ?
                    WHERE job_id = ? AND status = ?
                    """,
                    (
                        ComputeJobStatus.CANCELLED.value,
                        now,
                        now,
                        job_id,
                        ComputeJobStatus.QUEUED.value,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE compute_jobs
                    SET cancel_requested = 1, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (now, job_id),
                )
        updated = self.get_job(job_id)
        assert updated is not None
        return updated

    def mark_cancelled(self, job_id: str) -> ComputeJobRecord:
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE compute_jobs
                SET status = ?, cancel_requested = 1, finished_at = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (ComputeJobStatus.CANCELLED.value, now, now, job_id),
            )
        record = self.get_job(job_id)
        assert record is not None
        return record

    def recover_stale_jobs(self, *, stale_after_seconds: int = 300) -> list[str]:
        cutoff = _iso(_utc_now() - timedelta(seconds=max(1, stale_after_seconds)))
        now = _iso(_utc_now())
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT job_id FROM compute_jobs
                WHERE status = ? AND (heartbeat_at IS NULL OR heartbeat_at < ?)
                """,
                (ComputeJobStatus.RUNNING.value, cutoff),
            ).fetchall()
            recovered = [str(row["job_id"]) for row in rows]
            for jid in recovered:
                conn.execute(
                    """
                    UPDATE compute_jobs
                    SET status = ?, error_code = ?, error_message = ?,
                        finished_at = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (
                        ComputeJobStatus.FAILED.value,
                        "WORKER_STALE_RECOVERED",
                        "Worker heartbeat expired; job marked failed during recovery.",
                        now,
                        now,
                        jid,
                    ),
                )
        return recovered

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> ComputeJobRecord:
        return ComputeJobRecord(
            job_id=str(row["job_id"]),
            job_type=str(row["job_type"]),
            status=ComputeJobStatus(str(row["status"])),
            owner_user_id=str(row["owner_user_id"]),
            owner_username=str(row["owner_username"]),
            input_dir=str(row["input_dir"]),
            output_dir=str(row["output_dir"]),
            params=json.loads(str(row["params_json"])),
            result=json.loads(str(row["result_json"])) if row["result_json"] else None,
            error_code=str(row["error_code"]) if row["error_code"] else None,
            error_message=str(row["error_message"]) if row["error_message"] else None,
            cancel_requested=bool(row["cancel_requested"]),
            worker_id=str(row["worker_id"]) if row["worker_id"] else None,
            heartbeat_at=str(row["heartbeat_at"]) if row["heartbeat_at"] else None,
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            started_at=str(row["started_at"]) if row["started_at"] else None,
            finished_at=str(row["finished_at"]) if row["finished_at"] else None,
        )
