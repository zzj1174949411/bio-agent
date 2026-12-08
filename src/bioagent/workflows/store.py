"""SQLite persistence for workflow revisions and their atomic event stream."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from uuid import UUID

from bioagent.workflows.models import WorkflowConflict, WorkflowEvent, WorkflowRun


class WorkflowStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS workflow_revisions (
                    id TEXT NOT NULL, revision INTEGER NOT NULL, state_version INTEGER NOT NULL,
                    record TEXT NOT NULL, PRIMARY KEY (id, revision)
                );
                CREATE TABLE IF NOT EXISTS workflow_events (
                    seq INTEGER PRIMARY KEY, id TEXT NOT NULL, revision INTEGER NOT NULL,
                    kind TEXT NOT NULL, step_id TEXT, at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS workflow_events_by_id ON workflow_events(id, seq);
            """)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=5)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    @staticmethod
    def _latest(db: sqlite3.Connection, identity: UUID) -> tuple[int, int] | None:
        row = db.execute(
            "SELECT revision,state_version FROM workflow_revisions "
            "WHERE id=? ORDER BY revision DESC LIMIT 1", (str(identity),)
        ).fetchone()
        return None if row is None else (int(row[0]), int(row[1]))

    @staticmethod
    def _event(db: sqlite3.Connection, run: WorkflowRun, event: str, step_id: str | None) -> None:
        db.execute(
            "INSERT INTO workflow_events (id,revision,kind,step_id,at) VALUES (?,?,?,?,?)",
            (str(run.id), run.revision, event, step_id, run.updated_at.isoformat()),
        )

    @staticmethod
    def _serialize(run: WorkflowRun) -> str:
        return run.model_dump_json(exclude={"approved", "status"})

    def create(self, run: WorkflowRun, *, previous: WorkflowRun | None = None) -> None:
        with self._transaction() as db:
            latest = self._latest(db, run.id)
            expected = None if previous is None else (previous.revision, previous.state_version)
            next_revision = 1 if previous is None else previous.revision + 1
            if latest != expected or run.revision != next_revision:
                raise WorkflowConflict("WORKFLOW_STATE_CONFLICT")
            db.execute(
                "INSERT INTO workflow_revisions VALUES (?,?,?,?)",
                (str(run.id), run.revision, run.state_version, self._serialize(run)),
            )
            self._event(db, run, "CREATED" if previous is None else "REVISED", None)

    def read(self, identity: UUID, *, revision: int | None = None) -> WorkflowRun:
        with closing(self._connect()) as db:
            query = "SELECT record FROM workflow_revisions WHERE id=?"
            args: tuple[str | int, ...] = (str(identity),)
            if revision is not None:
                query += " AND revision=?"
                args += (revision,)
            row = db.execute(query + " ORDER BY revision DESC LIMIT 1", args).fetchone()
        if row is None:
            raise WorkflowConflict("WORKFLOW_NOT_FOUND")
        return WorkflowRun.model_validate_json(row[0])

    def latest(self, conversation: UUID) -> WorkflowRun | None:
        with closing(self._connect()) as db:
            row = db.execute("""
                SELECT record FROM workflow_revisions
                WHERE json_extract(record, '$.conversation_id')=?
                ORDER BY rowid DESC LIMIT 1
            """, (str(conversation),)).fetchone()
        return None if row is None else WorkflowRun.model_validate_json(row[0])

    def scheduled(self) -> tuple[WorkflowRun, ...]:
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT w.record FROM workflow_revisions w JOIN (
                    SELECT id, MAX(revision) AS revision FROM workflow_revisions GROUP BY id
                ) current ON current.id=w.id AND current.revision=w.revision
                WHERE json_extract(w.record,'$.conversation_id') IS NOT NULL
                  AND json_extract(w.record,'$.approved_at') IS NOT NULL
                  AND (
                    EXISTS (
                      SELECT 1 FROM json_each(w.record,'$.steps')
                      WHERE json_extract(value,'$.state') IN ('STARTING','RUNNING')
                    )
                    OR (
                      NOT json_extract(w.record,'$.cancel_requested')
                      AND EXISTS (
                        SELECT 1 FROM json_each(w.record,'$.steps')
                        WHERE json_extract(value,'$.state') = 'PENDING'
                      )
                      AND NOT EXISTS (
                        SELECT 1 FROM json_each(w.record,'$.steps')
                        WHERE json_extract(value,'$.state') IN ('FAILED','NEEDS_REVIEW','CANCELLED')
                      )
                    )
                  )
                ORDER BY w.rowid LIMIT 32
            """).fetchall()
        return tuple(WorkflowRun.model_validate_json(row[0]) for row in rows)

    def monitor_runs(self, *, limit: int = 501) -> tuple[WorkflowRun, ...]:
        """Return only each workflow's latest persisted revision for monitoring."""
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT w.record FROM workflow_revisions w JOIN (
                    SELECT id, MAX(revision) AS revision FROM workflow_revisions GROUP BY id
                ) current ON current.id=w.id AND current.revision=w.revision
                ORDER BY json_extract(w.record, '$.updated_at') DESC, w.id LIMIT ?
            """, (limit,)).fetchall()
        return tuple(WorkflowRun.model_validate_json(row[0]) for row in rows)

    def save(
        self,
        run: WorkflowRun,
        *,
        expected_state_version: int,
        event: str,
        step_id: str | None = None,
    ) -> None:
        with self._transaction() as db:
            if (
                self._latest(db, run.id) != (run.revision, expected_state_version)
                or run.state_version != expected_state_version + 1
            ):
                raise WorkflowConflict("WORKFLOW_STATE_CONFLICT")
            db.execute(
                "UPDATE workflow_revisions SET state_version=?,record=? WHERE id=? AND revision=?",
                (run.state_version, self._serialize(run), str(run.id), run.revision),
            )
            self._event(db, run, event, step_id)

    def events(self, identity: UUID, *, after: int = 0) -> tuple[WorkflowEvent, ...]:
        self.read(identity)
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT seq,revision,kind,step_id,at FROM workflow_events "
                "WHERE id=? AND seq>? ORDER BY seq LIMIT 200", (str(identity), after)
            ).fetchall()
        return tuple(
            WorkflowEvent(
                seq=seq, revision=revision, kind=kind, step_id=step,
                at=datetime.fromisoformat(at),
            )
            for seq, revision, kind, step, at in rows
        )
