"""Recovery reconciles durable intent; it never treats resume as scientific approval."""

import json
import sqlite3
import time
from typing import TYPE_CHECKING
from uuid import UUID

from bioagent.workbench.models import Turn, TurnStatus, WorkbenchError

if TYPE_CHECKING:
    from bioagent.workbench.store import WorkbenchStore


def interrupt(store: "WorkbenchStore", db: sqlite3.Connection, turn: Turn) -> None:
    row = db.execute(
        "SELECT active_at FROM harness_runtime WHERE turn_id=?", (str(turn.id),)
    ).fetchone()
    elapsed = max(0.0, time.time() - row[0]) if row and row[0] is not None else 0.0
    changes: dict[str, object] = {"active_seconds": min(120.0, turn.active_seconds + elapsed)}
    db.execute("UPDATE harness_runtime SET active_at=NULL WHERE turn_id=?", (str(turn.id),))
    if turn.status != TurnStatus.WAITING_USER:
        store.harness._close_pending(db, turn)
        changes.update(
            status=TurnStatus.WAITING_USER,
            resumable=True,
            recovery_revision=turn.recovery_revision + 1,
            error_code="TURN_INTERRUPTED",
        )
    elif (
        db.execute(
            "SELECT 1 FROM harness_calls c JOIN harness_steps s ON s.id=c.step_id "
            "WHERE s.turn_id=? AND c.status='WAITING' AND c.observation IS NULL",
            (str(turn.id),),
        ).fetchone()
        is None
    ):
        # Scientific preparation may have persisted its approval card before the
        # surrounding tool observation. Preserve the card, but close its protocol.
        store.harness._close_pending(db, turn)
    changed = turn.model_copy(update=changes)
    db.execute(
        "UPDATE turns SET status=?,record=? WHERE id=?",
        (changed.status.value, changed.model_dump_json(), str(turn.id)),
    )


def check_continuation(store: "WorkbenchStore", identity: UUID) -> Turn:
    """Shared pre-decision gate for every path that can enqueue more work."""
    with store._lock:
        turn = store.get_turn(identity)
        chat = store.get_conversation(turn.conversation_id)
        if chat.deleted or store.get_project(chat.project_id).deleted:
            raise WorkbenchError("WORKBENCH_DELETED")
        if turn.status != TurnStatus.WAITING_USER or turn.cancel_requested:
            raise WorkbenchError("TURN_NOT_RESUMABLE")
        background = store._db.execute(
            "SELECT background_intent FROM harness_runtime WHERE turn_id=?", (str(identity),)
        ).fetchone()
        if background and background[0] in {"STARTED", "OUTCOME_UNKNOWN"}:
            raise WorkbenchError("OUTCOME_UNKNOWN")
        rows = store._db.execute(
            "SELECT c.call_record,c.status FROM harness_calls c JOIN harness_steps s "
            "ON s.id=c.step_id WHERE s.turn_id=?", (str(identity),)
        ).fetchall()
        if any(row[1] in {"STARTED", "OUTCOME_UNKNOWN"}
               and json.loads(row[0]).get("effect", "external_write") == "external_write"
               for row in rows):
            raise WorkbenchError("OUTCOME_UNKNOWN")
        if store.harness.saved_final(identity) is None:
            store.harness.check_time(identity)
            count = store._db.execute(
                "SELECT count(*) FROM harness_attempts WHERE turn_id=?", (str(identity),)
            ).fetchone()[0]
            if count >= 12:
                raise WorkbenchError("MODEL_REQUEST_BUDGET_EXCEEDED")
        other = store.active_turn(turn.conversation_id)
        if other and other.id != identity:
            raise WorkbenchError("TURN_BUSY")
        return turn


def resume(store: "WorkbenchStore", identity: UUID, revision: int, request: UUID) -> Turn:
    with store._transaction() as db:
        turn = store.get_turn(identity)
        chat = store.get_conversation(turn.conversation_id)
        if chat.deleted or store.get_project(chat.project_id).deleted:
            raise WorkbenchError("WORKBENCH_DELETED")
        prior = db.execute(
            "SELECT revision FROM harness_resumes WHERE turn_id=? AND request_id=?",
            (str(identity), str(request)),
        ).fetchone()
        if prior:
            if prior[0] != revision:
                raise WorkbenchError("RESUME_REVISION_CONFLICT")
            return turn
        if turn.harness_version != "v2" or revision != turn.recovery_revision:
            raise WorkbenchError("RESUME_REVISION_CONFLICT")
        if turn.status != TurnStatus.WAITING_USER or not turn.resumable or turn.cancel_requested:
            raise WorkbenchError("TURN_NOT_RESUMABLE")
        # Scientific or tool approval must go through its original approval endpoint.
        if turn.pending_input is not None:
            raise WorkbenchError("APPROVAL_REQUIRED")
        check_continuation(store, identity)
        changed = store._change_turn(
            db,
            turn,
            TurnStatus.QUEUED,
            resumable=False,
            recovery_revision=revision + 1,
            error_code=None,
        )
        db.execute(
            "INSERT INTO harness_resumes VALUES (?,?,?)", (str(identity), str(request), revision)
        )
        return changed


def reconcile_background(
    store: "WorkbenchStore", identity: UUID, revision: int, request: UUID, state: str
) -> Turn:
    """Record a status read of the existing job; never enqueue scientific work."""
    with store._transaction() as db:
        turn = store.get_turn(identity)
        if turn.harness_version != "v2" or revision != turn.recovery_revision:
            raise WorkbenchError("RESUME_REVISION_CONFLICT")
        if turn.status != TurnStatus.WAITING_USER or turn.cancel_requested:
            raise WorkbenchError("TURN_NOT_RESUMABLE")
        if state == "AWAITING_APPROVAL":
            raise WorkbenchError("APPROVAL_REQUIRED")
        if state in {"COMPLETED", "NO_EVIDENCE"}:
            turn = store._change_turn(
                db,
                turn,
                TurnStatus.COMPLETED,
                pending_input=None,
                resumable=False,
                recovery_revision=revision + 1,
            )
        elif state in {"FAILED", "CANCELLED", "INTERRUPTED"}:
            turn = store._change_turn(
                db,
                turn,
                TurnStatus.FAILED,
                error_code="BACKGROUND_TASK_" + state,
                resumable=False,
                recovery_revision=revision + 1,
            )
        elif state not in {"QUEUED", "RUNNING", "RETRIEVING", "GENERATING"}:
            raise WorkbenchError("BACKGROUND_TASK_REQUIRES_RECONCILIATION")
        store._insert_event(
            db,
            turn.conversation_id,
            turn.id,
            "run.updated",
            {
                "run_id": str(turn.run_id),
                "status": state,
                "knowledge_ask_id": str(turn.knowledge_ask_id),
            },
        )
        db.execute(
            "INSERT INTO harness_resumes VALUES (?,?,?)", (str(identity), str(request), revision)
        )
        return turn
