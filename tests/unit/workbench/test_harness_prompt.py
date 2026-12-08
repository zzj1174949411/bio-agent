import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from bioagent.extensions.gateway import ApprovalRequired
from bioagent.extensions.models import McpCallResult
from bioagent.extensions.policy import ExtensionError, ToolPolicy
from bioagent.workbench.harness.contracts import AssistantStep, Observation, ToolCall
from bioagent.workbench.models import TurnModelSnapshot, TurnStatus, WorkbenchError
from bioagent.workbench.store import WorkbenchStore
from bioagent.workbench.tool_loop import ToolLoop, TurnBudget
from bioagent.workbench.turns import ConfiguredChatFactory

SNAPSHOT = TurnModelSnapshot(provider="ollama", model="fixture", base_url="http://localhost",
                             revision=1, structured_method="function_calling", thinking="default")


@pytest.mark.parametrize("mode", ["stalled", "unknown", "unknown_timeout", "failed"])
def test_native_loop_stops_without_further_model_requests(tmp_path, mode):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        requests, executions = [], []
        descriptor = SimpleNamespace(qualified_name="fixture.echo", policy=ToolPolicy.ALLOW_READ)

        async def call(**kwargs):
            executions.append(kwargs)
            if mode.startswith("unknown"):
                raise ExtensionError(
                    "MCP_CALL_TIMEOUT" if mode == "unknown_timeout" else "TOOL_OUTCOME_UNKNOWN"
                )
            if mode == "failed":
                raise ExtensionError("TOOL_IS_ERROR")
            return McpCallResult(content=("unchanged",))

        async def stream(messages):
            requests.append(messages)
            identity = store.harness.reserve_request(turn.id, {})
            step = AssistantStep(
                step_id=identity,
                tool_calls=(
                    ToolCall(
                        id=str(len(requests)),
                        name="mcp_call",
                        arguments_json='{"tool_name":"fixture.echo","arguments":{}}',
                    ),
                ),
                actions_json=('{"kind":"mcp_call","tool_name":"fixture.echo","arguments":{}}',),
            )
            store.harness.settle_step(identity, step)
            yield step

        loop = ToolLoop(SimpleNamespace(available_tools=lambda: (descriptor,), call=call),
                        SimpleNamespace(enabled_directory=lambda: ()), workbench=store)
        with pytest.raises(
            ValueError, match="OUTCOME_UNKNOWN" if mode.startswith("unknown") else "NO_PROGRESS"
        ):
            asyncio.run(
                loop.run(
                    stream,
                    store.context_messages(chat.id),
                    conversation_id=str(chat.id),
                    turn_id=str(turn.id),
                )
            )
        assert len(requests) == len(executions) == (1 if mode.startswith("unknown") else 3)
        if mode.startswith("unknown"):
            assert "OUTCOME_UNKNOWN" in store.harness.history(turn.id)[1].content


def test_readonly_refresh_observes_new_source_revision(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        calls = []
        descriptor = SimpleNamespace(qualified_name="fixture.status", policy=ToolPolicy.ALLOW_READ)

        async def call(**kwargs):
            calls.append(kwargs)
            return McpCallResult(structured_content={"source_revision": len(calls)})

        async def stream(messages):
            identity = store.harness.reserve_request(turn.id, {})
            step = (
                AssistantStep(content="done", step_id=identity)
                if len(calls) == 4
                else AssistantStep(
                    step_id=identity,
                    tool_calls=(
                        ToolCall(
                            id=str(len(calls)),
                            name="mcp_call",
                            arguments_json='{"tool_name":"fixture.status","arguments":{}}',
                        ),
                    ),
                    actions_json=(
                        '{"kind":"mcp_call","tool_name":"fixture.status","arguments":{}}',
                    ),
                )
            )
            store.harness.settle_step(identity, step)
            yield step

        loop = ToolLoop(SimpleNamespace(available_tools=lambda: (descriptor,), call=call),
                        SimpleNamespace(enabled_directory=lambda: ()), workbench=store)
        result = asyncio.run(loop.run(stream, store.context_messages(chat.id),
            conversation_id=str(chat.id), turn_id=str(turn.id)))
        assert result.outputs == ("done",)
        assert len(calls) == 4


def test_frozen_instructions_and_native_history_share_request_meter(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        store.update_conversation(chat.id, agent_instructions="中文回答",
                                  expected_instructions_revision=0)
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step_id = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(step_id, AssistantStep(tool_calls=(ToolCall(
            id="a", name="lookup", arguments_json="{}"),), actions_json=('{"kind":"lookup"}',)))
        store.harness.start_call(step_id, "a")
        store.harness.observe(step_id, "a", Observation(status="SUCCEEDED", content="evidence"))
        store.update_conversation(chat.id, agent_instructions="new",
                                  expected_instructions_revision=1)
        factory = ConfiguredChatFactory(SimpleNamespace(), workbench=store)
        request = factory._request(SNAPSHOT, {}, store.context_messages(chat.id), [], [], [])
        prompt = request.prompt()
        assert any("中文回答" in str(m.content) for m in prompt)
        assert not any(str(m.content) == "new" for m in prompt)
        assert sum(str(m.content) == "goal" for m in prompt) == 1
        assert prompt[-1].type == "tool" and prompt[-1].tool_call_id == "a"
        assert prompt[-2].tool_calls[0]["id"] == "a"
        assert request.measurement()["breakdown"]["protocol"] > 0


def test_first_large_result_projection_has_stable_hash(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        identity = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(
            identity,
            AssistantStep(
                tool_calls=(ToolCall(id="a", name="lookup", arguments_json="{}"),),
                actions_json=('{"kind":"lookup"}',),
            ),
        )
        store.harness.start_call(identity, "a", effect="read_only")
        store.harness.observe(
            identity,
            "a",
            Observation(status="SUCCEEDED", content=json.dumps({"rows": "x" * 20000})),
        )
        factory = ConfiguredChatFactory(SimpleNamespace(), workbench=store)
        first = factory._request(SNAPSHOT, {}, store.context_messages(chat.id), [], [], [])
        second = factory._request(SNAPSHOT, {}, store.context_messages(chat.id), [], [], [])
        assert first.measurement()["request_hash"] == second.measurement()["request_hash"]


def test_native_loop_keeps_batch_and_tool_feedback_without_publishing_preamble(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        calls = []
        descriptor = SimpleNamespace(qualified_name="fixture.echo", policy=ToolPolicy.ALLOW_READ)

        async def call(**kwargs):
            calls.append(kwargs)
            return McpCallResult(content=("evidence",), structured_content={"ok": True})

        gateway = SimpleNamespace(available_tools=lambda: (descriptor,), call=call)
        skills = SimpleNamespace(enabled_directory=lambda: ())
        loop = ToolLoop(gateway, skills, workbench=store)
        published = []
        requests = []

        async def stream(messages):
            requests.append(messages)
            identity = store.harness.reserve_request(turn.id, {})
            if len(requests) == 1:
                step = AssistantStep(content="unverified preamble", tool_calls=tuple(
                    ToolCall(id=n, name="mcp_call", arguments_json=json.dumps({
                        "tool_name": "fixture.echo", "arguments": {}})) for n in ("a", "b")
                ), actions_json=tuple(json.dumps({"kind": "mcp_call",
                    "tool_name": "fixture.echo", "arguments": {}}) for _ in range(2)))
            else:
                history = store.harness.history(turn.id)
                assert [m.tool_call_id for m in history if m.role == "tool"] == ["a", "b"]
                step = AssistantStep(content="final evidence based answer")
            step = step.model_copy(update={"step_id": identity})
            store.harness.settle_step(identity, step)
            yield step

        result = asyncio.run(loop.run(stream, store.context_messages(chat.id),
            conversation_id=str(chat.id), turn_id=str(turn.id),
            on_text=lambda text: published.append(text) is None))
        assert not result.stopped
        assert len(requests) == 2
        assert len(calls) == 2
        assert published == ["final evidence based answer"]


def test_approval_resumes_pending_batch_before_resampling(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        executed, sampled = [], []
        descriptor = SimpleNamespace(qualified_name="fixture.echo", policy=ToolPolicy.CONFIRM)

        async def call(**kwargs):
            if kwargs["arguments"]["n"] == 1 and not kwargs.get("approval"):
                raise ApprovalRequired({"qualified_name": "fixture.echo", "approval_id": "p"})
            executed.append(kwargs["arguments"]["n"])
            return McpCallResult(content=("ok",), structured_content={"ok": True})

        loop = ToolLoop(SimpleNamespace(available_tools=lambda: (descriptor,), call=call),
                        SimpleNamespace(enabled_directory=lambda: ()), workbench=store)

        async def stream(messages):
            sampled.append(1)
            step_id = store.harness.reserve_request(turn.id, {})
            step = AssistantStep(content="final") if len(sampled) > 1 else AssistantStep(
                tool_calls=tuple(ToolCall(id=str(n), name="mcp_call", arguments_json=json.dumps({
                    "tool_name": "fixture.echo", "arguments": {"n": n}})) for n in (1, 2)),
                actions_json=tuple(json.dumps({"kind": "mcp_call", "tool_name": "fixture.echo",
                    "arguments": {"n": n}}) for n in (1, 2)))
            step = step.model_copy(update={"step_id": step_id})
            store.harness.settle_step(step_id, step)
            yield step

        async def run():
            budget = TurnBudget()
            args = {"conversation_id": str(chat.id), "turn_id": str(turn.id), "budget": budget}
            first = await loop.run(stream, store.context_messages(chat.id), **args)
            assert first.approval and executed == [] and sampled == [1]
            budget.resume()
            second = await loop.run(stream, store.context_messages(chat.id),
                                    approval=first.approval, **args)
            assert not second.stopped
            assert executed == [1, 2] and sampled == [1, 1]
            assert store.get_turn(turn.id).action_count == 2

        asyncio.run(run())


def test_approval_user_input_stays_before_later_model_answer(tmp_path):
    from bioagent.workbench.harness.projection import history

    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step_id = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(step_id, AssistantStep(tool_calls=(ToolCall(
            id="a", name="lookup", arguments_json="{}"),), actions_json=('{"kind":"lookup"}',)))
        store.harness.start_call(step_id, "a")
        store.append_message(chat.id, turn.id, "user", "approve")
        store.harness.observe(step_id, "a", Observation(status="SUCCEEDED", content="evidence"))
        final_id = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(final_id, AssistantStep(content="final"))
        from bioagent.workbench.harness.finalize import Finalizer

        finalizer = Finalizer(store, None)
        saved = store.harness.saved_final(turn.id)
        assert saved is not None
        asyncio.run(finalizer.finish(turn.id, saved, None))
        projected = history(store, store.context_messages(chat.id))
        visible = [(m.role, m.content) for m in projected if not m.tool_calls and m.role != "tool"]
        assert visible == [
            ("user", "goal"), ("user", "approve"), ("assistant", "final")]


def test_paused_turn_retains_previously_loaded_skill_provenance(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        skill_id = uuid4()
        snapshot = {"skill_id": str(skill_id), "name": "guidance", "description": "fixture",
            "content": "guidance", "entry_hash": "a" * 64, "references": [],
            "sha256": "b" * 64, "granted_tools": []}
        step_id = store.harness.reserve_request(turn.id, {})
        store.harness.settle_step(step_id, AssistantStep(tool_calls=(ToolCall(
            id="s", name="load_skill", arguments_json=json.dumps({"skill_id": str(skill_id)})),),
            actions_json=(json.dumps({"kind": "load_skill", "skill_id": str(skill_id)}),)))
        store.harness.start_call(step_id, "s")
        store.harness.observe(step_id, "s", Observation(status="SUCCEEDED", content=json.dumps({
            "source": "enabled_skill", "snapshot": snapshot, "instruction_authority": False})))
        loop = ToolLoop(SimpleNamespace(available_tools=lambda: ()),
                        SimpleNamespace(enabled_directory=lambda: ()), workbench=store)

        async def stream(messages):
            final_id = store.harness.reserve_request(turn.id, {})
            step = AssistantStep(content="done", step_id=final_id)
            store.harness.settle_step(final_id, step)
            yield step

        result = asyncio.run(loop.run(stream, store.context_messages(chat.id),
                                      conversation_id=str(chat.id), turn_id=str(turn.id)))
        assert [skill.skill_id for skill in result.loaded_skills] == [skill_id]


def test_scientific_preparation_stops_at_existing_approval_boundary(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        loop = ToolLoop(SimpleNamespace(available_tools=lambda: ()),
                        SimpleNamespace(enabled_directory=lambda: ()), workbench=store)
        prepared = []

        async def stream(messages):
            assert not prepared
            step_id = store.harness.reserve_request(turn.id, {})
            action = {"kind": "plan_research", "plan": {"kind": "paper", "paper_id": "fixture"},
                      "goal": "goal", "rationale": "prepare for review", "files": {}}
            step = AssistantStep(step_id=step_id, tool_calls=(
                ToolCall(id="p", name="plan_research", arguments_json="{}"),
                ToolCall(id="g", name="geo_lookup", arguments_json="{}")),
                actions_json=(json.dumps(action), '{"kind":"geo_lookup","accession":"GSE1"}'))
            store.harness.settle_step(step_id, step)
            yield step

        async def prepare(action):
            prepared.append(action.kind)
            store.require_input(turn.id, "Review the scientific plan before execution.")

        result = asyncio.run(loop.run(stream, store.context_messages(chat.id),
            conversation_id=str(chat.id), turn_id=str(turn.id), on_action=prepare))
        assert result.stopped and prepared == ["plan_research"]
        assert store.get_turn(turn.id).status == TurnStatus.WAITING_USER
        assert store.harness.pending_step(turn.id) is None
        assert '"status": "NOT_STARTED"' in store.harness.history(turn.id)[-1].content


def test_native_compaction_is_advertised_after_protocol_support(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        store.begin_turn(chat.id, uuid4(), "goal", SNAPSHOT)
        factory = ConfiguredChatFactory(SimpleNamespace(), workbench=store)
        request = factory._request(SNAPSHOT, {}, store.context_messages(chat.id), [], [], [])
        assert request.measurement()["compression_enabled"] is True
        from bioagent.workbench.harness.memory import TaskMemory

        with pytest.raises(WorkbenchError, match="COMPACTION_CANNOT_REDUCE"):
            TaskMemory(store).compact(chat.id, request)
