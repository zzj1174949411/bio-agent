"""Bounded, cancellable evaluation jobs. Never execute model-proposed tools."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import time
from builtins import list as List
from pathlib import Path
from threading import RLock
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from bioagent.control_center.evaluations import (
    AgentDataset,
    AgentQuestion,
    EvaluationError,
    EvaluationStore,
    _hash,
)
from bioagent.control_center.usage import now
from bioagent.knowledge.evaluation import EvaluationDataset, GenerationConfig
from bioagent.knowledge.retrieval_models import (
    AskRequest,
    EvaluationControls,
    EvaluationSource,
    WikiSnapshot,
)
from bioagent.knowledge.store import KnowledgeError
from bioagent.models.evaluation_limits import validate_limits, validate_snapshot
from bioagent.models.profiles import ModelSnapshot
from bioagent.models.usage import usage_scope

TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}


class RagDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["rag-live.v1"]
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    knowledge_base_ids: tuple[UUID, ...] = Field(min_length=1, max_length=16)
    questions: tuple[AgentQuestion, ...] = Field(min_length=1, max_length=100)


class LiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["rag", "agent"]
    model_profile_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    dataset: dict[str, Any]
    split: Literal["development", "heldout", "all"] = "development"
    mode: Literal["rag", "wiki", "hybrid"] = "rag"
    max_calls: int = Field(ge=1, le=100, strict=True)
    input_max_bytes: int = Field(default=32000, ge=1024, le=32000, strict=True)
    output_max_tokens: int = Field(default=1000, ge=32, le=2000, strict=True)


class LiveEvaluationService:
    def __init__(
        self,
        path: Path,
        results: EvaluationStore,
        profiles: Any,
        adapter: Any,
        answers: Any,
    ) -> None:
        self.results, self.profiles, self.adapter, self.answers = (
            results,
            profiles,
            adapter,
            answers,
        )
        self._lock = RLock()
        # Freeze the loaded implementation at service startup, not at result publication.
        package = Path(__file__).resolve().parents[1]
        self._implementation_sha256 = _hash(
            {
                name: hashlib.sha256((package / name).read_bytes()).hexdigest()
                for name in (
                    "control_center/live_evaluations.py",
                    "control_center/live_agent.py",
                    "workbench/turns.py",
                    "knowledge/answers.py",
                    "models/evaluation_limits.py",
                    "models/adapters.py",
                )
            }
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS evaluation_jobs "
            "(sequence INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE,record TEXT)"
        )
        self._db.commit()
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._semaphore = asyncio.Semaphore(1)
        self._closed = False
        # Restart never resumes paid work; the complete denominator remains visible.
        with self._lock:
            records = [
                json.loads(r[0]) for r in self._db.execute("SELECT record FROM evaluation_jobs")
            ]
        for job in records:
            if job["status"] not in TERMINAL:
                for row in job["rows"]:
                    if row["status"] == "RUNNING":
                        row.update(status="FAILED", reason="EVALUATION_INTERRUPTED_UNKNOWN")
                job.update(status="INTERRUPTED", error_code="EVALUATION_INTERRUPTED_UNKNOWN")
                self._publish(job)
                self._save(job)

    def close_store(self) -> None:
        with self._lock:
            self._db.close()

    def _save(self, job: dict[str, Any]) -> None:
        job["updated_at"] = now()
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO evaluation_jobs(id,record) VALUES(?,?) "
                "ON CONFLICT(id) DO UPDATE SET record=excluded.record",
                (job["id"], json.dumps(job)),
            )

    def get(self, identity: str) -> dict[str, Any]:
        with self._lock:
            row = self._db.execute(
                "SELECT record FROM evaluation_jobs WHERE id=?", (identity,)
            ).fetchone()
        if not row:
            raise EvaluationError("EVALUATION_JOB_NOT_FOUND")
        return json.loads(row[0])  # type: ignore[no-any-return]

    def list(self, limit: int = 25, offset: int = 0) -> dict[str, Any]:
        with self._lock:
            total = self._db.execute("SELECT count(*) FROM evaluation_jobs").fetchone()[0]
            jobs = [
                json.loads(r[0])
                for r in self._db.execute(
                    "SELECT record FROM evaluation_jobs ORDER BY sequence DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                )
            ]
        return {"total": total, "items": [self.public(j) for j in jobs]}

    @staticmethod
    def public(job: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in job.items() if k not in {"request", "rows", "protocol"}}

    def preflight(self, request: LiveRequest) -> dict[str, Any]:
        try:
            profile = self.profiles.get(request.model_profile_id)
            if profile.revision != request.expected_revision:
                raise EvaluationError("EVALUATION_MODEL_CHANGED")
            snapshot = profile.snapshot()
            if request.target == "rag":
                protocol, questions = self._rag_protocol(request, snapshot)
            else:
                agent = AgentDataset.model_validate(request.dataset)
                if snapshot.provider != "ollama":
                    validate_limits(
                        snapshot,
                        max_input_bytes=request.input_max_bytes
                        if snapshot.provider == "deepseek"
                        else None,
                        max_input_tokens=None
                        if snapshot.provider == "deepseek"
                        else request.input_max_bytes + 1024,
                        max_output_tokens=request.output_max_tokens,
                    )
                questions = [q.model_dump(mode="json") for q in agent.questions]
                protocol = agent.model_dump(mode="json")
            ids = [q["id"] for q in questions]
            if not ids or len(ids) > 100 or len(set(ids)) != len(ids):
                raise EvaluationError("EVALUATION_QUESTION_SET_INVALID")
            if len({q["question"].strip().casefold() for q in questions}) != len(ids):
                raise EvaluationError("EVALUATION_QUESTION_SET_INVALID")
            key = {
                "request": request.model_dump(mode="json"),
                "snapshot": snapshot.model_dump(mode="json"),
                "protocol": protocol,
                "implementation_sha256": self._implementation_sha256,
            }
            return dict(
                sha256=_hash(key),
                question_count=len(ids),
                reserved_calls=min(len(ids), request.max_calls),
                protocol_sha256=_hash(protocol),
                model_snapshot=snapshot.model_dump(mode="json"),
                protocol=protocol,
                questions=questions,
                input_max_bytes=request.input_max_bytes,
                output_max_tokens=request.output_max_tokens,
                implementation_sha256=self._implementation_sha256,
            )
        except EvaluationError:
            raise
        except KnowledgeError as error:
            raise EvaluationError(error.code) from error
        except (ValueError, KeyError, TypeError) as error:
            raise EvaluationError("EVALUATION_PROTOCOL_INVALID") from error

    def _rag_protocol(
        self, request: LiveRequest, snapshot: ModelSnapshot
    ) -> tuple[dict[str, Any], List[dict[str, Any]]]:
        protocol: dict[str, Any]
        if request.dataset.get("schema_version") == "rag-live.v1":
            draft = RagDraft.model_validate(request.dataset)
            sources = []
            for base in dict.fromkeys(draft.knowledge_base_ids):
                for doc in self.answers.engine.store.documents(str(base)):
                    if doc["status"] == "READY":
                        sources.append(
                            EvaluationSource(
                                base_id=base,
                                document_id=doc["id"],
                                source_sha256=doc["source_sha256"],
                                parse_revision=doc["published_revision"],
                                index_revision=doc["index_revision"],
                            ).model_dump(mode="json")
                        )
            if not sources:
                raise EvaluationError("EVALUATION_NO_READY_DOCUMENTS")
            protocol = {
                "schema_version": "rag-live.v1",
                "dataset_id": draft.dataset_id,
                "kind": "unlabelled",
                "corpus": sorted(sources, key=lambda x: x["document_id"]),
                "generation": GenerationConfig().model_dump(),
                "wiki_snapshots": [],
                "questions": [q.model_dump(mode="json") for q in draft.questions],
            }
            if request.mode != "rag":
                protocol["wiki_snapshots"] = [
                    s.model_dump(mode="json")
                    for s in self.answers.hybrid.snapshot(tuple(sorted(draft.knowledge_base_ids)))
                ]
            questions = protocol["questions"]
        else:
            dataset = EvaluationDataset.model_validate(request.dataset)
            protocol = dataset.model_dump(mode="json")
            questions = [
                q.model_dump(mode="json")
                for q in dataset.questions
                if request.split == "all" or q.split == request.split
            ]
        protocol["generation"].update(
            input_tokens_per_question=None
            if snapshot.provider == "deepseek"
            else request.input_max_bytes + 1024,
            input_bytes_per_question=request.input_max_bytes
            if snapshot.provider == "deepseek"
            else None,
            output_tokens_per_question=request.output_max_tokens,
        )
        controls = self._controls(request, snapshot, protocol)
        validate_snapshot(snapshot, controls)
        bases = tuple(sorted({s.base_id for s in controls.sources}))
        self.answers._check_evaluation(controls, bases)
        if request.mode != "rag":
            if not controls.wiki_snapshots or any(
                s.generation is None for s in controls.wiki_snapshots
            ):
                raise EvaluationError("EVALUATION_WIKI_SNAPSHOT_REQUIRED")
            current = self.answers.hybrid.snapshot(bases)
            if {s.base_id: s for s in current} != {s.base_id: s for s in controls.wiki_snapshots}:
                raise EvaluationError("EVALUATION_SNAPSHOT_MISMATCH")
        return protocol, questions

    @staticmethod
    def _controls(
        request: LiveRequest, snapshot: ModelSnapshot, protocol: dict[str, Any]
    ) -> EvaluationControls:
        config = GenerationConfig.model_validate(protocol["generation"])
        return EvaluationControls(
            sources=tuple(EvaluationSource.model_validate(s) for s in protocol["corpus"]),
            model_snapshot=snapshot,
            max_input_tokens=config.input_tokens_per_question,
            max_input_bytes=config.input_bytes_per_question,
            max_output_tokens=request.output_max_tokens,
            context_max_bytes=config.context_max_bytes,
            wiki_snapshots=tuple(
                WikiSnapshot.model_validate(s) for s in protocol.get("wiki_snapshots", [])
            ),
        )

    async def submit(
        self, request: LiveRequest, preflight_hash: str, client_id: UUID
    ) -> dict[str, Any]:
        if self._closed:
            raise EvaluationError("EVALUATION_SERVICE_CLOSED")
        identity, request_hash = str(client_id), _hash(request.model_dump(mode="json"))
        try:
            existing = self.get(identity)
        except EvaluationError:
            existing = None
        if existing:
            if existing["request_sha256"] != request_hash:
                raise EvaluationError("EVALUATION_REQUEST_CONFLICT")
            return self.public(existing)
        active = sum(j["status"] not in TERMINAL for j in self.list(100)["items"])
        if active >= 2:
            raise EvaluationError("EVALUATION_QUEUE_FULL")
        prepared = self.preflight(request)
        if prepared["sha256"] != preflight_hash:
            raise EvaluationError("EVALUATION_PREFLIGHT_CHANGED")
        rows = [
            dict(
                question_id=q["id"],
                question=q["question"],
                category=q["category"],
                reference_claims=list(q.get("reference_claims", [])),
                rubric=q["rubric"],
                status="NOT_RUN",
                answer=None,
                reason="BUDGET_NOT_STARTED",
                citations=[],
                scores={},
                automatic_passed=None,
                expected_action=q.get("expected_action"),
                dataset_ids=q.get("dataset_ids", []),
            )
            for q in prepared["questions"]
        ]
        job = dict(
            id=identity,
            target=request.target,
            model_profile_id=str(request.model_profile_id),
            model_snapshot=prepared["model_snapshot"],
            protocol=prepared["protocol"],
            protocol_sha256=prepared["protocol_sha256"],
            implementation_sha256=prepared["implementation_sha256"],
            request=request.model_dump(mode="json"),
            request_sha256=request_hash,
            dataset_id=prepared["protocol"]["dataset_id"],
            status="QUEUED",
            calls=0,
            total=len(rows),
            completed=0,
            current_question=None,
            result_id=None,
            error_code=None,
            rows=rows,
            created_at=now(),
            updated_at=now(),
        )
        self._save(job)
        self._tasks[identity] = asyncio.create_task(self._run(identity))
        return self.public(job)

    async def wait(self, identity: str) -> None:
        task = self._tasks.get(identity)
        if task:
            await asyncio.gather(task, return_exceptions=True)

    async def cancel(self, identity: str) -> dict[str, Any]:
        job = self.get(identity)
        if job["status"] not in TERMINAL:
            job["status"] = "CANCELLED"
            self._save(job)
            task = self._tasks.get(identity)
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                self._tasks.pop(identity, None)
            job = self.get(identity)
            if not job["result_id"]:
                self._publish(job)
                self._save(job)
        return self.public(self.get(identity))

    async def close(self) -> None:
        self._closed = True
        for identity in tuple(self._tasks):
            await self.cancel(identity)

    async def _run(self, identity: str) -> None:
        index: int | None = None
        try:
            async with self._semaphore, asyncio.timeout(1800):
                job = self.get(identity)
                if job["status"] in TERMINAL:
                    return
                job["status"] = "RUNNING"
                self._save(job)
                request = LiveRequest.model_validate(job["request"])
                for index, row in enumerate(job["rows"]):
                    job["current_index"] = index
                    if job["calls"] >= request.max_calls:
                        row["reason"] = "BUDGET_STOP"
                        continue
                    job.update(calls=job["calls"] + 1, current_question=row["question_id"])
                    row.update(status="RUNNING", reason=None)
                    self._save(job)
                    start = time.monotonic()
                    try:
                        with usage_scope("evaluation", evaluation_id=identity):
                            async with asyncio.timeout(60):
                                result = await self._question(job, request, row)
                        # Re-read cancellation state before accepting a late response.
                        if self.get(identity)["status"] == "CANCELLED":
                            raise asyncio.CancelledError()
                        row.update(result)
                        if row["status"] == "FAILED":
                            job["error_code"] = row.get("reason") or "EVALUATION_QUESTION_FAILED"
                    except asyncio.CancelledError:
                        row.update(status="CANCELLED", reason="EVALUATION_CANCELLED")
                        raise
                    except Exception as error:
                        code = getattr(error, "code", None)
                        row.update(
                            status="FAILED",
                            reason=code
                            if code
                            in {
                                "EVALUATION_INPUT_LIMIT",
                                "EVALUATION_MODEL_MISMATCH",
                                "EVALUATION_SNAPSHOT_MISMATCH",
                                "MODEL_NOT_CONFIGURED",
                                "EVIDENCE_STALE",
                                "EVALUATION_LIMITS_UNSUPPORTED",
                                "EVALUATION_OUTPUT_LIMIT",
                            }
                            else "EVALUATION_QUESTION_FAILED",
                        )
                        job["error_code"] = row["reason"]
                    row["elapsed_seconds"] = time.monotonic() - start
                    job["completed"] += 1
                    self._save(job)
                    if row["status"] in {"FAILED", "CANCELLED"}:
                        break
                job["status"] = (
                    "CANCELLED"
                    if any(r["status"] == "CANCELLED" for r in job["rows"])
                    else "FAILED"
                    if job["error_code"]
                    else "COMPLETED"
                )
        except asyncio.CancelledError:
            job = self.get(identity) if index is None else job
            job["status"] = "CANCELLED"
        except Exception:
            job = self.get(identity)
            job.update(status="FAILED", error_code="EVALUATION_RUN_FAILED")
        finally:
            job = self.get(identity) if index is None else job
            if self.get(identity)["status"] == "CANCELLED":
                job["status"] = "CANCELLED"
            if index is not None and job["rows"][index]["status"] == "RUNNING":
                job["rows"][index].update(status="FAILED", reason="EVALUATION_INTERRUPTED_UNKNOWN")
            self._publish(job)
            self._save(job)
            self._tasks.pop(identity, None)

    def _publish(self, job: dict[str, Any]) -> None:
        if job["result_id"]:
            return
        request = job["request"]
        record = dict(
            schema_version="evaluation-center.v1",
            target=job["target"],
            dataset_id=job["dataset_id"],
            dataset_kind=job["protocol"]["kind"],
            protocol_sha256=job["protocol_sha256"],
            split=request["split"],
            mode=request["mode"] if job["target"] == "rag" else "agent_actions",
            execution="live",
            verification="LOCAL_RUN",
            rows=job["rows"],
            job_id=job["id"],
            model_snapshot=job["model_snapshot"],
            implementation_sha256=job.get("implementation_sha256"),
            comparison_key=_hash(
                {
                    "protocol": job["protocol_sha256"],
                    "model": job["model_snapshot"],
                    "split": request["split"],
                    "input": request["input_max_bytes"],
                    "output": request["output_max_tokens"],
                    "implementation": job.get("implementation_sha256"),
                }
            ),
        )
        job["result_id"] = self.results.save_live(record, job["id"])["id"]

    async def _question(
        self, job: dict[str, Any], request: LiveRequest, row: dict[str, Any]
    ) -> dict[str, Any]:
        if request.target == "agent":
            from bioagent.control_center.live_agent import run_agent_question

            return await run_agent_question(
                self.profiles, self.adapter, request, job["model_snapshot"], row
            )
        controls = self._controls(
            request, ModelSnapshot.model_validate(job["model_snapshot"]), job["protocol"]
        )
        ask = await self.answers.submit(
            AskRequest(
                question=row["question"],
                knowledge_base_ids=tuple(sorted({s.base_id for s in controls.sources})),
                model_profile_id=request.model_profile_id,
                evaluation=controls,
                mode=request.mode,
            )
        )
        identity = str(ask.id)
        try:
            while ask.status not in {"COMPLETED", "FAILED", "CANCELLED", "NO_EVIDENCE"}:
                await asyncio.sleep(0.05)
                ask = self.answers.get(identity)
            return dict(
                status=ask.status,
                answer=ask.answer,
                reason=ask.error_code,
                citations=[r.model_dump(mode="json") for r in ask.citations],
                ask_id=identity,
            )
        finally:
            if ask.status not in {"COMPLETED", "FAILED", "CANCELLED", "NO_EVIDENCE"}:
                await self.answers.cancel(identity)
