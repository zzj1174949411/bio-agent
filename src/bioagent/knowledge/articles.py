"""Transactional article catalog; no parser, model or network dependencies."""

from __future__ import annotations

import json
from contextlib import nullcontext
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from bioagent.knowledge.article_models import (
    ArticleMetadata,
    ArticlePage,
    ArticleRecord,
    MetadataUpdate,
    NoteCreate,
    NotePage,
    NoteRecord,
    NoteUpdate,
    ReadingStatus,
)
from bioagent.knowledge.evidence_models import SourceNoteCreate
from bioagent.knowledge.store import KnowledgeError, KnowledgeStore, _now, identifier

if TYPE_CHECKING:
    from bioagent.knowledge.evidence import EvidenceService


class ArticleStore:
    def __init__(self, store: KnowledgeStore, evidence: EvidenceService | None = None):
        self.evidence = evidence
        self.store = store
        with store._db() as db:
            # Execute individually: executescript would commit an enclosing transaction.
            db.execute("""CREATE TABLE IF NOT EXISTS article_metadata (
                document_id TEXT PRIMARY KEY, payload TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS article_notes (
                id TEXT PRIMARY KEY, document_id TEXT NOT NULL, base_id TEXT NOT NULL,
                kind TEXT NOT NULL, body TEXT NOT NULL, revision INTEGER NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL, source_reference_json TEXT)""")

    def metadata(self, document_id: str) -> ArticleMetadata:
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.store._db() as db,
        ):
            self.store.document(document_id)
            row = db.execute(
                "SELECT payload FROM article_metadata WHERE document_id=?", (document_id,)
            ).fetchone()
            return ArticleMetadata.model_validate_json(row[0]) if row else ArticleMetadata()

    def update_metadata(self, document_id: str, update: MetadataUpdate) -> ArticleMetadata:
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.store._db() as db,
        ):
            current = self.metadata(document_id)
            if current.revision != update.expected_revision:
                raise KnowledgeError("REVISION_CONFLICT")
            result = ArticleMetadata(
                **update.model_dump(exclude={"expected_revision"}),
                revision=current.revision + 1,
                updated_at=_now(),
            )
            db.execute(
                "INSERT INTO article_metadata VALUES(?,?) ON CONFLICT(document_id) "
                "DO UPDATE SET payload=excluded.payload",
                (document_id, result.model_dump_json()),
            )
            return result

    @staticmethod
    def _page(limit: int, offset: int) -> None:
        if type(limit) is not int or type(offset) is not int or not 1 <= limit <= 100 or offset < 0:
            raise KnowledgeError("REQUEST_INVALID")

    def list_articles(
        self,
        base_id: str,
        *,
        text: str = "",
        tags: tuple[str, ...] = (),
        reading_status: ReadingStatus | None = None,
        favorite: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> ArticlePage:
        self._page(limit, offset)
        if (
            len(text) > 1000
            or len(tags) > 32
            or any(not t.strip() or len(t.strip()) > 64 for t in tags)
        ):
            raise KnowledgeError("REQUEST_INVALID")
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.store._db() as db,
        ):
            self.store.base(base_id)
            db.create_function("casefold", 1, lambda value: (value or "").casefold())
            params = {
                "base": base_id,
                "text": text.strip().casefold(),
                "tags": json.dumps(sorted({t.strip().casefold() for t in tags})),
                "status": reading_status,
                "favorite": favorite,
                "limit": limit,
                "offset": offset,
            }
            # Fixed SQL and bound values: literal substring search, including % and _.
            scope = """
                FROM documents d LEFT JOIN article_metadata m ON m.document_id=d.id
                WHERE d.base_id=:base AND d.deleted=0
                AND (instr(casefold(d.filename),:text)>0
                    OR instr(casefold(json_extract(m.payload,'$.title')),:text)>0
                    OR instr(casefold(json_extract(m.payload,'$.doi')),:text)>0
                    OR EXISTS (SELECT 1 FROM json_each(m.payload,'$.authors') a
                               WHERE instr(casefold(a.value),:text)>0))
                AND NOT EXISTS (SELECT 1 FROM json_each(:tags) required
                    WHERE NOT EXISTS (SELECT 1 FROM json_each(m.payload,'$.tags') tag
                                      WHERE casefold(tag.value)=required.value))
                AND (:status IS NULL OR
                     coalesce(json_extract(m.payload,'$.reading_status'),'unread')=:status)
                AND (:favorite IS NULL OR
                     coalesce(json_extract(m.payload,'$.favorite'),0)=:favorite)
            """
            total = db.execute("SELECT count(*) " + scope, params).fetchone()[0]
            rows = db.execute(
                """
                SELECT d.id,d.base_id,d.filename,d.created_at,m.payload,
                    (SELECT count(*)>1 FROM documents dd JOIN article_metadata mm
                         ON mm.document_id=dd.id
                     WHERE dd.base_id=d.base_id AND dd.deleted=0
                         AND json_extract(mm.payload,'$.doi') IS NOT NULL
                         AND json_extract(mm.payload,'$.doi')=json_extract(m.payload,'$.doi'))
                     AS duplicate_doi
                """
                + scope
                + " ORDER BY d.created_at DESC,d.id DESC LIMIT :limit OFFSET :offset",
                params,
            ).fetchall()
            items = []
            for row in rows:
                record = dict(row)
                payload = record.pop("payload")
                metadata = (
                    ArticleMetadata.model_validate_json(payload) if payload else ArticleMetadata()
                )
                items.append(ArticleRecord(**record, metadata=metadata))
            return ArticlePage(items=items, total=total, limit=limit, offset=offset)

    def list_notes(self, document_id: str, *, limit: int = 50, offset: int = 0) -> NotePage:
        self._page(limit, offset)
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.evidence._publication() if self.evidence else self.store._db() as db,
        ):
            self.store.document(document_id)
            total = db.execute(
                "SELECT count(*) FROM article_notes WHERE document_id=?", (document_id,)
            ).fetchone()[0]
            rows = db.execute(
                "SELECT * FROM article_notes WHERE document_id=? ORDER BY created_at DESC,id DESC"
                " LIMIT ? OFFSET ?",
                (document_id, limit, offset),
            ).fetchall()
            return NotePage(
                items=[self._note(dict(row)) for row in rows],
                total=total,
                limit=limit,
                offset=offset,
            )

    def _note(self, row: dict[str, Any]) -> NoteRecord:
        reference = row.pop("source_reference_json", None)
        if reference:
            payload = SourceNoteCreate.model_validate({**json.loads(reference), "body": ""})
            row["source_reference"] = payload.model_dump(
                mode="json", exclude={"body", "kind"}, exclude_none=True
            )
            row["source_status"] = "stale"
            if self.evidence:
                try:
                    row["source_content"] = self.evidence.note_source(row["document_id"], payload)
                    row["source_status"] = "valid"
                except (KnowledgeError, ValueError):
                    pass
        return NoteRecord(**row)

    def create_note(self, document_id: str, payload: NoteCreate | SourceNoteCreate) -> NoteRecord:
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.evidence._publication() if self.evidence else self.store._db() as db,
        ):
            doc = self.store.document(document_id)
            reference = None
            if isinstance(payload, SourceNoteCreate):
                if self.evidence is None:
                    raise KnowledgeError("EVIDENCE_INVALID")
                self.evidence.note_source(document_id, payload)
                reference = payload.model_dump_json(exclude={"body"}, exclude_none=True)
                # Private user text is stored only in body; reference keeps no source text.
            now, key = _now(), str(uuid4())
            db.execute(
                "INSERT INTO article_notes VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    key,
                    document_id,
                    doc["base_id"],
                    payload.kind,
                    payload.body,
                    1,
                    now,
                    now,
                    reference,
                ),
            )
            return self._note(
                dict(db.execute("SELECT * FROM article_notes WHERE id=?", (key,)).fetchone())
            )

    def _current_note(self, document_id: str, note_id: str, revision: int) -> NoteRecord:
        self.store.document(document_id)
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.evidence._publication() if self.evidence else self.store._db() as db,
        ):
            row = db.execute(
                "SELECT * FROM article_notes WHERE id=? AND document_id=?",
                (identifier(note_id), document_id),
            ).fetchone()
            if row is None:
                raise KnowledgeError("NOTE_NOT_FOUND")
            note = self._note(dict(row))
            if note.revision != revision:
                raise KnowledgeError("REVISION_CONFLICT")
            return note

    def update_note(self, document_id: str, note_id: str, payload: NoteUpdate) -> NoteRecord:
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.evidence._publication() if self.evidence else self.store._db() as db,
        ):
            note = self._current_note(document_id, note_id, payload.expected_revision)
            result = note.model_copy(
                update={"body": payload.body, "revision": note.revision + 1, "updated_at": _now()}
            )
            db.execute(
                "UPDATE article_notes SET body=?,revision=?,updated_at=? WHERE id=?",
                (result.body, result.revision, result.updated_at, note_id),
            )
            return result

    def delete_note(self, document_id: str, note_id: str, expected_revision: int) -> None:
        with (
            self.evidence.bridge.answers.engine._lock if self.evidence else nullcontext(),
            self.evidence._publication() if self.evidence else self.store._db() as db,
        ):
            self._current_note(document_id, note_id, expected_revision)
            db.execute("DELETE FROM article_notes WHERE id=?", (note_id,))
