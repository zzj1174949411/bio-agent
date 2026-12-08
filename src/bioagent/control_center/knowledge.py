"""Consistent, bounded catalog views; no source reads, migrations or processing."""

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from bioagent.control_center.knowledge_models import (
    DOCUMENT_STATUSES,
    DocumentStatus,
    DocumentSummary,
    IndexTaskSummary,
    KnowledgeSnapshot,
    LibrarySummary,
)
from bioagent.knowledge.retrieval_models import IndexJob
from bioagent.knowledge.store import KnowledgeError, KnowledgeStore, identifier

_SAFE_ERRORS = frozenset(
    {
        "KNOWLEDGE_DEPENDENCY_MISSING",
        "KNOWLEDGE_DEPENDENCY_VERSION",
        "KNOWLEDGE_MODELS_MISSING",
        "KNOWLEDGE_MODELS_INVALID",
        "PARSE_PROCESS_FAILED",
        "PARSE_OUTPUT_INVALID",
        "PARSE_TIMEOUT",
        "PARSE_MEMORY_LIMIT",
        "PARSE_OUTPUT_TOO_LARGE",
        "INGESTION_INTERRUPTED",
        "INDEX_INTERRUPTED",
        "INDEX_INTEGRITY_FAILED",
        "INDEX_MODEL_MISMATCH",
        "INDEX_EMPTY",
        "INDEX_CONFLICT",
        "INDEX_VECTOR_INVALID",
        "RAG_DEPENDENCY_MISSING",
        "RAG_MODELS_MISSING",
    }
)
_STAGES = frozenset(
    {"queued", "preflight", "loading_and_parsing", "verifying", "parsed", "failed", "cancelled"}
)
# The last registered index attempt is independent of the currently published index.
_CATALOG = """WITH catalog AS (
    SELECT d.*, j.id AS parse_job_id, j.status AS parse_status, j.stage AS parse_stage,
           j.error_code AS parse_error, r.parser_version,
           i.document_id AS indexed_document, i.parse_revision AS indexed_parse,
           i.model_identity AS index_model, i.dimension AS index_dimension,
           ij.id AS index_job_id, ij.record AS index_job_record,
           CASE WHEN json_valid(ij.record) THEN json_extract(ij.record,'$.status')
                ELSE NULL END AS index_job_status
    FROM documents d JOIN bases b ON b.id=d.base_id
    LEFT JOIN jobs j ON j.document_id=d.id AND j.revision_id=d.current_revision
    LEFT JOIN revisions r ON r.id=d.published_revision AND r.document_id=d.id
    LEFT JOIN indexes i ON i.id=d.index_revision
    LEFT JOIN index_jobs ij ON ij.rowid=(
        SELECT max(last.rowid) FROM index_jobs last WHERE last.document_id=d.id)
    WHERE d.deleted=0 AND b.deleted=0
) """


def _status(raw: str) -> DocumentStatus:
    return raw if raw in DOCUMENT_STATUSES else "UNKNOWN"


def _counts() -> dict[DocumentStatus, int]:
    return dict.fromkeys(DOCUMENT_STATUSES, 0)


def _safe_error(code: str | None) -> str | None:
    return None if code is None else code if code in _SAFE_ERRORS else "PROCESSING_FAILED"


class KnowledgeOperations:
    def __init__(self, store: KnowledgeStore) -> None:
        self.store = store

    def snapshot(
        self,
        *,
        base_id: str | None = None,
        status: DocumentStatus | None = None,
        text: str = "",
        failed_only: bool = False,
        limit: int = 25,
        offset: int = 0,
    ) -> KnowledgeSnapshot:
        if (
            type(limit) is not int
            or not 1 <= limit <= 100
            or type(offset) is not int
            or not 0 <= offset <= 100000
            or (status is not None and status not in DOCUMENT_STATUSES)
            or not isinstance(text, str)
            or len(text) > 200
            or type(failed_only) is not bool
        ):
            raise KnowledgeError("REQUEST_INVALID")
        if base_id is not None:
            identifier(base_id)
        with self.store._db() as db:
            if base_id is not None:
                self.store._one(db, "bases", base_id, "BASE_NOT_FOUND")
            bases = db.execute(
                "SELECT id,name FROM bases WHERE deleted=0 ORDER BY created_at DESC,id LIMIT 501"
            ).fetchall()
            counts_by_base: dict[str, dict[DocumentStatus, int]] = defaultdict(_counts)
            scope_counts = _counts()
            for row in db.execute("""SELECT d.base_id,d.status,count(*) AS n FROM documents d
                JOIN bases b ON b.id=d.base_id WHERE d.deleted=0 AND b.deleted=0
                GROUP BY d.base_id,d.status"""):
                normalized = _status(row["status"])
                counts_by_base[row["base_id"]][normalized] += row["n"]
                if base_id is None or row["base_id"] == base_id:
                    scope_counts[normalized] += row["n"]
            clauses = ["1=1"]
            parameters: list[Any] = []
            if base_id is not None:
                clauses.append("base_id=?")
                parameters.append(base_id)
            if status == "UNKNOWN":
                clauses.append("status NOT IN (" + ",".join("?" for _ in DOCUMENT_STATUSES) + ")")
                parameters.extend(DOCUMENT_STATUSES)
                # UNKNOWN itself is also a valid explicit source marker.
                clauses[-1] = "(" + clauses[-1] + " OR status='UNKNOWN')"
            elif status:
                clauses.append("status=?")
                parameters.append(status)
            if text:
                clauses.append("instr(lower(filename),lower(?))>0")
                parameters.append(text)
            if failed_only:
                clauses.append("(status='FAILED' OR index_job_status='FAILED')")
            where = " WHERE " + " AND ".join(clauses)
            total = db.execute(
                _CATALOG + "SELECT count(*) FROM catalog" + where, parameters
            ).fetchone()[0]
            rows = db.execute(
                _CATALOG
                + "SELECT * FROM catalog"
                + where
                + " ORDER BY created_at DESC,id LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
            items = tuple(self._document(dict(row)) for row in rows)
            return KnowledgeSnapshot(
                observed_at=datetime.now(UTC),
                bases=tuple(
                    LibrarySummary(
                        id=b["id"],
                        name=b["name"],
                        total=sum(counts_by_base[b["id"]].values()),
                        status_counts=counts_by_base[b["id"]],
                    )
                    for b in bases[:500]
                ),
                bases_truncated=len(bases) > 500,
                scope_total=sum(scope_counts.values()),
                status_counts=scope_counts,
                filtered_total=total,
                items=items,
                limit=limit,
                offset=offset,
            )

    @staticmethod
    def _document(row: dict[str, Any]) -> DocumentSummary:
        issues: list[Any] = []
        state = _status(row["status"])
        if state == "UNKNOWN":
            issues.append("STATUS_UNKNOWN")
        if row["parse_job_id"] is None:
            issues.append("PARSE_JOB_MISSING")
        matches = bool(
            state == "READY"
            and row["index_revision"]
            and row["indexed_document"] == row["id"]
            and row["indexed_parse"] == row["published_revision"] == row["current_revision"]
        )
        if row["index_revision"] and not matches or state == "READY" and not matches:
            issues.append("INDEX_RECORD_MISMATCH")
        index_job = None
        if row["index_job_record"] is not None:
            try:
                job = IndexJob.model_validate_json(row["index_job_record"])
                if str(job.id) != row["index_job_id"] or str(job.document_id) != row["id"]:
                    raise ValueError("INDEX_JOB_INVALID")
                index_job = IndexTaskSummary(
                    id=job.id,
                    status=job.status,
                    error_code=_safe_error(job.error_code),
                    model_identity=job.model_identity,
                    updated_at=datetime.fromisoformat(job.updated_at),
                )
            except ValueError:
                issues.append("INDEX_JOB_INVALID")
        return DocumentSummary(
            id=UUID(row["id"]),
            base_id=UUID(row["base_id"]),
            filename=row["filename"],
            source_sha256=row["source_sha256"],
            created_at=row["created_at"],
            status=state,
            current_revision=row["current_revision"],
            published_revision=row["published_revision"],
            parser_version=row["parser_version"],
            parse_job_id=row["parse_job_id"],
            parse_status=_status(row["parse_status"]) if row["parse_status"] else None,
            parse_stage=(row["parse_stage"] if row["parse_stage"] in _STAGES else "UNKNOWN")
            if row["parse_job_id"]
            else None,
            parse_error=_safe_error(row["parse_error"]),
            index_revision=row["index_revision"],
            index_model=row["index_model"],
            index_dimension=row["index_dimension"],
            index_record_matches=matches,
            index_job=index_job,
            issues=tuple(issues),
        )
