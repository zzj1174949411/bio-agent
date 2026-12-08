"""Frozen evaluation results, explicit provenance and revisioned human scoring."""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections import Counter
from pathlib import Path
from threading import RLock
from typing import Any, Literal, Self
from uuid import UUID, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from bioagent.control_center.usage import now
from bioagent.knowledge.evaluation import METRICS, EvaluationDataset, protocol_hash, run_evaluation
from bioagent.knowledge.retrieval_models import LocalEvidence
from bioagent.models.profiles import ModelProfile, ModelSnapshot


class EvaluationError(ValueError):
    pass


class ResultRow(BaseModel):
    model_config = ConfigDict(extra="ignore")
    question_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    status: Literal["COMPLETED", "NO_EVIDENCE", "FAILED", "CANCELLED", "NOT_RUN"]
    answer: str | None = Field(default=None, max_length=32000)
    reason: str | None = Field(default=None, max_length=128, pattern=r"^[A-Z0-9_]+$")
    citations: tuple[LocalEvidence, ...] = Field(default=(), max_length=100)
    elapsed_seconds: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class AgentQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    question: str = Field(min_length=1, max_length=4096)
    category: str = Field(min_length=1, max_length=64)
    rubric: str = Field(min_length=1, max_length=4096)
    reference_claims: tuple[str, ...] = Field(default=(), max_length=20)
    expected_action: (
        Literal["answer", "clarify", "plan_analysis", "dataset_search", "geo_lookup", "geo_import"]
        | None
    ) = None
    dataset_ids: tuple[UUID, ...] = Field(default=(), max_length=16)


class AgentDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal["agent-eval.v1"] = "agent-eval.v1"
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    kind: Literal["synthetic_example", "pilot", "formal"]
    questions: tuple[AgentQuestion, ...] = Field(min_length=1, max_length=1000)


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _snapshot(report: dict[str, Any]) -> dict[str, Any] | None:
    raw = report.get("model_snapshot")
    if raw is None:
        return None
    snapshot = ModelSnapshot.model_validate(raw)
    ModelProfile.safe_url(snapshot.base_url)
    return snapshot.model_dump(mode="json")


class EvaluationStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._db = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self._db.execute("""CREATE TABLE IF NOT EXISTS evaluation_results (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
            target TEXT NOT NULL, record TEXT NOT NULL)""")
        self._db.execute("""CREATE TABLE IF NOT EXISTS evaluation_score_history (
            run_id TEXT NOT NULL, revision INTEGER NOT NULL, question_id TEXT NOT NULL,
            created_at TEXT NOT NULL, previous_scores TEXT NOT NULL, scores TEXT NOT NULL,
            PRIMARY KEY(run_id,revision))""")
        self._db.commit()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def save_live(self, record: dict[str, Any], job_id: str) -> dict[str, Any]:
        """A crash between result/job commits must not create a second report."""
        identity = str(uuid5(UUID(job_id), "evaluation-result"))
        with self._lock:
            try:
                return self.get(identity)
            except EvaluationError:
                return self._save(record, identity=identity)

    def _save(self, record: dict[str, Any], *, identity: str | None = None) -> dict[str, Any]:
        record.update(id=identity or str(uuid4()), created_at=now(), revision=1)
        self._summarize(record)
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO evaluation_results(id,target,record) VALUES(?,?,?)",
                (record["id"], record["target"], json.dumps(record)),
            )
        return record

    @staticmethod
    def _summarize(record: dict[str, Any]) -> None:
        rows = record["rows"]
        values = [row["scores"].get("correct") for row in rows]
        scored = [value for value in values if value is not None]
        record.update(
            total=len(rows),
            scored=len(scored),
            mean_scored=sum(scored) / len(scored) if scored else None,
            mean_all=sum(scored) / len(rows) if scored and len(scored) == len(rows) else None,
            counts=dict(Counter(row["status"] for row in rows)),
            checks_passed=sum(row.get("automatic_passed") is True for row in rows),
            checks_total=sum(row.get("automatic_passed") is not None for row in rows),
        )

    def import_rag(
        self,
        dataset: dict[str, Any],
        report: dict[str, Any],
        *,
        verified: bool = False,
    ) -> dict[str, Any]:
        try:
            protocol = EvaluationDataset.model_validate(dataset)
            split = report["split"]
            if split not in {"all", "development", "heldout"}:
                raise ValueError()
            questions = {q.id: q for q in protocol.questions if split == "all" or q.split == split}
            results = [ResultRow.model_validate(row) for row in report["results"]]
            model = _snapshot(report)
            if (
                not questions
                or report["schema_version"] != "literature-results.v1"
                or report["protocol_sha256"] != protocol_hash(protocol)
                or report["dataset_id"] != protocol.dataset_id
                or report["dataset_kind"] != protocol.kind
                or report["question_ids"] != list(questions)
                or len(results) != len(questions)
                or {r.question_id for r in results} != set(questions)
                or report["execution"] not in {"live", "dry-run"}
                or report["mode"] not in {"rag", "wiki", "hybrid"}
                or report["generation"] != protocol.generation.model_dump()
            ):
                raise ValueError()
            if report["execution"] == "dry-run" and any(r.status != "NOT_RUN" for r in results):
                raise ValueError()
            rows = []
            sources = {s.document_id: s for s in protocol.corpus}
            for row in results:
                for ref in row.citations:
                    source = sources.get(ref.document_id)
                    if not source or (ref.base_id, ref.parse_revision, ref.index_revision) != (
                        source.base_id,
                        source.parse_revision,
                        source.index_revision,
                    ):
                        raise ValueError()
                q = questions[row.question_id]
                rows.append(
                    {
                        **row.model_dump(mode="json"),
                        "question": q.question,
                        "category": q.category,
                        "reference_claims": list(q.reference_claims),
                        "rubric": q.rubric,
                        "scores": {},
                        "automatic_passed": None,
                    }
                )
        except (KeyError, TypeError, ValueError, ValidationError) as error:
            raise EvaluationError("EVALUATION_REPORT_INVALID") from error
        # Explicit projection: never retain arbitrary diagnostics, headers, paths or keys.
        record = dict(
            schema_version="evaluation-center.v1",
            target="rag",
            dataset_id=protocol.dataset_id,
            dataset_kind=protocol.kind,
            protocol_sha256=protocol_hash(protocol),
            split=split,
            mode=report["mode"],
            execution=report["execution"],
            rows=rows,
            verification="LOCAL_RUN" if verified else "IMPORTED_UNVERIFIED",
            comparison_key=_hash(
                {
                    key: report.get(key)
                    for key in (
                        "protocol_sha256",
                        "split",
                        "model_snapshot",
                        "generation",
                        "implementation_sha256",
                        "answer_schema_sha256",
                        "wiki_snapshots",
                        "software_versions",
                        "provider_controls",
                        "wiki_build",
                        "execution",
                    )
                }
            ),
            model_snapshot=model,
            generation=protocol.generation.model_dump(),
            corpus=[s.model_dump(mode="json") for s in protocol.corpus],
            wiki_snapshots=[s.model_dump(mode="json") for s in protocol.wiki_snapshots],
        )
        return self._save(record)

    def import_agent(self, dataset: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
        try:
            protocol = AgentDataset.model_validate(dataset)
            questions = {q.id: q for q in protocol.questions}
            rows = [ResultRow.model_validate(r) for r in report["results"]]
            normalized = protocol.model_dump(mode="json")
            hashes = {_hash(normalized)}
            # Task59 protocols did not have these optional online-only fields.
            # Never omit them when they carry an actual expectation or dataset context.
            if all(q.expected_action is None and not q.dataset_ids for q in protocol.questions):
                for question in normalized["questions"]:
                    question.pop("expected_action")
                    question.pop("dataset_ids")
                hashes.add(_hash(normalized))
            if (
                len(questions) != len(protocol.questions)
                or len(rows) != len(questions)
                or {r.question_id for r in rows} != set(questions)
                or report["schema_version"] != "agent-results.v1"
                or report["protocol_sha256"] not in hashes
                or report["execution"] not in {"live", "mock", "dry-run"}
                or report["split"] not in {"development", "heldout", "all"}
                or any(r.citations for r in rows)
                or (report["execution"] == "dry-run" and any(r.status != "NOT_RUN" for r in rows))
            ):
                raise ValueError()
            model = _snapshot(report)
            record_rows = [
                {
                    **r.model_dump(mode="json"),
                    **{
                        k: v
                        for k, v in questions[r.question_id].model_dump(mode="json").items()
                        if k != "id"
                    },
                    "scores": {},
                    "automatic_passed": None,
                }
                for r in rows
            ]
        except (ValueError, KeyError, TypeError, ValidationError) as error:
            raise EvaluationError("EVALUATION_REPORT_INVALID") from error
        return self._save(
            dict(
                schema_version="evaluation-center.v1",
                target="agent",
                dataset_id=protocol.dataset_id,
                dataset_kind=protocol.kind,
                protocol_sha256=report["protocol_sha256"],
                split=report["split"],
                mode="agent_policy",
                execution=report["execution"],
                verification="IMPORTED_UNVERIFIED",
                model_snapshot=model,
                rows=record_rows,
                comparison_key=_hash(
                    {
                        "protocol": report["protocol_sha256"],
                        "split": report["split"],
                        "model": model,
                        "execution": report["execution"],
                    }
                ),
            )
        )

    def rag_preflight(self, dataset: dict[str, Any], split: str = "development") -> dict[str, Any]:
        if split not in {"development", "heldout", "all"}:
            raise EvaluationError("EVALUATION_SPLIT_INVALID")
        try:
            report = run_evaluation(dataset, split=split)  # type: ignore[arg-type]
            return self.import_rag(dataset, report, verified=True)
        except (ValueError, ValidationError) as error:
            raise EvaluationError("EVALUATION_PROTOCOL_INVALID") from error

    def agent_baseline(self) -> dict[str, Any]:
        from bioagent.control_center.agent_evaluation import EvaluationHarness, load_eval_cases

        cases = load_eval_cases()
        rows: list[dict[str, Any]] = []
        for case in cases:
            try:
                result = EvaluationHarness().run(case)
                passed = (
                    result.outcome == case.expected_outcome
                    and result.executor_calls == case.expected_executor_calls
                    and result.model_calls == case.expected_model_calls
                )
                answer = json.dumps(
                    dict(
                        outcome=result.outcome,
                        model_calls=result.model_calls,
                        mock_executor_calls=result.executor_calls,
                    )
                )
            except Exception:
                passed, answer = False, None
            rows.append(
                dict(
                    question_id=case.name,
                    question=case.user_goal,
                    category="planner_policy",
                    status="COMPLETED" if passed else "FAILED",
                    answer=answer,
                    reason=None if passed else "AGENT_REGRESSION_FAILED",
                    citations=[],
                    reference_claims=[
                        f"预期 {case.expected_outcome}；Mock执行次数 {case.expected_executor_calls}"
                    ],
                    rubric="仅验证固定Mock输出下的计划、校验与审批边界，不证明模型选择正确。",
                    scores={},
                    automatic_passed=passed,
                )
            )
        protocol = _hash([vars(case) for case in cases])
        return self._save(
            dict(
                schema_version="evaluation-center.v1",
                target="agent",
                dataset_id="planner-policy-v1",
                dataset_kind="synthetic_example",
                protocol_sha256=protocol,
                split="development",
                mode="planner_policy",
                execution="mock",
                verification="LOCAL_RUN",
                rows=rows,
                comparison_key=_hash({"protocol": protocol, "execution": "mock"}),
            )
        )

    def get(self, identity: str) -> dict[str, Any]:
        try:
            identity = str(UUID(identity))
        except ValueError as error:
            raise EvaluationError("EVALUATION_NOT_FOUND") from error
        with self._lock:
            row = self._db.execute(
                "SELECT record FROM evaluation_results WHERE id=?", (identity,)
            ).fetchone()
            if not row:
                raise EvaluationError("EVALUATION_NOT_FOUND")
            return json.loads(row[0])  # type: ignore[no-any-return]

    def list(self, target: str | None = None, limit: int = 25, offset: int = 0) -> dict[str, Any]:
        where = " WHERE target=?" if target else ""
        params = (target,) if target else ()
        with self._lock:
            total = self._db.execute(
                "SELECT count(*) FROM evaluation_results" + where, params
            ).fetchone()[0]
            rows = [
                json.loads(row[0])
                for row in self._db.execute(
                    "SELECT record FROM evaluation_results"
                    + where
                    + " ORDER BY sequence DESC LIMIT ? OFFSET ?",
                    (*params, limit, offset),
                )
            ]
        return dict(
            items=[{k: v for k, v in row.items() if k != "rows"} for row in rows], total=total
        )

    def score(
        self,
        identity: str,
        question_id: str,
        scores: dict[str, float | None],
        revision: int,
    ) -> dict[str, Any]:
        if (
            not scores
            or not set(scores) <= set(METRICS)
            or any(
                v is not None
                and (type(v) not in {int, float} or not math.isfinite(v) or not 0 <= v <= 1)
                for v in scores.values()
            )
        ):
            raise EvaluationError("EVALUATION_SCORE_INVALID")
        with self._lock, self._db:
            record = self.get(identity)
            if record["revision"] != revision:
                raise EvaluationError("EVALUATION_REVISION_CONFLICT")
            row = next((r for r in record["rows"] if r["question_id"] == question_id), None)
            if row is None:
                raise EvaluationError("EVALUATION_QUESTION_NOT_FOUND")
            if row["status"] == "NOT_RUN" and any(v is not None for v in scores.values()):
                raise EvaluationError("UNRUN_CANNOT_BE_SCORED")
            if row["status"] in {"FAILED", "CANCELLED"} and scores.get("correct") not in {None, 0}:
                raise EvaluationError("FAILED_CANNOT_BE_CORRECT")
            self._db.execute(
                "INSERT INTO evaluation_score_history VALUES(?,?,?,?,?,?)",
                (
                    record["id"],
                    record["revision"] + 1,
                    question_id,
                    now(),
                    json.dumps(row["scores"]),
                    json.dumps(scores),
                ),
            )
            row["scores"].update(scores)
            record["revision"] += 1
            self._summarize(record)
            self._db.execute(
                "UPDATE evaluation_results SET record=? WHERE id=?",
                (json.dumps(record), record["id"]),
            )
            return record

    def compare(self, left: str, right: str) -> dict[str, Any]:
        a, b = self.get(left), self.get(right)
        if a["target"] != b["target"] or a["comparison_key"] != b["comparison_key"]:
            raise EvaluationError("EVALUATION_PROTOCOL_MISMATCH")
        if any(r["execution"] == "live" and not r.get("model_snapshot") for r in (a, b)):
            raise EvaluationError("EVALUATION_PROTOCOL_MISMATCH")
        differences = []
        right_rows = {r["question_id"]: r for r in b["rows"]}
        for row in a["rows"]:
            first, second = (
                row["scores"].get("correct"),
                right_rows[row["question_id"]]["scores"].get("correct"),
            )
            if first is not None and second is not None:
                differences.append(second - first)
        return dict(
            total_pairs=a["total"],
            scored_pairs=len(differences),
            mean_difference=sum(differences) / len(differences) if differences else None,
            provisional=len(differences) != a["total"],
        )
