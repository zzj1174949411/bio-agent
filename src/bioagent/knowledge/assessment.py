"""Drive admitted PDF and assessment work independently of any browser session."""

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import datetime
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from langchain_core.messages import BaseMessage

from bioagent.control_center.usage import UsageStore
from bioagent.knowledge.answers import AnswerService, answer_messages, checked_answer
from bioagent.knowledge.assessment_models import Budget, Question, Submission
from bioagent.knowledge.assessment_scoring import (
    JUDGE_VERSION,
    TOP_K,
    bind_anchors,
    judge_messages,
    normalized,
    ranking,
    validate_judgment,
)
from bioagent.knowledge.assessment_store import ACTIVE, AssessmentStore, digest
from bioagent.knowledge.hybrid import context_payload
from bioagent.knowledge.retrieval_models import Chunk, LocalEvidence
from bioagent.knowledge.store import KnowledgeError, _now
from bioagent.models.adapters import ModelAdapter, error_code
from bioagent.models.evaluation_limits import bind_output_limit, validate_limits
from bioagent.models.profiles import ModelError, ModelSnapshot
from bioagent.models.store import ModelProfileStore
from bioagent.models.usage import usage_scope

logger = logging.getLogger(__name__)
CONTEXT_BYTES = 24000
PHASES = ("generate", "judge")
TRANSIENT = {"INGESTION_INTERRUPTED", "INDEX_INTERRUPTED"}


def stage(run: dict[str, Any], value: str) -> None:
    run["status"] = value
    run["stages"].setdefault(value, _now())


def elapsed(start: str, end: str) -> float:
    return max(0.0, (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())


class KnowledgeAssessment:
    def __init__(
        self, answers: AnswerService, profiles: ModelProfileStore, adapter: ModelAdapter,
        usage: UsageStore,
    ) -> None:
        self.answers, self.engine = answers, answers.engine
        self.knowledge = self.engine.store
        self.store = AssessmentStore(self.knowledge)
        self.profiles, self.adapter = profiles, adapter
        self._task: asyncio.Task[None] | None = None
        self.usage = usage
        self._dispatch_lock = asyncio.Lock()
        self._inflight: dict[str, tuple[asyncio.Task[Any], UUID]] = {}

    def _model(self, key: UUID, budget: Budget, *, configured: bool = True) -> dict[str, Any]:
        with self.profiles._transaction():
            profile = self.profiles.get(key)
            snapshot = profile.snapshot()
            validate_limits(
                snapshot,
                max_input_bytes=budget.per_input_bytes,
                max_input_tokens=None if snapshot.provider == "deepseek" else 65024,
                max_output_tokens=budget.per_output_tokens,
            )
            if configured:
                self.profiles.request_config(key, snapshot)
            return {
                "id": str(key),
                "snapshot": snapshot.model_dump(mode="json"),
                "connection_id": str(profile.connection_id) if profile.connection_id else None,
                "connection_revision": (
                    self.profiles.connections.get(profile.connection_id).revision
                    if profile.connection_id else None
                ),
            }

    def models(self) -> list[dict[str, Any]]:
        budget = Budget(calls=0, input_bytes=0, output_tokens=0)
        items = []
        cursor = None
        while True:
            page = self.profiles.list(limit=100, cursor=cursor)
            for profile in page.items:
                try:
                    self._model(profile.id, budget)
                    warning = None
                except (KnowledgeError, ModelError) as error:
                    warning = error.code
                items.append({
                    "id": str(profile.id), "label": profile.label, "model": profile.model,
                    "supported": warning is None, "reason": warning,
                })
            cursor = page.next_cursor
            if not cursor:
                return items

    def submit(self, options: Submission, pdfs: list[tuple[str, bytes]]) -> dict[str, Any]:
        base = str(options.base_id)
        key = str(options.request_id)
        file_list = [(name, sha256(content).hexdigest()) for name, content in pdfs]
        fingerprint = digest([options.model_dump(mode="json"), file_list])
        previous = self.store.existing(key, fingerprint)
        if previous is not None:
            return previous
        dataset = self.store.dataset(str(options.dataset_id)) if options.dataset_id else None
        models = {
            phase: self._model(identity, options.budget)
            for phase, identity in zip(PHASES, (options.generate_model_id, options.judge_model_id),
                                       strict=True)
            if identity is not None and options.budget is not None
        }
        with self.knowledge._db():
            previous = self.store.existing(key, fingerprint)
            if previous is not None:
                return previous
            self.knowledge.base(base)
            documents: dict[str, Any] = {}
            for identity in options.document_ids:
                doc = self.knowledge.document(str(identity))
                if doc["base_id"] != base or doc["status"] != "READY" or not doc["index_revision"]:
                    raise KnowledgeError("ASSESSMENT_DOCUMENT_NOT_READY")
                documents[doc["id"]] = self._document(doc, True)
                documents[doc["id"]]["selected_index"] = doc["index_revision"]
            seen = set()
            for (name, content), (_, sha) in zip(pdfs, file_list, strict=True):
                if sha in seen:
                    continue
                seen.add(sha)
                result = self.knowledge.import_pdf(base, name, content)
                doc = result["document"]
                documents[doc["id"]] = self._document(doc, result["duplicate"])
            start = _now()
            run = {
                "id": str(uuid4()), "created_at": start, "updated_at": start,
                "options": options.model_dump(mode="json"), "status": "QUEUED",
                "base_name": self.knowledge.base(base)["name"],
                "error_code": None, "stages": {"QUEUED": start}, "documents": documents,
                "submitted": len(pdfs) or len(documents), "sources": None,
                "dataset": None if dataset is None else {
                    k: dataset[k] for k in ("id", "name", "version", "digest", "questions")
                },
                "models": models, "strategy": {
                    "retrieval": "bm25+dense-rrf60", "k": TOP_K,
                    "context_bytes": CONTEXT_BYTES, "selection": "original-first-budget-v2",
                    "generation": "rag-answer.v1", "judge": JUDGE_VERSION,
                },
                "questions": {} if dataset is None else {
                    q["id"]: {"reference": q, "status": "NOT_RUN", "phases": {}}
                    for q in dataset["dataset"]["questions"]
                },
                "reserved": {"calls": 0, "input_bytes": 0, "output_tokens": 0},
            }
            self.store.insert(run, fingerprint)
            return run

    @staticmethod
    def _document(doc: dict[str, Any], duplicate: bool) -> dict[str, Any]:
        return {
            "document_id": doc["id"], "filename": doc["filename"], "sha256": doc["source_sha256"],
            "parse_job": doc["job"]["id"], "parse_revision": doc["current_revision"],
            "parse_owned": not duplicate, "index_owned": False,
            "index_job": None, "reused": duplicate, "status": doc["status"],
            "stage": doc["job"]["stage"], "progress": doc["job"]["progress"],
        }

    async def start(self) -> None:
        await asyncio.to_thread(self._recover)
        self._task = asyncio.create_task(self._loop())

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    def _recover(self) -> None:
        with self.knowledge._db():
            for run in self.store.pending():
                uncertain = False
                for row in run["questions"].values():
                    for phase in row["phases"].values():
                        if phase["status"] == "RESERVED":
                            phase["status"] = "INTERRUPTED_UNKNOWN"
                            uncertain = True
                if uncertain:
                    stage(run, "INTERRUPTED")
                else:
                    run["recover_local"] = not bool(run["sources"])
                self.store.save(run)

    async def cancel(self, key: str) -> dict[str, Any]:
        def persist() -> dict[str, Any]:
            with self.knowledge._db():
                run = self.store.get(key)
                if run["status"] in (*ACTIVE, "INTERRUPTED"):
                    self._cancel_owned(run)
                    stage(run, "CANCELLED")
                    for row in run["questions"].values():
                        if row["status"] in {"NOT_RUN", "RUNNING"}:
                            row["status"] = "CANCELLED"
                        for phase in row["phases"].values():
                            if phase["status"] == "RESERVED":
                                phase["status"] = "CANCELLED"
                    self.store.save(run)
                return run
        async with self._dispatch_lock:
            run = await asyncio.to_thread(persist)
            if key in self._inflight:
                task, identity = self._inflight[key]
                self.usage.finish(str(identity), status="CANCELLED", usage=None)
                task.cancel()
            return run

    def _cancel_owned(self, run: dict[str, Any]) -> None:
        elsewhere = [
            item for other in self.store.pending() if other["id"] != run["id"]
            for item in other["documents"].values()
        ]
        shared_documents = {item["document_id"] for item in elsewhere}
        for item in run["documents"].values():
            if item["document_id"] in shared_documents:
                continue
            if item.get("parse_owned"):
                try:
                    job = self.knowledge.job(item["parse_job"])
                    if job["status"] in {"QUEUED", "PARSING"}:
                        job = self.knowledge.cancel(item["parse_job"])
                except KnowledgeError as error:
                    if error.code not in {"JOB_NOT_FOUND", "DOCUMENT_NOT_FOUND"}:
                        raise
                else:
                    if job["status"] == "CANCELLED":
                        item.update(status="CANCELLED", stage=None)
            if item.get("index_owned") and item["index_job"]:
                index = self.engine.catalog.cancel(item["index_job"])
                if index.status == "CANCELLED":
                    item.update(status="CANCELLED", stage=None)

    def resume(self, key: str) -> dict[str, Any]:
        with self.knowledge._db():
            run = self.store.get(key)
            if run["status"] == "FAILED" and not run["sources"]:
                run["retry_local"] = True
            elif run["status"] != "INTERRUPTED":
                raise KnowledgeError("ASSESSMENT_RESUME_UNAVAILABLE")
            run["error_code"] = None
            stage(run, "QUEUED")
            self.store.save(run)
            return run

    def _change(
        self, key: str, update: Callable[[dict[str, Any]], None], *, verify: bool = False
    ) -> dict[str, Any]:
        # Match the existing answer service's lock order.
        with self.engine._lock, self.knowledge._db():
            run = self.store.get(key)
            if run["status"] not in ACTIVE:
                raise KnowledgeError("ASSESSMENT_INACTIVE")
            if verify:
                self._check_sources(run)
            update(run)
            self.store.save(run)
            return run

    def _advance(self, key: str) -> dict[str, Any]:
        def advance(run: dict[str, Any]) -> None:
            if run["sources"] is not None:
                stage(run, "EVALUATING")
                return
            base = run["options"]["base_id"]
            active = {row["document_id"]: row for row in self.engine.catalog.active([base])}
            waiting_parse = False
            failed = False
            for ident, item in run["documents"].items():
                doc = self.knowledge.document(ident)
                job = self.knowledge.job(item["parse_job"])
                item.update(stage=job["stage"], progress=job["progress"])
                if job["status"] in {"QUEUED", "PARSING"}:
                    item["status"] = job["status"]
                    waiting_parse = True
                    continue
                if job["status"] in {"FAILED", "CANCELLED"}:
                    if run.get("retry_local") or (
                        run.get("recover_local") and job["error_code"] in TRANSIENT
                    ):
                        created = doc["status"] in {"FAILED", "CANCELLED"}
                        job = self.knowledge.retry(ident) if created else doc["job"]
                        item.update(
                            parse_job=job["id"], parse_revision=job["revision_id"],
                            parse_owned=created, index_job=None, index_owned=False,
                            status=job["status"], error_code=None,
                        )
                        waiting_parse = True
                    else:
                        item.update(status="FAILED", error_code=job["error_code"] or job["status"])
                        failed = True
                    continue
                if doc["published_revision"] != item["parse_revision"]:
                    raise KnowledgeError("EVIDENCE_STALE")
                item["parse_seconds"] = elapsed(job["created_at"], job["updated_at"])
                if ident in active:
                    index = active[ident]
                    own = item["index_job"]
                    selected = item.get("selected_index")
                    if selected and selected != index["id"]:
                        raise KnowledgeError("EVIDENCE_STALE")
                    if not own or str(self.engine.catalog.job(own).index_revision) == index["id"]:
                        item.update(status="READY", index_revision=index["id"], error_code=None)
                        continue
                if item.get("selected_index"):
                    raise KnowledgeError("EVIDENCE_STALE")
                index_job = (
                    self.engine.catalog.job(item["index_job"]) if item["index_job"] else None
                )
                if index_job and index_job.status in {"FAILED", "CANCELLED"}:
                    if run.get("retry_local") or (
                        run.get("recover_local") and index_job.error_code in TRANSIENT
                    ):
                        index_job = None
                    else:
                        item.update(status="FAILED", error_code=index_job.error_code or
                                    index_job.status)
                        failed = True
                        continue
                if index_job is None:
                    existing = self.engine.catalog.state(ident).latest_job
                    try:
                        if existing and existing.status in {"QUEUED", "INDEXING"}:
                            if (
                                str(existing.parse_revision) != item["parse_revision"]
                                or existing.model_identity != self.engine.identity
                                or existing.dimension != self.engine.dimension
                            ):
                                raise KnowledgeError("INDEX_CONFLICT")
                            index_job = existing
                            item["index_owned"] = False
                        else:
                            index_job = self.engine.enqueue(ident)
                            item["index_owned"] = True
                    except KnowledgeError as error:
                        item.update(status="FAILED", error_code=error.code)
                        failed = True
                        continue
                item.update(
                    index_job=str(index_job.id), status=index_job.status, error_code=None,
                    stage=index_job.stage, progress=index_job.progress,
                )
            run.pop("retry_local", None)
            run.pop("recover_local", None)
            if failed:
                stage(run, "FAILED")
                run["error_code"] = "ASSESSMENT_INGEST_FAILED"
            elif all(item["status"] == "READY" for item in run["documents"].values()):
                self._freeze(run, active)
                stage(run, "EVALUATING" if run["dataset"] else "COMPLETED")
            else:
                stage(run, "PARSING" if waiting_parse else "INDEXING")
        return self._change(key, advance)

    def _freeze(self, run: dict[str, Any], active: dict[str, Any]) -> None:
        sources = {}
        anchors = {}
        for ident, item in run["documents"].items():
            index = active[ident]
            manifest = self.engine._manifest(index)
            parsed = manifest["provenance"]
            chunks = [Chunk.model_validate(chunk) for chunk in manifest["chunks"]]
            record = {
                "document_id": ident, "source_sha256": item["sha256"],
                "parse_revision": index["parse_revision"], "index_revision": index["id"],
                "embedding_identity": index["model_identity"],
                "chunking_algorithm": manifest.get(
                    "chunking_algorithm", chunks[0].chunking_algorithm
                ),
                "parser_version": parsed["parser_version"], "page_count": parsed["page_count"],
                "chunks": len(chunks), "manifest_sha256": index["manifest_sha256"],
            }
            persisted = self.engine.catalog.job(manifest["job"]["id"])
            item["index_seconds"] = elapsed(persisted.created_at, persisted.updated_at)
            item["chunking_seconds"] = persisted.chunking_seconds
            item["vector_index_seconds"] = persisted.indexing_seconds
            item["index_reused"] = item["index_job"] is None
            sources[ident] = record
            if any(row["reference"]["evidence"] for row in run["questions"].values()):
                anchors[item["sha256"]] = {**record, "pages": self._anchor_pages(chunks)}
        run["sources"] = sources
        for row in run["questions"].values():
            question = Question.model_validate(row["reference"])
            row["anchor_status"], row["anchors"] = bind_anchors(question, anchors)

    @staticmethod
    def _anchor_pages(chunks: list[Chunk]) -> dict[int, list[str]]:
        # Deduplicate overlapping exact source slices before validating human anchors.
        pages: dict[int, dict[tuple[Any, ...], str]] = {}
        for chunk in chunks:
            for source in chunk.sources:
                if source.field == "ocr_text":
                    continue
                source_pages = {loc.page for loc in source.locations}
                for page in source_pages:
                    group = pages.setdefault(page, {})
                    if len(source_pages) == 1:
                        group[(source.element_id, source.field, source.field_index,
                               source.start, source.end)] = source.text
            if not chunk.sources and chunk.kind not in {"picture", "image"}:
                legacy_pages = {loc.page for loc in chunk.locations}
                for page in legacy_pages:
                    group = pages.setdefault(page, {})
                    if len(legacy_pages) == 1:
                        group[(chunk.element_id, chunk.part)] = chunk.text
        result = {}
        for page, entries in pages.items():
            merged: dict[tuple[Any, ...], list[tuple[int, str]]] = {}
            for key, value in sorted(entries.items()):
                if len(key) == 2:
                    merged.setdefault(key, []).append((0, value))
                    continue
                start = key[-2]
                spans = merged.setdefault(key[:3], [])
                if spans:
                    previous, text = spans[-1]
                    end = previous + len(text)
                    if start <= end:
                        spans[-1] = (previous, text + value[max(0, end - start):])
                        continue
                spans.append((start, value))
            result[page] = [
                normalized(value) for spans in merged.values() for _, value in spans
                if normalized(value)
            ]
        return result

    def _check_sources(self, run: dict[str, Any]) -> None:
        if run["sources"] is None:
            raise KnowledgeError("EVIDENCE_STALE")
        base = run["options"]["base_id"]
        active = {row["document_id"]: row for row in self.engine.catalog.active([base])}
        for ident, source in run["sources"].items():
            index = active.get(ident)
            if not index or index["id"] != source["index_revision"]:
                raise KnowledgeError("EVIDENCE_STALE")
            if index["manifest_sha256"] != source["manifest_sha256"]:
                raise KnowledgeError("EVIDENCE_STALE")
            self.engine._manifest(index, verify_vectors=False)

    def _retrieve(self, run: dict[str, Any], question: Question) -> dict[str, Any]:
        self._check_sources(run)
        found = self.answers.hybrid.retrieve(
            question.question, [run["options"]["base_id"]], "rag",
            tuple(UUID(record["index_revision"]) for record in run["sources"].values()),
            (), CONTEXT_BYTES, top_k=TOP_K,
        )
        return {
            "ranked": [hit.reference.model_dump(mode="json") for hit in found.original_hits],
            "context": context_payload(found.page.items, ()),
            "context_refs": [hit.reference.model_dump(mode="json") for hit in found.page.items],

        }

    def _prepare(self, config: dict[str, Any], budget: Budget) -> tuple[Any, ModelSnapshot]:
        key = UUID(config["id"])
        with self.profiles._transaction():
            if self._model(key, budget) != config:
                raise KnowledgeError("ASSESSMENT_MODEL_CHANGED")
            return self.adapter.prepare(key, ModelSnapshot.model_validate(config["snapshot"]))

    async def _call(
        self, run: dict[str, Any], qid: str, phase: str, messages: list[BaseMessage],
        interpret: Callable[[object], dict[str, Any]],
    ) -> None:
        key = run["id"]
        budget = Budget.model_validate(run["options"]["budget"])
        config = run["models"].get(phase)

        def update(status: str, **data: Any) -> Callable[[dict[str, Any]], None]:
            return lambda item: item["questions"][qid]["phases"].setdefault(phase, {}).update(
                status=status, **data
            )

        if phase in run["questions"][qid]["phases"]:
            return
        if config is None:
            await asyncio.to_thread(self._change, key, update("MODEL_NOT_SELECTED"))
            return
        size = len(json.dumps([
            {"role": m.type, "content": m.content} for m in messages
        ], ensure_ascii=False).encode())
        if size > budget.per_input_bytes:
            await asyncio.to_thread(self._change, key, update("INPUT_LIMIT"))
            return
        try:
            model, snap = await asyncio.to_thread(self._prepare, config, budget)
        except (KnowledgeError, ModelError) as error:
            await asyncio.to_thread(self._change, key, update(error.code))
            return
        bounded = bind_output_limit(
            model, snap, budget.per_output_tokens, json_mode=phase == "judge"
        )

        identity = uuid4()

        def reserve(item: dict[str, Any]) -> None:
            current = item["questions"][qid]["phases"]
            if phase in current:
                raise KnowledgeError("ASSESSMENT_PHASE_RESERVED")
            cost = {"calls": 1, "input_bytes": size, "output_tokens": budget.per_output_tokens}
            if any(item["reserved"][k] + value > getattr(budget, k) for k, value in cost.items()):
                current[phase] = {"status": "BUDGET_EXHAUSTED"}
                return
            for k, value in cost.items():
                item["reserved"][k] += value
            current[phase] = {
                "status": "RESERVED", "reservation": cost, "created_at": _now(),
                "usage_id": str(identity),
            }

        async def invoke() -> Any:
            with usage_scope("evaluation", task_id=key):
                return await bounded.ainvoke(messages, config={"run_id": identity})

        usage = None
        try:
            async with self._dispatch_lock:
                saved = await asyncio.to_thread(self._change, key, reserve, verify=True)
                if saved["questions"][qid]["phases"][phase]["status"] != "RESERVED":
                    return
                task = asyncio.create_task(invoke())
                self._inflight[key] = (task, identity)
            async with asyncio.timeout(65) as deadline:
                response = await task
                if deadline.expired():
                    self.usage.finish(str(identity), status="FAILED", usage=None)
                    raise TimeoutError
                if task.cancelling():
                    raise asyncio.CancelledError
            usage = getattr(response, "usage_metadata", None)
            outcome = update("COMPLETED", usage=usage, **interpret(response.content))
        except asyncio.CancelledError:
            current = asyncio.current_task()
            if current is not None and current.cancelling():
                raise
            return
        except (KnowledgeError, TimeoutError) as error:
            if isinstance(error, KnowledgeError) and error.code in {
                "ASSESSMENT_INACTIVE", "EVIDENCE_STALE", "ASSESSMENT_PHASE_RESERVED"
            }:
                raise
            outcome = update(
                error.code if isinstance(error, KnowledgeError) else "MODEL_TIMEOUT", usage=usage
            )
        except Exception as error:
            outcome = update(error_code(error), usage=usage)
        finally:
            self._inflight.pop(key, None)
        await asyncio.to_thread(self._change, key, outcome, verify=True)

    async def _question(self, run: dict[str, Any], qid: str) -> None:
        key = run["id"]
        row = run["questions"][qid]
        question = Question.model_validate(row["reference"])
        await asyncio.to_thread(self._change, key, lambda r: r["questions"][qid].update(
            status="RUNNING"
        ))
        if "ranked" not in row:
            try:
                found = await asyncio.to_thread(self._retrieve, run, question)
            except KnowledgeError as error:
                if error.code == "EVIDENCE_STALE":
                    raise
                code = error.code
                await asyncio.to_thread(self._change, key, lambda r: r["questions"][qid].update(
                    status="RETRIEVAL_FAILED", error_code=code
                ))
                return

            metrics = ranking(
                [item["document_id"] for item in found["ranked"]],
                {item["document_id"] for item in row["anchors"]},
            )
            run = await asyncio.to_thread(self._change, key, lambda r: r["questions"][qid].update(
                **found, metrics=metrics
            ), verify=True)
            row = run["questions"][qid]
        if "generate" not in row["phases"]:
            if not row["context_refs"]:
                reason = "CONTEXT_LIMIT" if row["ranked"] else "NO_EVIDENCE"
                await asyncio.to_thread(self._change, key, lambda r: r["questions"][qid][
                    "phases"
                ].update(generate={"status": reason}))
            else:
                messages = answer_messages(question.question, (), ())
                messages[-1].content = json.dumps(
                    {"question": question.question, **row["context"]}, ensure_ascii=False
                )
                references = tuple(LocalEvidence.model_validate(ref) for ref in row["context_refs"])

                def interpret(content: object) -> dict[str, Any]:
                    answer, refs = checked_answer(content, references)
                    return {"answer": answer.answer, "citations": [
                        ref.model_dump(mode="json") for ref in refs
                    ]}

                await self._call(run, qid, "generate", messages, interpret)
        run = await asyncio.to_thread(self.store.get, key)
        row = run["questions"][qid]
        if run["status"] not in ACTIVE:
            return
        generated = row["phases"]["generate"]
        if generated["status"] == "COMPLETED" and "judge" not in row["phases"]:
            citations = [item["chunk_id"] for item in generated["citations"]]

            def judge(content: object) -> dict[str, Any]:
                if not isinstance(content, str):
                    raise KnowledgeError("JUDGMENT_INVALID")
                return {"judgment": validate_judgment(content, question, citations)}

            await self._call(run, qid, "judge", judge_messages(
                question, generated["answer"], row["context"], citations
            ), judge)
        await asyncio.to_thread(self._change, key, lambda r: r["questions"][qid].update(
            status="COMPLETED"
        ), verify=True)

    async def _loop(self) -> None:
        while True:
            for pending in await asyncio.to_thread(self.store.pending):
                key = pending["id"]
                try:
                    run = await asyncio.to_thread(self._advance, key)
                    if run["status"] == "EVALUATING":
                        for qid, row in run["questions"].items():
                            if row["status"] in {"NOT_RUN", "RUNNING"}:
                                await self._question(run, qid)
                        await asyncio.to_thread(
                            self._change, key, lambda item: stage(item, "COMPLETED"), verify=True
                        )
                except Exception as error:
                    code = error.code if isinstance(error, KnowledgeError) else "ASSESSMENT_FAILED"
                    if code == "ASSESSMENT_FAILED":
                        logger.error("Assessment %s failed: %s", key, type(error).__name__)
                    if code != "ASSESSMENT_INACTIVE":
                        try:
                            await asyncio.to_thread(
                                self._change, key, self._failure_update(code)
                            )
                        except KnowledgeError as inactive:
                            if inactive.code != "ASSESSMENT_INACTIVE":
                                raise
            await asyncio.sleep(0.25)

    def _failure_update(self, code: str) -> Callable[[dict[str, Any]], None]:
        return lambda run: self._fail(run, code)

    @staticmethod
    def _fail(run: dict[str, Any], code: str) -> None:
        run["error_code"] = code
        stage(run, "FAILED")
        for row in run["questions"].values():
            if row["status"] == "RUNNING":
                row.update(status="FAILED", error_code=code)
            for phase in row["phases"].values():
                if phase["status"] == "RESERVED":
                    phase["status"] = "INTERRUPTED_UNKNOWN"
