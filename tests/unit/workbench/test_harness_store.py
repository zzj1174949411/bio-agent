import sqlite3
from uuid import uuid4

import pytest

from bioagent.workbench.harness.contracts import AssistantStep, Observation, ToolCall
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.store import WorkbenchStore


def setup_turn(store):
    chat = store.create_conversation(store.create_project("p").id, "c")
    turn = store.begin_turn(chat.id, uuid4(), "goal", None)
    store.update_turn(turn.id, TurnStatus.RUNNING)
    return chat, turn


def test_trusted_operations_share_action_budget_without_fabricating_model_requests(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        _, turn = setup_turn(store)
        for number in range(8):
            args = {"accession": f"GSE{number + 1}"}
            step, call, previous = store.harness.reserve_operation(turn.id, "geo_lookup", args)
            assert previous is None
            store.harness.start_call(step, call)
            observation = Observation(status="SUCCEEDED", content='{"continue":true}')
            store.harness.observe(step, call, observation)
            assert store.harness.reserve_operation(turn.id, "geo_lookup", args) == (
                step, call, observation)
        assert store.get_turn(turn.id).action_count == 8
        assert store.harness.history(turn.id, raw=True) == ()
        assert store.harness.saved_final(turn.id) is None
        assert store._db.execute("SELECT count(*) FROM harness_attempts").fetchone()[0] == 0
        step, call, _ = store.harness.reserve_operation(
            turn.id, "geo_lookup", {"accession": "GSE9"})
        with pytest.raises(ValueError, match="TURN_BUDGET_EXCEEDED"):
            store.harness.start_call(step, call)


def test_unknown_trusted_download_is_not_repeated_after_reopen(tmp_path):
    path = tmp_path / "w.sqlite"
    args = {"source_id": str(uuid4()), "candidate_id": str(uuid4())}
    with WorkbenchStore(path, harness_v2=True) as store:
        _, turn = setup_turn(store)
        step, call, _ = store.harness.reserve_operation(turn.id, "geo_import", args)
        store.harness.start_call(step, call)
    with WorkbenchStore(path, harness_v2=True) as store:
        store.interrupt_unfinished()
        recovered = store.get_turn(turn.id)
        assert recovered.status.value == "WAITING_USER"
        with pytest.raises(ValueError, match="OUTCOME_UNKNOWN"):
            store.harness.resume(turn.id, recovered.recovery_revision, uuid4())
        assert store.get_turn(turn.id).action_count == 1


def test_instructions_freeze_idempotently_and_are_chat_local(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        other = store.create_conversation(chat.project_id, "other")
        store.update_conversation(chat.id, agent_instructions="中文回答",
                                  expected_instructions_revision=0)
        req = uuid4()
        turn = store.begin_turn(chat.id, req, "goal", None)
        store.update_conversation(chat.id, agent_instructions="new",
                                  expected_instructions_revision=1)
        assert store.begin_turn(chat.id, req, "goal", None) == turn
        assert turn.agent_instructions == "中文回答"
        assert turn.harness_version == "v2"
        assert store.get_conversation(other.id).agent_instructions == ""
        with pytest.raises(ValueError, match="INSTRUCTIONS_REVISION_CONFLICT"):
            store.update_conversation(chat.id, agent_instructions="stale",
                                      expected_instructions_revision=1)
        with pytest.raises(ValueError):
            store.update_conversation(chat.id, agent_instructions="中" * 3000,
                                      expected_instructions_revision=2)


def test_native_records_survive_reopen_without_public_tool_messages(tmp_path):
    path = tmp_path / "w.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat, turn = setup_turn(store)
        step_id = store.harness.reserve_request(turn.id, {"messages": [], "tools": []})
        step = AssistantStep(content="", tool_calls=(ToolCall(
            id="a", name="lookup", arguments_json="{}"),), actions_json=('{"kind":"lookup"}',))
        store.harness.settle_step(step_id, step)
        store.harness.start_call(step_id, "a")
        store.harness.observe(step_id, "a", Observation(status="SUCCEEDED", content='{"ok":true}'))
        with pytest.raises(ValueError, match="TOOL_ALREADY_SETTLED"):
            store.harness.observe(step_id, "a", Observation(status="FAILED", content="late"))
    with WorkbenchStore(path) as store:
        history = store.harness.history(turn.id)
        assert [m.role for m in history] == ["assistant", "tool"]
        assert history[1].tool_call_id == "a"
        assert len(store.list_messages(chat.id).items) == 1
        assert store.harness.pending_step(turn.id) is None
        assert store.get_turn(turn.id).action_count == 1
        store.cancel_turn(turn.id)
        store.set_deleted(chat.id, conversation=True, deleted=True)
        store.purge(chat.id, conversation=True)


def test_requests_reserved_before_dispatch_and_cannot_reset(tmp_path):
    path = tmp_path / "w.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        _, turn = setup_turn(store)
        for _ in range(12):
            store.harness.reserve_request(turn.id, {"messages": []})
    with (
        WorkbenchStore(path) as store,
        pytest.raises(ValueError, match="MODEL_REQUEST_BUDGET_EXCEEDED"),
    ):
        store.harness.reserve_request(turn.id, {"messages": []})


def test_failed_batch_closes_protocol_without_claiming_execution(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        _, turn = setup_turn(store)
        step_id = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(step_id, AssistantStep(tool_calls=(ToolCall(
            id="a", name="lookup", arguments_json="{}"),), actions_json=('{"kind":"lookup"}',)))
        store.harness.close_pending(turn.id)
        result = store.harness.history(turn.id)[1]
        assert '"status": "NOT_STARTED"' in result.content
        assert store.harness.pending_step(turn.id) is None
        assert store.get_turn(turn.id).action_count == 0


def test_upgrade_previous_schema_preserves_chat_and_legacy_turn(tmp_path):
    path = tmp_path / "w.sqlite"
    with WorkbenchStore(path) as store:
        chat, turn = setup_turn(store)
        store.complete_output(turn.id)
    # Recreate the immediately preceding schema using only this isolated database.
    with sqlite3.connect(path) as db:
        for table in ("harness_reviews", "harness_calls", "harness_attempts", "harness_steps"):
            db.execute(f"DROP TABLE {table}")
        db.execute("UPDATE schema_version SET version=4")
    with WorkbenchStore(path, harness_v2=True) as store:
        assert store.get_conversation(chat.id).title == "c"
        assert store.get_turn(turn.id).harness_version == "legacy"
        assert store.begin_turn(chat.id, uuid4(), "next", None).harness_version == "v2"
    with WorkbenchStore(path) as store:
        assert store.get_conversation(chat.id).instructions_revision == 0


def test_failed_request_and_waiting_tool_have_public_phase_states(tmp_path):
    with WorkbenchStore(tmp_path / 'progress.sqlite', harness_v2=True) as store:
        chat, turn = setup_turn(store)
        failed = store.harness.reserve_request(turn.id, {})
        store.harness.finish_request(failed, 'FAILED')
        step_id = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(step_id, AssistantStep(tool_calls=(ToolCall(
            id='a', name='lookup', arguments_json='{}'),), actions_json=('{"kind":"lookup"}',)))
        store.harness.start_call(step_id, 'a')
        store.harness.wait_call(step_id, 'a')
        events = store.list_events(chat.id, limit=100)
        assert any(e.kind == 'harness.step.completed' and e.payload.get('status') == 'FAILED'
                   for e in events)
        assert any(e.kind == 'harness.tool.completed' and e.payload.get('status') == 'WAITING'
                   for e in events)
