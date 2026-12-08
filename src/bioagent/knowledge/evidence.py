"""Evidence capability storage. Persist coordinates and digests, resolve text on every read."""

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4, uuid5

from bioagent.knowledge.evidence_models import (
    BundleCreate,
    BundleItem,
    EvidenceBundle,
    SourceNoteCreate,
)
from bioagent.knowledge.retrieval_models import AskTask
from bioagent.knowledge.store import KnowledgeError, _now
from bioagent.workbench.knowledge import WorkbenchKnowledge
from bioagent.workbench.models import WorkbenchError


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_hash(payload: Any) -> str:
    return sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def evidence_bytes(items: list[BundleItem]) -> int:
    # Count the actual serialized items, including repeated SourceSpan.text and JSON framing.
    return len(
        canonical_json([i.model_dump(mode="json", exclude_none=True) for i in items]).encode(
            "utf-8"
        )
    )


class EvidenceService:
    def resolve(self, conversation: UUID, identities: tuple[UUID, ...]) -> tuple[Any, ...]:
        """Resolve only explicitly selected citations; never widen to a base search."""
        if len(identities) > 4:
            raise KnowledgeError("EVIDENCE_LIMIT")
        items, hits = {}, {}
        # Each get owns its sticky-revocation transaction. Do not wrap in another db context.
        for identity in identities:
            bundle = self.get(conversation, identity)
            for item in bundle.items:
                key = item.reference.chunk_id
                items[key] = item
                hit = self.bridge.hit(conversation, bundle.turn_id, key)
                chunk = self.bridge.answers.engine.validate(hit.reference, (hit,))
                hits[key] = hit.model_copy(update={"chunk": chunk})
        if len(items) > 6 or evidence_bytes(list(items.values())) > 24000:
            raise KnowledgeError("EVIDENCE_LIMIT")
        return tuple(hits.values())

    def __init__(
        self,
        bridge: WorkbenchKnowledge,
        *,
        authorize: Callable[[UUID], None] | None = None,
        verify_run: Callable[[UUID], None] | None = None,
    ):
        self.bridge = bridge
        self.store = bridge.answers.engine.store
        self.authorize = authorize or (lambda _: None)
        self.verify_run = verify_run
        with self.store._db() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS evidence_bundles "
                "(id TEXT PRIMARY KEY, record TEXT NOT NULL)"
            )

    @contextmanager
    def _publication(self) -> Iterator[sqlite3.Connection]:
        # Commit AnswerService's sticky revocation even when public evidence is rejected.
        error = None
        with self.bridge.answers.engine._lock, self.store._db() as db:
            try:
                yield db
            except KnowledgeError as caught:
                error = caught
        if error is not None:
            raise error

    def _task(self, conversation: UUID, turn: UUID, ask: UUID) -> AskTask:
        self.authorize(conversation)
        try:
            task = self.bridge.task(conversation, turn)
        except WorkbenchError as error:
            raise KnowledgeError("EVIDENCE_INVALID") from error
        if task.id != ask:
            raise KnowledgeError("EVIDENCE_INVALID")
        if task.status != "COMPLETED":
            raise KnowledgeError("EVIDENCE_STALE")
        return task

    def _payload(self, record: dict[str, Any]) -> EvidenceBundle:
        conversation, turn, ask = (
            UUID(record[k]) for k in ("conversation_id", "turn_id", "ask_id")
        )
        task = self._task(conversation, turn, ask)
        snapshot = task.model_dump(
            mode="json",
            exclude_none=True,
            include={
                "fixed_scope",
                "fixed_revisions",
                "source_epochs",
                "requested_mode",
                "actual_mode",
                "fallback_reason",
                "wiki_snapshot",
                "audit",
            },
        )
        snapshot["wiki_navigation"] = [
            {
                "base_id": str(n.base_id),
                "generation": str(n.generation),
                "page_id": str(n.page_id),
                "source_chunk_ids": [str(k) for k in n.source_chunk_ids],
                "sha256": canonical_hash(n.model_dump(mode="json", exclude_none=True)),
            }
            for n in task.wiki_navigation
        ]
        items = []
        for key in record["chunk_ids"]:
            hit = self.bridge.hit(conversation, turn, UUID(key))
            # validate returns the current hash-verified index chunk, never client/ask text.
            chunk = self.bridge.answers.engine.validate(hit.reference, task.evidence)
            doc = self.store.document(str(hit.reference.document_id))
            items.append(
                BundleItem(
                    reference=hit.reference,
                    source_sha256=doc["source_sha256"],
                    sources=chunk.sources,
                    quote=chunk.text,
                    context=chunk.context,
                    section=chunk.section,
                )
            )
        if evidence_bytes(items) > 24000:
            raise KnowledgeError("EVIDENCE_LIMIT")
        result = EvidenceBundle(
            id=record["id"],
            created_at=record["created_at"],
            conversation_id=conversation,
            turn_id=turn,
            ask_id=ask,
            snapshot=snapshot,
            items=tuple(items),
            selection_audit={
                "selected_chunk_ids": record["chunk_ids"],
                "count": len(items),
                "version": record.get("selection_version", "explicit-citations.v1"),
            },
            sha256="",
        )
        digest = canonical_hash(
            result.model_dump(mode="json", exclude={"sha256"}, exclude_none=True)
        )
        return result.model_copy(update={"sha256": digest})

    @staticmethod
    def _anchors(bundle: EvidenceBundle) -> list[dict[str, Any]]:
        return [
            {
                "reference": item.reference.model_dump(mode="json"),
                "source_sha256": item.source_sha256,
                "sources": [s.model_dump(mode="json", exclude={"text"}) for s in item.sources],
            }
            for item in bundle.items
        ]

    def create(self, conversation: UUID, request: BundleCreate) -> EvidenceBundle:
        return self._create(conversation, request, uuid4(), "explicit-citations.v1")

    def create_for_workflow(self, conversation: UUID, turn: UUID, ask: UUID) -> EvidenceBundle:
        """Use only citations that the completed Ask actually validated."""
        version = "turn-workflow-citations.v1"
        identity = uuid5(ask, version)
        with self._publication() as db:
            if db.execute(
                "SELECT 1 FROM evidence_bundles WHERE id=?", (str(identity),),
            ).fetchone():
                saved = self.get(conversation, identity)
                if saved.turn_id != turn or saved.ask_id != ask:
                    raise KnowledgeError("EVIDENCE_INVALID")
                return saved
            task = self._task(conversation, turn, ask)
            first_by_document: dict[UUID, UUID] = {}
            for citation in task.citations:
                first_by_document.setdefault(citation.document_id, citation.chunk_id)
            ordered = tuple(dict.fromkeys((
                *first_by_document.values(), *(item.chunk_id for item in task.citations),
            )))[:6]
            for count in range(len(ordered), 0, -1):
                try:
                    return self._create(
                        conversation,
                        BundleCreate(turn_id=turn, ask_id=ask, chunk_ids=ordered[:count]),
                        identity, version,
                    )
                except KnowledgeError as error:
                    if error.code != "EVIDENCE_LIMIT":
                        raise
            raise KnowledgeError("EVIDENCE_LIMIT")

    def _create(
        self, conversation: UUID, request: BundleCreate, identity: UUID, version: str,
    ) -> EvidenceBundle:
        if len(set(request.chunk_ids)) != len(request.chunk_ids):
            raise KnowledgeError("EVIDENCE_INVALID")
        record: dict[str, Any] = {
            "id": str(identity),
            "created_at": _now(),
            "conversation_id": str(conversation),
            "turn_id": str(request.turn_id),
            "ask_id": str(request.ask_id),
            "chunk_ids": [str(k) for k in request.chunk_ids],
            "selection_version": version,
        }
        # Match AnswerService lock order; nested calls reuse BEGIN IMMEDIATE.
        with self._publication() as db:
            bundle = self._payload(record)
            record.update(
                sha256=bundle.sha256, anchors=self._anchors(bundle), snapshot=bundle.snapshot
            )
            if self._payload(record) != bundle:
                raise KnowledgeError("EVIDENCE_STALE")
            db.execute(
                "INSERT INTO evidence_bundles VALUES(?,?)", (record["id"], canonical_json(record))
            )
            return bundle

    def get(self, conversation: UUID, identity: UUID) -> EvidenceBundle:
        self.authorize(conversation)
        with self._publication() as db:
            row = db.execute(
                "SELECT record FROM evidence_bundles WHERE id=?", (str(identity),)
            ).fetchone()
            if row is None:
                raise KnowledgeError("EVIDENCE_NOT_FOUND")
            record = json.loads(row[0])
            if record["conversation_id"] != str(conversation):
                raise KnowledgeError("EVIDENCE_NOT_FOUND")
            bundle = self._payload(record)
            if (
                bundle.sha256 != record["sha256"]
                or self._anchors(bundle) != record["anchors"]
                or bundle.snapshot != record["snapshot"]
            ):
                raise KnowledgeError("EVIDENCE_STALE")
            # Disk changes aren't serialized by SQLite; revalidate immediately before publication.
            self._task(conversation, bundle.turn_id, bundle.ask_id)
            return bundle

    def note_source(self, document: str, payload: SourceNoteCreate) -> dict[str, Any]:
        self.authorize(payload.conversation_id)
        content: dict[str, Any] = {}
        documents: set[str] = set()
        if payload.bundle_id is not None:
            bundle = self.get(payload.conversation_id, payload.bundle_id)
            selected = [
                i
                for i in bundle.items
                if payload.chunk_id is None or i.reference.chunk_id == payload.chunk_id
            ]
            if not selected:
                raise KnowledgeError("EVIDENCE_INVALID")
            if document not in {str(i.reference.document_id) for i in selected}:
                raise KnowledgeError("EVIDENCE_INVALID")
            documents.update(str(i.reference.document_id) for i in selected)
            if payload.kind == "source_comment":
                content["items"] = [i.model_dump(mode="json") for i in selected]
            else:
                content["bundle"] = bundle.model_dump(mode="json")
        if payload.chunk_id is not None and payload.bundle_id is None:
            raise KnowledgeError("EVIDENCE_INVALID")
        if payload.ask_id is not None and payload.turn_id is not None:
            task = self._task(payload.conversation_id, payload.turn_id, payload.ask_id)
            documents.update(str(r.document_id) for r in task.citations)
            content["answer"] = task.answer
        elif payload.ask_id is not None or payload.turn_id is not None:
            raise KnowledgeError("EVIDENCE_INVALID")
        if payload.kind == "source_comment" and (
            payload.bundle_id is None
            or payload.chunk_id is None
            or payload.ask_id is not None
            or payload.run_id is not None
        ):
            raise KnowledgeError("EVIDENCE_INVALID")
        if document not in documents:
            raise KnowledgeError("EVIDENCE_INVALID")
        if payload.run_id is not None:
            turn = self.bridge.store.find_run_turn(payload.run_id)
            if turn is None or turn.conversation_id != payload.conversation_id:
                raise KnowledgeError("EVIDENCE_INVALID")
            if self.verify_run is None:
                raise KnowledgeError("EVIDENCE_STALE")
            self.verify_run(payload.run_id)
            content["run_id"] = str(payload.run_id)
        return content
