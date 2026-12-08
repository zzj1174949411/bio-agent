"""Atomic knowledge assessments and immutable reference dataset versions."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import Any
from uuid import uuid4

from bioagent.knowledge.assessment_models import Dataset
from bioagent.knowledge.store import KnowledgeError, KnowledgeStore, _now

ACTIVE = ("QUEUED", "PARSING", "INDEXING", "EVALUATING")


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class AssessmentStore:
    def __init__(self, knowledge: KnowledgeStore) -> None:
        self.knowledge = knowledge
        with knowledge._db() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS assessment_datasets (
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL,
                    digest TEXT UNIQUE NOT NULL, record TEXT NOT NULL, created_at TEXT NOT NULL,
                    UNIQUE(name,version));
                CREATE TABLE IF NOT EXISTS assessments (
                    id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL,
                    digest TEXT NOT NULL, status TEXT NOT NULL, record TEXT NOT NULL);
            """)

    def import_dataset(self, dataset: Dataset) -> dict[str, Any]:
        payload = dataset.model_dump(mode="json")
        fingerprint = digest(payload)
        with self.knowledge._db() as db:
            row = db.execute(
                "SELECT id FROM assessment_datasets WHERE digest=?", (fingerprint,)
            ).fetchone()
            if row:
                return self.dataset(row["id"])
            version = db.execute(
                "SELECT COALESCE(MAX(version),0)+1 FROM assessment_datasets WHERE name=?",
                (dataset.name,),
            ).fetchone()[0]
            key = str(uuid4())
            db.execute(
                "INSERT INTO assessment_datasets VALUES (?,?,?,?,?,?)",
                (key, dataset.name, version, fingerprint, json.dumps(payload), _now()),
            )
            return self.dataset(key)

    def dataset(self, key: str) -> dict[str, Any]:
        with self.knowledge._db() as db:
            row = db.execute("SELECT * FROM assessment_datasets WHERE id=?", (key,)).fetchone()
            if not row:
                raise KnowledgeError("ASSESSMENT_DATASET_NOT_FOUND")
            record = dict(row)
            record["dataset"] = json.loads(record.pop("record"))
            record["questions"] = len(record["dataset"]["questions"])
            return record

    def datasets(self) -> list[dict[str, Any]]:
        with self.knowledge._db() as db:
            return [
                {**{key: row[key] for key in ("id", "name", "version", "digest", "created_at")},
                 "questions": len(json.loads(row["record"])["questions"])}
                for row in db.execute(
                    "SELECT * FROM assessment_datasets ORDER BY rowid DESC"
                )
            ]

    def existing(self, key: str, fingerprint: str) -> dict[str, Any] | None:
        with self.knowledge._db() as db:
            row = db.execute(
                "SELECT digest,record FROM assessments WHERE request_id=?", (key,)
            ).fetchone()
            if row is None:
                return None
            if row["digest"] != fingerprint:
                raise KnowledgeError("ASSESSMENT_REQUEST_CONFLICT")
            record: dict[str, Any] = json.loads(row["record"])
            return record

    def insert(self, run: dict[str, Any], fingerprint: str) -> None:
        with self.knowledge._db() as db:
            db.execute(
                "INSERT INTO assessments VALUES (?,?,?,?,?)",
                (run["id"], run["options"]["request_id"], fingerprint,
                 run["status"], json.dumps(run)),
            )

    def get(self, key: str) -> dict[str, Any]:
        with self.knowledge._db() as db:
            row = db.execute("SELECT record FROM assessments WHERE id=?", (key,)).fetchone()
            if not row:
                raise KnowledgeError("ASSESSMENT_NOT_FOUND")
            record: dict[str, Any] = json.loads(row["record"])
            return record

    def history(self, limit: int, offset: int) -> dict[str, Any]:
        with self.knowledge._db() as db:
            return {
                "total": db.execute("SELECT COUNT(*) FROM assessments").fetchone()[0],
                "items": [
                    {k: run[k] for k in ("id", "options", "created_at", "status", "error_code")
                     } | {"base_name": run.get("base_name")}
                    for row in db.execute(
                        "SELECT record FROM assessments ORDER BY rowid DESC LIMIT ? OFFSET ?",
                        (limit, offset),
                    )
                    for run in [json.loads(row[0])]
                ],
            }

    def pending(self) -> list[dict[str, Any]]:
        with self.knowledge._db() as db:
            return [json.loads(row[0]) for row in db.execute(
                "SELECT record FROM assessments WHERE status IN (?,?,?,?) ORDER BY rowid", ACTIVE
            )]

    def save(self, run: dict[str, Any]) -> None:
        run["updated_at"] = _now()
        with self.knowledge._db() as db:
            db.execute(
                "UPDATE assessments SET status=?,record=? WHERE id=?",
                (run["status"], json.dumps(run), run["id"]),
            )
