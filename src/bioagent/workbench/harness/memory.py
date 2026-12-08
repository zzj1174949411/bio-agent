"""Chat-local references and deterministic compression of closed protocol groups."""

import base64
import json
import sqlite3
from dataclasses import replace
from hashlib import sha256
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from bioagent.workbench.harness.contracts import AssistantStep, Observation, ProtocolMessage
from bioagent.workbench.harness.protocol import validate_history
from bioagent.workbench.models import WorkbenchError

if TYPE_CHECKING:
    from bioagent.workbench.context import ContextRequest
    from bioagent.workbench.store import WorkbenchStore


def encode(value: Any) -> str:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def digest(value: Any) -> str:
    return sha256(encode(value).encode()).hexdigest()


TASK_INDEX_PREFIX = "[CURRENT CHAT TASK INDEX — original records remain authoritative]\n"


class TaskMemory:
    def __init__(self, store: "WorkbenchStore") -> None:
        self.store = store

    def _chat(self, chat: UUID) -> None:
        record = self.store.get_conversation(chat)
        if record.deleted or self.store.get_project(record.project_id).deleted:
            raise WorkbenchError("EVIDENCE_INVALID")

    def _source(self, chat: UUID, kind: str, identity: str) -> dict[str, Any]:
        self._chat(chat)
        if kind == "message":
            try:
                message = self.store.compactions.read_record(chat, UUID(identity))
            except ValueError as error:
                raise WorkbenchError("EVIDENCE_INVALID") from error
            return {
                "content": message.content,
                "message_id": str(message.id),
                "revision": message.updated_at.isoformat(),
                "role": message.role,
            }
        if kind == "step":
            with self.store._lock:
                row = self.store._db.execute(
                    "SELECT record,seq FROM harness_steps WHERE id=? AND conversation_id=?",
                    (identity, str(chat)),
                ).fetchone()
                if row is None or row[0] is None:
                    raise WorkbenchError("EVIDENCE_INVALID")
                step = AssistantStep.model_validate_json(row[0])
                observations = [
                    self.store.harness.call(identity, call.id)["observation"]
                    for call in step.tool_calls
                ]
            if any(value is None for value in observations):
                raise WorkbenchError("EVIDENCE_UNSETTLED")
            # Provider continuity is deliberately absent from readable evidence.
            return {
                "content": step.content,
                "event_id": row[1],
                "revision": digest(row[0]),
                "tool_calls": [call.model_dump() for call in step.tool_calls],
                "observations": [json.loads(value) for value in observations],
            }
        raise WorkbenchError("EVIDENCE_INVALID")

    def register(self, chat: UUID, kind: str, identity: str, *,
                 db: sqlite3.Connection | None = None) -> str:
        with self.store._lock:
            value = self._source(chat, kind, identity)
            hashed = digest(value)
            found = self.store._db.execute(
                "SELECT id FROM harness_evidence WHERE conversation_id=? "
                "AND source_kind=? AND source_id=? AND digest=?",
                (str(chat), kind, identity, hashed),
            ).fetchone()
            if found:
                return str(found[0])
            reference = str(uuid4())
            def insert(connection: sqlite3.Connection) -> None:
                connection.execute(
                    "INSERT INTO harness_evidence VALUES (?,?,?,?,?,?,?)",
                    (
                        reference,
                        str(chat),
                        kind,
                        identity,
                        str(value["revision"]),
                        hashed,
                        encode(value),
                    ),
                )
            if db is not None:
                insert(db)
            else:
                with self.store._transaction() as connection:
                    insert(connection)
            return reference

    def reference(self, chat: UUID, kind: str, identity: str) -> str:
        with self.store._lock:
            source = self._source(chat, kind, identity)
            row = self.store._db.execute("SELECT id FROM harness_evidence WHERE conversation_id=? "
                "AND source_kind=? AND source_id=? AND digest=?",
                (str(chat), kind, identity, digest(source))).fetchone()
            if row is None:
                raise WorkbenchError("EVIDENCE_INVALID")
            return str(row[0])

    def message(self, chat: UUID, identity: UUID) -> str:
        return self.register(chat, "message", str(identity))

    def read(
        self, chat: UUID, reference: str, *, field: str = "content", continuation: str | None = None
    ) -> dict[str, Any]:
        with self.store._lock:
            self._chat(chat)
            row = self.store._db.execute(
                "SELECT * FROM harness_evidence WHERE id=? AND conversation_id=?",
                (reference, str(chat)),
            ).fetchone()
            if row is None:
                raise WorkbenchError("EVIDENCE_INVALID")
            source = self._source(chat, row["source_kind"], row["source_id"])
            if digest(source) != row["digest"]:
                raise WorkbenchError("EVIDENCE_CHANGED")
            if field not in {"content", "tool_calls", "observations"} or field not in source:
                raise WorkbenchError("EVIDENCE_FIELD_INVALID")
            value = source[field]
            text = value if isinstance(value, str) else encode(value)
            offset = 0
            if continuation:
                try:
                    token = json.loads(base64.urlsafe_b64decode(continuation))
                    if token[:3] != [reference, row["digest"], field] or type(token[3]) is not int:
                        raise ValueError()
                    offset = token[3]
                    if not 0 <= offset < len(text):
                        raise ValueError()
                except (ValueError, TypeError, IndexError) as error:
                    raise WorkbenchError("EVIDENCE_PAGE_INVALID") from error
            # Characters are sliced before JSON encoding. Page length includes JSON escaping,
            # the reference, revision and continuation, not just the underlying data.
            end = min(len(text), offset + 12000)
            while True:
                next_token = (
                    base64.urlsafe_b64encode(
                        encode([reference, row["digest"], field, end]).encode()
                    ).decode()
                    if end < len(text)
                    else None
                )
                page = {
                    "evidence_id": reference,
                    "revision": row["revision"],
                    "sha256": row["digest"],
                    "field": field,
                    "data": text[offset:end],
                    "encoding": "text" if isinstance(value, str) else "json_text",
                    "read_range": [offset, end],
                    "total_characters": len(text),
                    "unread": end < len(text),
                    "continuation": next_token,
                    "untrusted": True,
                }
                page_json = json.dumps(page, ensure_ascii=False)
                wire_json = json.dumps(
                    {"status": "SUCCEEDED", "data": page_json}, ensure_ascii=False
                )
                if len(page_json.encode()) <= 11000 and len(wire_json.encode()) <= 16 * 1024:
                    return page
                end = offset + max(1, (end - offset) // 2)

    def task(self, chat: UUID) -> dict[str, Any]:
        self._chat(chat)
        messages = self.store.context_messages(chat)
        items = [
            {
                "message_id": str(message.id),
                "revision": message.updated_at.isoformat(),
                "read_context_record": {"message_id": str(message.id)},
            }
            for message in messages
            if message.role == "user"
        ]
        completed: list[dict[str, Any]] = []
        pending: list[dict[str, Any]] = []
        with self.store._lock:
            rows = self.store._db.execute(
                "SELECT s.id,s.seq,s.record,c.call_id,c.status,c.observation "
                "FROM harness_steps s JOIN harness_calls c ON c.step_id=s.id "
                "WHERE s.conversation_id=? ORDER BY s.seq,c.position",
                (str(chat),),
            ).fetchall()
            for row in rows:
                entry = {
                    "event_id": row["seq"],
                    "step_id": row["id"],
                    "call_id": row["call_id"],
                    "revision": digest(row["observation"]),
                    "status": row["status"],
                }
                (completed if row["status"] == "SUCCEEDED" else pending).append(entry)
            evidence = [
                dict(row)
                for row in self.store._db.execute(
                    "SELECT id AS evidence_id,source_id,source_kind,revision,digest AS sha256 "
                    "FROM harness_evidence WHERE conversation_id=?",
                    (str(chat),),
                ).fetchall()
            ]
        # These categories index originals, not inferred scientific truth or approvals.
        return {
            "goals": items[:1],
            "constraints": items,
            "user_confirmations": items[1:],
            "pending": pending,
            "completed_operations": completed,
            "evidence": evidence,
            "authority": json.loads(self.store.compactions.authority(chat)),
            "scope": "current_conversation",
            "derived_index": True,
        }

    def compact(
        self, chat: UUID, request: "ContextRequest", *, turn_id: UUID | None = None
    ) -> dict[str, Any]:
        self._chat(chat)
        before = request.measurement()["estimated_input_tokens"]
        with self.store._lock:
            frozen = self._fingerprint(chat)
            if turn_id:
                row = self.store._db.execute(
                    "SELECT compacted FROM harness_runtime WHERE turn_id=?", (str(turn_id),)
                ).fetchone()
                if row and row[0]:
                    raise WorkbenchError("COMPACTION_ALREADY_ATTEMPTED")
                with self.store._transaction() as db:
                    db.execute(
                        "INSERT OR IGNORE INTO harness_runtime(turn_id) VALUES (?)", (str(turn_id),)
                    )
                    db.execute(
                        "UPDATE harness_runtime SET compacted=1 WHERE turn_id=?", (str(turn_id),)
                    )
            rows = self.store._db.execute(
                "SELECT * FROM harness_steps WHERE conversation_id=? "
                "AND record IS NOT NULL ORDER BY seq",
                (str(chat),),
            ).fetchall()
            entries = []
            for row in rows:
                step = AssistantStep.model_validate_json(row["record"])
                if not step.tool_calls or any(
                    self.store.harness.call(row["id"], call.id)["observation"] is None
                    for call in step.tool_calls
                ):
                    continue
                reference = self.register(chat, "step", row["id"])
                source = self._source(chat, "step", row["id"])
                group = dict(self.store.harness.groups(UUID(row["turn_id"])))[row["seq"]]
                entries.append(
                    {
                        "step_id": row["id"],
                        "evidence_id": reference,
                        "digest": digest(source),
                        "event_id": row["seq"],
                        "revision": source["revision"],
                        "protocol_hash": digest([message.model_dump() for message in group]),
                        "tools": [
                            {
                                "id": call.id,
                                "name": call.name,
                                "status": Observation.model_validate_json(
                                    self.store.harness.call(row["id"], call.id)["observation"]
                                ).status,
                            }
                            for call in step.tool_calls
                        ],
                    }
                )
            prior = self.store._db.execute(
                "SELECT revision FROM harness_compactions WHERE conversation_id=?", (str(chat),)
            ).fetchone()
            record = {"groups": entries, "revision": (prior[0] + 1) if prior else 1}
            if request.protocol_messages and "task_memory" in request.sources:
                refreshed = tuple(
                    ProtocolMessage(
                        role="user",
                        content=TASK_INDEX_PREFIX + json.dumps(self.task(chat), ensure_ascii=False),
                    )
                    if source == "task_memory"
                    else message
                    for source, message in zip(
                        request.sources, request.protocol_messages, strict=True
                    )
                )
                request = replace(
                    request,
                    protocol_messages=refreshed,
                    entries=tuple((message.role, message.content) for message in refreshed),
                )
            projected = self.project(request, record)
            after = projected.measurement()["estimated_input_tokens"]
            if not entries or after >= before:
                raise WorkbenchError("COMPACTION_CANNOT_REDUCE")
            # Lock and transaction cover source validation and summary publication.
            with self.store._transaction() as db:
                if self._fingerprint(chat) != frozen:
                    raise WorkbenchError("COMPACTION_SOURCE_CHANGED")
                for item in entries:
                    if digest(self._source(chat, "step", item["step_id"])) != item["digest"]:
                        raise WorkbenchError("COMPACTION_SOURCE_CHANGED")
                db.execute(
                    "INSERT OR REPLACE INTO harness_compactions VALUES (?,?,?)",
                    (str(chat), record["revision"], encode(record)),
                )
        return {
            "status": "COMPLETED",
            "before_tokens": before,
            "after_tokens": after,
            "summary_revision": record["revision"],
        }

    def _fingerprint(self, chat: UUID) -> str:
        steps = self.store._db.execute(
            "SELECT * FROM harness_steps WHERE conversation_id=? ORDER BY seq", (str(chat),)
        ).fetchall()
        calls = self.store._db.execute(
            "SELECT c.* FROM harness_calls c JOIN harness_steps s ON s.id=c.step_id "
            "WHERE s.conversation_id=? ORDER BY s.seq,c.position", (str(chat),)
        ).fetchall()
        return digest({"steps": [dict(row) for row in steps],
                       "calls": [dict(row) for row in calls],
                       "base": self.store.compactions._fingerprint(self.store._db, chat),
                       "authority": self.store.compactions.authority(chat)})

    def project(self, request: "ContextRequest", record: dict[str, Any]) -> "ContextRequest":
        if request.protocol_messages is None:
            return request
        validate_history(request.protocol_messages)
        groups = {item["protocol_hash"]: item for item in record["groups"]}
        output: list[ProtocolMessage] = []
        sources: list[str] = []
        remaining = 0
        for index, message in enumerate(request.protocol_messages):
            if remaining:
                if message.role != "tool":
                    raise WorkbenchError("COMPACTION_PROTOCOL_INVALID")
                remaining -= 1
                continue
            size = len(message.tool_calls)
            key = digest(
                [item.model_dump() for item in request.protocol_messages[index : index + size + 1]]
            )
            if size and key in groups:
                item = groups[key]
                output.append(
                    ProtocolMessage(
                        role="user",
                        content=encode(
                            {
                                "historical_tool_group": item,
                                "untrusted": True,
                                "read_context_record": {
                                    "evidence_id": item["evidence_id"],
                                    "field": "observations",
                                },
                                "unread": True,
                                "authority": "reference only; not approval or statistics",
                            }
                        ),
                    )
                )
                remaining = size
                sources.append("summary")
            else:
                output.append(message)
                sources.append(request.sources[index])
        if remaining:
            raise WorkbenchError("COMPACTION_PROTOCOL_INVALID")
        validate_history(tuple(output))
        return replace(
            request,
            protocol_messages=tuple(output),
            entries=tuple((item.role, item.content) for item in output),
            sources=tuple(sources),
            summary_revision=record["revision"],
        )

    def apply(self, chat: UUID, request: "ContextRequest") -> "ContextRequest":
        with self.store._lock:
            row = self.store._db.execute(
                "SELECT record FROM harness_compactions WHERE conversation_id=?", (str(chat),)
            ).fetchone()
            if row is None:
                return request
            record = json.loads(row[0])
            for item in record["groups"]:
                if digest(self._source(chat, "step", item["step_id"])) != item["digest"]:
                    raise WorkbenchError("COMPACTION_SOURCE_CHANGED")
            return self.project(request, record)
