"""Harness records share the workbench connection, ownership and transactions."""

import json
import sqlite3
from hashlib import sha256
from typing import TYPE_CHECKING, Any
from uuid import UUID, uuid4

from bioagent.workbench.harness.contracts import AssistantStep, Observation, ProtocolMessage
from bioagent.workbench.models import Turn, TurnStatus, WorkbenchError

if TYPE_CHECKING:
    from bioagent.workbench.store import WorkbenchStore


class HarnessStore:
    def __init__(self, store: "WorkbenchStore") -> None:
        self.store = store

    def reserve_request(self, turn_id: UUID, snapshot: dict[str, Any]) -> str:
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            self._running(turn)
            count = db.execute("SELECT count(*) FROM harness_attempts WHERE turn_id=?",
                               (str(turn_id),)).fetchone()[0]
            if count >= 12:
                raise WorkbenchError("MODEL_REQUEST_BUDGET_EXCEEDED")
            identity = str(uuid4())
            event = self.store._insert_event(db, turn.conversation_id, turn.id, "action.started",
                                            {"stage": "model", "step_id": identity})
            db.execute("INSERT INTO harness_steps VALUES (?,?,?,?,?,NULL)", (
                identity, str(turn_id), str(turn.conversation_id), event.seq, "REQUESTED"))
            db.execute("INSERT INTO harness_attempts VALUES (?,?,?)", (
                identity, str(turn_id), json.dumps(snapshot, ensure_ascii=False, allow_nan=False)))
            return identity

    @staticmethod
    def _running(turn: Turn) -> None:
        if turn.status != TurnStatus.RUNNING or turn.cancel_requested:
            raise WorkbenchError("HARNESS_TURN_NOT_RUNNING")

    def settle_step(self, step_id: str, step: AssistantStep) -> None:
        with self.store._transaction() as db:
            row = db.execute("SELECT * FROM harness_steps WHERE id=?", (step_id,)).fetchone()
            if row is None or row["status"] != "REQUESTED":
                raise WorkbenchError("MODEL_STEP_ALREADY_SETTLED")
            turn = self.store.get_turn(row["turn_id"])
            self._running(turn)
            db.execute("UPDATE harness_steps SET status='SETTLED',record=? WHERE id=?",
                       (step.model_dump_json(), step_id))
            for index, call in enumerate(step.tool_calls):
                db.execute("INSERT INTO harness_calls VALUES (?,?,?,?,?,?,NULL)", (
                    step_id, call.id, index, "PENDING", json.dumps({
                        "call": call.model_dump(), "arguments_hash": sha256(
                            call.arguments_json.encode()).hexdigest(),
                        "capability_revision": None}),
                    step.actions_json[index]))
            self.store._insert_event(db, turn.conversation_id, turn.id, "action.completed",
                                     {"stage": "model", "step_id": step_id,
                                      "tool_count": len(step.tool_calls)})

    def call(self, step_id: str, call_id: str) -> dict[str, Any]:
        with self.store._lock:
            row = self.store._db.execute(
                "SELECT * FROM harness_calls WHERE step_id=? AND call_id=?",
                (step_id, call_id)).fetchone()
            if row is None:
                raise WorkbenchError("TOOL_CALL_NOT_FOUND")
            return dict(row)

    def start_call(
        self, step_id: str, call_id: str, *, capability_revision: str | None = None,
    ) -> None:
        with self.store._transaction() as db:
            call = self.call(step_id, call_id)
            row = db.execute("SELECT turn_id FROM harness_steps WHERE id=?",
                             (step_id,)).fetchone()
            turn = self.store.get_turn(row[0])
            self._running(turn)
            if call["status"] not in {"PENDING", "WAITING"}:
                raise WorkbenchError("TOOL_ALREADY_STARTED")
            if call["status"] == "PENDING":
                if turn.action_count >= 8:
                    raise WorkbenchError("TURN_BUDGET_EXCEEDED")
                changed = turn.model_copy(update={"action_count": turn.action_count + 1})
                db.execute("UPDATE turns SET record=? WHERE id=?",
                           (changed.model_dump_json(), str(turn.id)))
            db.execute("UPDATE harness_calls SET status='STARTED' WHERE step_id=? AND call_id=?",
                       (step_id, call_id))
            metadata = json.loads(call["call_record"])
            metadata["capability_revision"] = capability_revision
            db.execute("UPDATE harness_calls SET call_record=? WHERE step_id=? AND call_id=?",
                       (json.dumps(metadata), step_id, call_id))
            self.store._insert_event(db, turn.conversation_id, turn.id, "action.started",
                                     {"stage": "tool", "step_id": step_id, "call_id": call_id})

    def wait_call(self, step_id: str, call_id: str) -> None:
        with self.store._transaction() as db:
            db.execute("UPDATE harness_calls SET status='WAITING' WHERE step_id=? AND call_id=? "
                       "AND status='STARTED'", (step_id, call_id))

    def observe(self, step_id: str, call_id: str, observation: Observation) -> None:
        with self.store._transaction() as db:
            row = db.execute("SELECT turn_id FROM harness_steps WHERE id=?",
                             (step_id,)).fetchone()
            turn = self.store.get_turn(row[0])
            if turn.cancel_requested or turn.status in {TurnStatus.CANCELLED, TurnStatus.FAILED}:
                raise WorkbenchError("HARNESS_TURN_NOT_RUNNING")
            if self.call(step_id, call_id)["observation"] is not None:
                raise WorkbenchError("TOOL_ALREADY_SETTLED")
            db.execute("UPDATE harness_calls SET status=?,observation=? "
                       "WHERE step_id=? AND call_id=?", (
                           observation.status, observation.model_dump_json(), step_id, call_id))
            self.store._insert_event(db, turn.conversation_id, turn.id, "action.completed",
                                     {"stage": "tool", "step_id": step_id, "call_id": call_id,
                                      "status": observation.status})

    def pending_step(self, turn_id: UUID) -> tuple[str, AssistantStep] | None:
        with self.store._lock:
            row = self.store._db.execute(
                "SELECT s.id,s.record FROM harness_steps s WHERE s.turn_id=? AND s.record "
                "IS NOT NULL AND EXISTS (SELECT 1 FROM harness_calls c WHERE c.step_id=s.id "
                "AND c.observation IS NULL) ORDER BY s.seq LIMIT 1", (str(turn_id),)).fetchone()
            return (row[0], AssistantStep.model_validate_json(row[1])) if row else None

    def history(self, turn_id: UUID) -> tuple[ProtocolMessage, ...]:
        return tuple(message for _, group in self.groups(turn_id) for message in group)

    def groups(self, turn_id: UUID) -> tuple[tuple[int, tuple[ProtocolMessage, ...]], ...]:
        groups: list[tuple[int, tuple[ProtocolMessage, ...]]] = []
        with self.store._lock:
            rows = self.store._db.execute(
                "SELECT * FROM harness_steps WHERE turn_id=? AND record IS NOT NULL ORDER BY seq",
                (str(turn_id),)).fetchall()
            for row in rows:
                messages: list[ProtocolMessage] = []
                step = AssistantStep.model_validate_json(row["record"])
                messages.append(ProtocolMessage(role="assistant", content=step.content,
                    tool_calls=step.tool_calls, provider_state_json=step.provider_state_json))
                for call in step.tool_calls:
                    saved = self.call(row["id"], call.id)
                    if saved["observation"] is not None:
                        obs = Observation.model_validate_json(saved["observation"])
                        messages.append(ProtocolMessage(role="tool", tool_call_id=call.id,
                            content=json.dumps({"status": obs.status, "data": obs.content},
                                               ensure_ascii=False)))
                groups.append((row["seq"], tuple(messages)))
        return tuple(groups)

    def close_pending(self, turn_id: UUID) -> None:
        with self.store._transaction() as db:
            self._close_pending(db, self.store.get_turn(turn_id))

    def _close_pending(self, db: sqlite3.Connection, turn: Turn) -> None:
        rows = db.execute(
            "SELECT c.* FROM harness_calls c JOIN harness_steps s ON s.id=c.step_id "
            "WHERE s.turn_id=? AND c.observation IS NULL", (str(turn.id),)).fetchall()
        for row in rows:
            from typing import Literal

            status: Literal["OUTCOME_UNKNOWN", "NOT_STARTED"] = (
                "OUTCOME_UNKNOWN" if row["status"] == "STARTED" else "NOT_STARTED")
            observation = Observation(status=status, content=(
                "Tool outcome was not recorded; do not assume success or repeat a write."
                if status == "OUTCOME_UNKNOWN" else "Tool was not dispatched."))
            db.execute("UPDATE harness_calls SET status=?,observation=? "
                       "WHERE step_id=? AND call_id=? AND observation IS NULL", (
                           status, observation.model_dump_json(), row["step_id"], row["call_id"]))
            self.store._insert_event(db, turn.conversation_id, turn.id, "action.failed",
                {"stage": "tool", "step_id": row["step_id"], "call_id": row["call_id"],
                 "status": status})
        db.execute("UPDATE harness_steps SET status='FAILED' "
                   "WHERE turn_id=? AND status='REQUESTED'",
                   (str(turn.id),))
