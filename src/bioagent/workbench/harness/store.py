"""Harness records share the workbench connection, ownership and transactions."""

import json
import sqlite3
import time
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
        self._activity_started: dict[str, float] = {}

    def reserve_operation(
        self, turn_id: UUID, tool: str, arguments: dict[str, object],
    ) -> tuple[str, str, Observation | None]:
        """Record a trusted command without inventing a model response or request.

        Local operations use the same durable call lifecycle and action budget.
        A NULL step record deliberately keeps them out of native assistant history.
        """
        arguments_json = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
        call_id = "command-" + sha256(f"{turn_id}:{tool}:{arguments_json}".encode()).hexdigest()
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            self._running(turn)
            self.check_time(turn_id)
            previous = db.execute(
                "SELECT c.step_id,c.observation,c.status FROM harness_calls c "
                "JOIN harness_steps s ON s.id=c.step_id WHERE s.turn_id=? AND c.call_id=?",
                (str(turn_id), call_id),
            ).fetchone()
            if previous:
                if previous[2] in {"STARTED", "OUTCOME_UNKNOWN"}:
                    raise WorkbenchError("OUTCOME_UNKNOWN")
                return previous[0], call_id, (
                    Observation.model_validate_json(previous[1]) if previous[1] else None)
            identity = str(uuid4())
            event = self.store._insert_event(db, turn.conversation_id, turn.id, "action.started",
                {"stage": "operation", "tool": tool, "origin": "user_command"})
            db.execute("INSERT INTO harness_steps VALUES (?,?,?,?,?,NULL)", (
                identity, str(turn.id), str(turn.conversation_id), event.seq, "LOCAL_OPERATION"))
            db.execute("INSERT INTO harness_calls VALUES (?,?,?,?,?,?,NULL)", (
                identity, call_id, 0, "PENDING", json.dumps({
                    "call": {"id": call_id, "name": tool, "arguments_json": arguments_json},
                    "arguments_hash": sha256(arguments_json.encode()).hexdigest(),
                    "origin": "user_command", "capability_revision": None,
                }), json.dumps({"kind": tool, **arguments})))
            return identity, call_id, None

    def index_evidence(self, db: sqlite3.Connection | None = None) -> None:
        from bioagent.workbench.harness.memory import TaskMemory

        with self.store._lock:
            rows = self.store._db.execute(
                "SELECT DISTINCT s.id,s.conversation_id FROM harness_steps s "
                "JOIN harness_calls c ON c.step_id=s.id "
                "JOIN conversations chat ON chat.id=s.conversation_id "
                "JOIN projects project ON project.id=chat.project_id "
                "WHERE length(CAST(c.observation AS BLOB))>12000 "
                "AND json_extract(chat.record,'$.deleted')=0 "
                "AND json_extract(project.record,'$.deleted')=0 "
                "AND NOT EXISTS (SELECT 1 FROM harness_calls p WHERE p.step_id=s.id "
                "AND p.observation IS NULL)"
            ).fetchall()
            for row in rows:
                TaskMemory(self.store).register(
                    UUID(row["conversation_id"]), "step", row["id"], db=db
                )

    def reserve_request(
        self, turn_id: UUID, snapshot: dict[str, Any], *, purpose: str = "chat",
        allow_waiting: bool = False,
    ) -> str:
        if purpose not in {"route", "chat", "compact", "plan", "knowledge", "repair"}:
            raise ValueError("MODEL_PURPOSE_INVALID")
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            self._running(turn, allow_waiting=allow_waiting)
            self.check_time(turn_id)
            count = db.execute("SELECT count(*) FROM harness_attempts WHERE turn_id=?",
                               (str(turn_id),)).fetchone()[0]
            if count >= 12:
                raise WorkbenchError("MODEL_REQUEST_BUDGET_EXCEEDED")
            if purpose == "repair" and db.execute(
                "SELECT 1 FROM harness_attempts WHERE turn_id=? AND purpose='repair'",
                (str(turn_id),),
            ).fetchone():
                raise WorkbenchError("REPAIR_ALREADY_RESERVED")
            identity = str(uuid4())
            event = self.store._insert_event(
                db,
                turn.conversation_id,
                turn.id,
                "harness.step.started",
                {"stage": "model", "step_id": identity},
            )
            db.execute("INSERT INTO harness_steps VALUES (?,?,?,?,?,NULL)", (
                identity, str(turn_id), str(turn.conversation_id), event.seq, "REQUESTED"))
            db.execute("INSERT INTO harness_attempts "
                       "(id,turn_id,snapshot,purpose,ordinal) VALUES (?,?,?,?,?)", (
                identity, str(turn_id), json.dumps(snapshot, ensure_ascii=False, allow_nan=False),
                purpose, count + 1))
            return identity

    def finish_request(self, identity: str, outcome: str, usage_ref: str | None = None) -> None:
        with self.store._transaction() as db:
            changed = db.execute("UPDATE harness_attempts SET outcome=?,usage_ref=? "
                       "WHERE id=? AND outcome='RESERVED'", (outcome, usage_ref, identity))
            if changed.rowcount and outcome == "FAILED":
                row = db.execute("SELECT turn_id FROM harness_steps WHERE id=?",
                                 (identity,)).fetchone()
                turn = self.store.get_turn(row[0])
                self.store._insert_event(db, turn.conversation_id, turn.id,
                    "harness.step.completed", {"step_id": identity, "status": "FAILED"})

    def claim_request(self, identity: str, usage_ref: str) -> bool:
        with self.store._transaction() as db:
            changed = db.execute("UPDATE harness_attempts SET usage_ref=? "
                "WHERE id=? AND outcome='RESERVED' AND usage_ref IS NULL", (usage_ref, identity))
            return changed.rowcount == 1

    def progress(self, turn_id: UUID, tool: str, arguments_json: str, revision: str) -> None:
        from bioagent.workbench.harness.budget import HarnessLimitError, ProgressGuard

        stopped = False
        with self.store._transaction() as db:
            db.execute("INSERT OR IGNORE INTO harness_runtime(turn_id) VALUES (?)", (str(turn_id),))
            row = db.execute(
                "SELECT * FROM harness_runtime WHERE turn_id=?", (str(turn_id),)
            ).fetchone()
            guard = ProgressGuard(fingerprint=row["fingerprint"], count=row["repeats"])
            try:
                guard.observe(tool=tool, arguments_json=arguments_json, revision=revision)
            except HarnessLimitError:
                stopped = True
            db.execute("UPDATE harness_runtime SET fingerprint=?,repeats=? WHERE turn_id=?",
                       (guard.fingerprint, guard.count, str(turn_id)))
        if stopped:
            raise HarnessLimitError("NO_PROGRESS")

    def check_time(self, turn_id: UUID) -> None:
        turn = self.store.get_turn(turn_id)
        row = self.store._db.execute(
            "SELECT active_at,repeats FROM harness_runtime WHERE turn_id=?", (str(turn_id),)
        ).fetchone()
        from bioagent.workbench.harness.budget import HarnessLimitError

        if row and row[1] >= 3:
            raise HarnessLimitError("NO_PROGRESS")
        started = self._activity_started.get(str(turn_id))
        elapsed = max(0.0, time.monotonic() - started) if started is not None else (
            max(0.0, time.time() - row[0]) if row and row[0] is not None else 0.0)
        if turn.active_seconds + elapsed >= 120:
            raise HarnessLimitError("TURN_BUDGET_EXCEEDED")

    def activity(self, turn_id: UUID, elapsed: float = 0.0, *, stop: bool = False) -> None:
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            changed = turn.model_copy(update={"active_seconds": min(120.0,
                turn.active_seconds + max(0.0, elapsed))})
            db.execute(
                "UPDATE turns SET record=? WHERE id=?", (changed.model_dump_json(), str(turn_id))
            )
            db.execute("INSERT OR IGNORE INTO harness_runtime(turn_id) VALUES (?)", (str(turn_id),))
            db.execute("UPDATE harness_runtime SET active_at=? WHERE turn_id=?",
                       (None if stop else time.time(), str(turn_id)))
            if stop:
                self._activity_started.pop(str(turn_id), None)
            else:
                self._activity_started[str(turn_id)] = time.monotonic()

    @staticmethod
    def _running(turn: Turn, *, allow_waiting: bool = False) -> None:
        if turn.status not in ({TurnStatus.RUNNING, TurnStatus.WAITING_USER} if allow_waiting
                               else {TurnStatus.RUNNING}) or turn.cancel_requested:
            raise WorkbenchError("HARNESS_TURN_NOT_RUNNING")

    def remaining_seconds(self, turn_id: UUID) -> float:
        with self.store._lock:
            self.check_time(turn_id)
            turn = self.store.get_turn(turn_id)
            started = self._activity_started.get(str(turn_id))
            elapsed = max(0.0, time.monotonic() - started) if started is not None else 0.0
            return max(0.001, 120 - turn.active_seconds - elapsed)

    def begin_background(self, turn_id: UUID) -> None:
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            if turn.status != TurnStatus.WAITING_USER or turn.cancel_requested or turn.run_id:
                raise WorkbenchError("HARNESS_TURN_NOT_WAITING")
            if turn.pending_tool_call is not None:
                raise WorkbenchError("APPROVAL_REQUIRED")
            self.check_time(turn_id)
            if db.execute("SELECT count(*) FROM harness_attempts WHERE turn_id=?",
                          (str(turn_id),)).fetchone()[0] >= 12:
                raise WorkbenchError("MODEL_REQUEST_BUDGET_EXCEEDED")
            db.execute("INSERT OR IGNORE INTO harness_runtime(turn_id) VALUES (?)", (str(turn_id),))
            row = db.execute("SELECT background_intent FROM harness_runtime WHERE turn_id=?",
                             (str(turn_id),)).fetchone()
            if row[0] is not None:
                raise WorkbenchError("OUTCOME_UNKNOWN")
            db.execute("UPDATE harness_runtime SET background_intent='STARTED',active_at=? "
                       "WHERE turn_id=?", (time.time(), str(turn_id)))
            self._activity_started[str(turn_id)] = time.monotonic()

    def finish_background(self, turn_id: UUID, elapsed: float) -> None:
        self.activity(turn_id, elapsed, stop=True)
        with self.store._transaction() as db:
            turn = self.store.get_turn(turn_id)
            db.execute("UPDATE harness_runtime SET background_intent=? WHERE turn_id=?",
                       ("SUCCEEDED" if turn.run_id else "OUTCOME_UNKNOWN", str(turn_id)))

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
            self.store._insert_event(db, turn.conversation_id, turn.id, "harness.step.completed",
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
        effect: str = "external_write",
    ) -> None:
        if effect not in {"read_only", "idempotent", "external_write"}:
            raise ValueError("TOOL_EFFECT_INVALID")
        with self.store._transaction() as db:
            call = self.call(step_id, call_id)
            row = db.execute("SELECT turn_id FROM harness_steps WHERE id=?",
                             (step_id,)).fetchone()
            turn = self.store.get_turn(row[0])
            self._running(turn)
            self.check_time(turn.id)
            if call["status"] not in {"PENDING", "WAITING"}:
                raise WorkbenchError("TOOL_ALREADY_STARTED")
            if call["status"] == "WAITING" and json.loads(call["call_record"]).get(
                "capability_revision") != capability_revision:
                raise WorkbenchError("APPROVAL_CONFLICT")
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
            metadata["effect"] = effect
            metadata["idempotency_key"] = sha256(
                f"{turn.id}:{step_id}:{call_id}".encode()
            ).hexdigest()
            db.execute("UPDATE harness_calls SET call_record=? WHERE step_id=? AND call_id=?",
                       (json.dumps(metadata), step_id, call_id))
            self.store._insert_event(
                db,
                turn.conversation_id,
                turn.id,
                "harness.tool.started",
                {
                    "tool": metadata["call"]["name"],
                    "stage": "tool",
                    "step_id": step_id,
                    "call_id": call_id,
                },
            )

    def wait_call(self, step_id: str, call_id: str) -> None:
        with self.store._transaction() as db:
            changed = db.execute(
                       "UPDATE harness_calls SET status='WAITING' WHERE step_id=? AND call_id=? "
                       "AND status='STARTED'", (step_id, call_id))
            if changed.rowcount:
                row = db.execute("SELECT turn_id FROM harness_steps WHERE id=?",
                                 (step_id,)).fetchone()
                turn = self.store.get_turn(row[0])
                name = json.loads(self.call(step_id, call_id)["call_record"])["call"]["name"]
                self.store._insert_event(db, turn.conversation_id, turn.id,
                    "harness.tool.completed", {"step_id": step_id, "call_id": call_id,
                                               "tool": name, "status": "WAITING"})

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
            self.index_evidence(db)
            self.store._insert_event(
                db,
                turn.conversation_id,
                turn.id,
                "harness.tool.completed",
                {
                    "tool": json.loads(self.call(step_id, call_id)["call_record"])["call"]["name"],
                    "stage": "tool",
                    "step_id": step_id,
                    "call_id": call_id,
                    "status": observation.status,
                },
            )

    def pending_step(self, turn_id: UUID) -> tuple[str, AssistantStep] | None:
        with self.store._lock:
            row = self.store._db.execute(
                "SELECT s.id,s.record FROM harness_steps s WHERE s.turn_id=? AND s.record "
                "IS NOT NULL AND EXISTS (SELECT 1 FROM harness_calls c WHERE c.step_id=s.id "
                "AND c.observation IS NULL) ORDER BY s.seq LIMIT 1", (str(turn_id),)).fetchone()
            return (row[0], AssistantStep.model_validate_json(row[1])) if row else None

    def reusable(self, turn_id: UUID, step_id: str, call_id: str,
                 revision: str | None) -> Observation | None:
        with self.store._lock:
            current = json.loads(self.call(step_id, call_id)["call_record"])
            rows = self.store._db.execute("SELECT c.* FROM harness_calls c JOIN harness_steps s "
                "ON s.id=c.step_id WHERE s.turn_id=? AND c.status='SUCCEEDED' "
                "AND NOT(c.step_id=? AND c.call_id=?)", (str(turn_id), step_id, call_id)).fetchall()
            for row in rows:
                previous = json.loads(row["call_record"])
                if (previous["call"]["name"] == current["call"]["name"] and
                    previous["arguments_hash"] == current["arguments_hash"] and
                    previous.get("capability_revision") == revision):
                    return Observation.model_validate_json(row["observation"])
        return None

    def saved_final(self, turn_id: UUID) -> AssistantStep | None:
        with self.store._lock:
            row = self.store._db.execute("SELECT record,id FROM harness_steps WHERE turn_id=? "
                "AND record IS NOT NULL ORDER BY seq DESC LIMIT 1", (str(turn_id),)).fetchone()
            if row:
                step = AssistantStep.model_validate_json(row[0])
                if not step.tool_calls:
                    return step.model_copy(update={"step_id": row[1]})
            return None

    def resume(self, turn_id: UUID, revision: int, request_id: UUID) -> Turn:
        from bioagent.workbench.harness.recovery import resume

        return resume(self.store, turn_id, revision, request_id)

    def publish_final(self, turn_id: UUID, content: str) -> bool:
        # The old candidate-equals-display shortcut is never an authorization.
        raise WorkbenchError("REVIEW_REQUIRED")

    def history(self, turn_id: UUID, *, raw: bool = False) -> tuple[ProtocolMessage, ...]:
        return tuple(message for _, group in self.groups(turn_id, raw=raw) for message in group)

    def groups(
        self, turn_id: UUID, *, raw: bool = False
    ) -> tuple[tuple[int, tuple[ProtocolMessage, ...]], ...]:
        groups: list[tuple[int, tuple[ProtocolMessage, ...]]] = []
        with self.store._lock:
            rows = self.store._db.execute(
                "SELECT * FROM harness_steps WHERE turn_id=? AND record IS NOT NULL ORDER BY seq",
                (str(turn_id),)).fetchall()
            for row in rows:
                messages: list[ProtocolMessage] = []
                step = AssistantStep.model_validate_json(row["record"])
                if not raw and not step.tool_calls:
                    continue
                messages.append(ProtocolMessage(role="assistant", content=step.content,
                    tool_calls=step.tool_calls, provider_state_json=step.provider_state_json))
                for call in step.tool_calls:
                    saved = self.call(row["id"], call.id)
                    if saved["observation"] is not None:
                        obs = Observation.model_validate_json(saved["observation"])
                        content = obs.content
                        if (
                            not raw
                            and len(content.encode()) > 12000
                            and all(
                                self.call(row["id"], c.id)["observation"] is not None
                                for c in step.tool_calls
                            )
                        ):
                            from bioagent.workbench.harness.memory import TaskMemory

                            reference = TaskMemory(self.store).reference(
                                UUID(row["conversation_id"]), "step", row["id"]
                            )
                            content = json.dumps({"evidence_id": reference, "field": "observations",
                                "read_range": [], "unread": True, "source": "stored_tool_result"})
                        messages.append(ProtocolMessage(role="tool", tool_call_id=call.id,
                            content=json.dumps({"status": obs.status, "data": content},
                                               ensure_ascii=False)))
                groups.append((row["seq"], tuple(messages)))
        return tuple(groups)

    def close_pending(self, turn_id: UUID) -> None:
        with self.store._transaction() as db:
            self._close_pending(db, self.store.get_turn(turn_id))

    def _close_pending(
        self, db: sqlite3.Connection, turn: Turn, *, cancelled: bool = False
    ) -> None:
        rows = db.execute(
            "SELECT c.* FROM harness_calls c JOIN harness_steps s ON s.id=c.step_id "
            "WHERE s.turn_id=? AND c.observation IS NULL", (str(turn.id),)).fetchall()
        for row in rows:
            from typing import Literal

            status: Literal["OUTCOME_UNKNOWN", "NOT_STARTED", "ABORTED_BEFORE_DISPATCH"] = (
                "OUTCOME_UNKNOWN" if row["status"] == "STARTED" else (
                    "ABORTED_BEFORE_DISPATCH" if cancelled else "NOT_STARTED"))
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
        db.execute("UPDATE harness_attempts SET outcome='OUTCOME_UNKNOWN' "
                   "WHERE turn_id=? AND outcome='RESERVED'", (str(turn.id),))
        self.index_evidence(db)
