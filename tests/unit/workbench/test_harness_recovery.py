from uuid import uuid4

import pytest

from bioagent.workbench.harness.contracts import AssistantStep, Observation, ToolCall
from bioagent.workbench.harness.protocol import validate_history
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.services import PlanningServices
from bioagent.workbench.store import WorkbenchStore


@pytest.mark.parametrize("crash_type", [BaseException, RuntimeError])
def test_plan_creation_crash_before_run_binding_is_unknown_write(tmp_path, crash_type):
    import asyncio
    import json
    from types import SimpleNamespace

    from bioagent.workbench.actions import PlanAnalysisAction
    from bioagent.workbench.tool_loop import ToolLoop
    from bioagent.workbench.turns import TurnService

    class Crash(crash_type):
        pass

    path = tmp_path / "w.sqlite"
    created = []
    with WorkbenchStore(path, harness_v2=True) as store:
        dataset = uuid4()
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "compare groups", None, dataset_ids=(dataset,))
        store.update_turn(turn.id, TurnStatus.RUNNING)

        def create_run(**kwargs):
            created.append(uuid4())
            return str(created[-1])

        def crash(*args):
            raise Crash()

        service = TurnService(
            store,
            lambda *_: None,
            services=PlanningServices(analysis=SimpleNamespace(create_run=create_run)),
        )
        store.set_run_id = crash
        action = PlanAnalysisAction(kind="plan_analysis", dataset_id=dataset, goal="compare groups")

        async def stream(messages):
            identity = store.harness.reserve_request(turn.id, {})
            step = AssistantStep(
                step_id=identity,
                tool_calls=(
                    ToolCall(
                        id="a",
                        name="plan_analysis",
                        arguments_json=json.dumps(
                            {"dataset_id": str(dataset), "goal": "compare groups"}
                        ),
                    ),
                ),
                actions_json=(action.model_dump_json(),),
            )
            store.harness.settle_step(identity, step)
            yield step

        loop = ToolLoop(SimpleNamespace(available_tools=lambda: ()),
                        SimpleNamespace(enabled_directory=lambda: ()), workbench=store)
        with pytest.raises(Crash if crash_type is BaseException else ValueError):
            asyncio.run(
                loop.run(
                    stream,
                    store.context_messages(chat.id),
                    conversation_id=str(chat.id),
                    turn_id=str(turn.id),
                    on_action=lambda value: service._run_plan_action(turn, value),
                )
            )
    with WorkbenchStore(path) as store:
        store.interrupt_unfinished()
        recovered = store.get_turn(turn.id)
        with pytest.raises(ValueError, match="OUTCOME_UNKNOWN"):
            store.harness.resume(turn.id, recovered.recovery_revision, uuid4())
        assert len(created) == 1


def test_existing_scientific_job_is_reconciled_without_resubmission(tmp_path):
    import asyncio
    from types import SimpleNamespace

    from bioagent.workbench.turns import TurnService

    async def scenario():
        path = tmp_path / "w.sqlite"
        with WorkbenchStore(path, harness_v2=True) as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            turn = store.begin_turn(chat.id, uuid4(), "goal", None, profile_id=uuid4())
            store.update_turn(turn.id, TurnStatus.RUNNING)
            run_id = uuid4()
            store.set_run_id(turn.id, run_id)
            store.require_input(turn.id, "use scientific approval")
        with WorkbenchStore(path) as store:
            reads = []
            state = {"status": "AWAITING_APPROVAL", "job_id": "original-job"}

            def read(identity):
                reads.append(identity)
                return state

            def forbidden(*args, **kwargs):
                pytest.fail("resume must not prepare a new model or statistical job")

            service = TurnService(
                store,
                forbidden,
                services=PlanningServices(
                    analysis=SimpleNamespace(read_run=read, create_run=forbidden)
                ),
            )
            await service.start()
            with pytest.raises(ValueError, match="APPROVAL_REQUIRED"):
                await service.resume(turn.id, 0, uuid4())
            state["status"] = "RUNNING"
            request = uuid4()
            observed = await service.resume(turn.id, 0, request)
            assert observed.run_id == run_id and observed.status == TurnStatus.WAITING_USER
            assert await service.resume(turn.id, 0, request) == observed
            state["status"] = "COMPLETED"
            finished = await service.resume(turn.id, 0, uuid4())
            assert finished.run_id == run_id and finished.status == TurnStatus.COMPLETED
            assert reads == [str(run_id)] * 3
            assert state["job_id"] == "original-job"
            await service.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "window",
    ["reserved", "before_intent", "after_effect", "after_result", "approval", "before_publish"],
)
def test_reopen_six_crash_windows_preserves_calls_and_budget(tmp_path, window):
    path = tmp_path / "w.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step_id = store.harness.reserve_request(turn.id, {})
        if window != "reserved":
            step = (
                AssistantStep(content="saved final")
                if window == "before_publish"
                else (
                    AssistantStep(
                        tool_calls=(ToolCall(id="a", name="write", arguments_json="{}"),),
                        actions_json=('{"kind":"write"}',),
                    )
                )
            )
            store.harness.settle_step(step_id, step)
        if window in {"after_effect", "after_result", "approval"}:
            store.harness.start_call(step_id, "a", effect="external_write")
        if window == "after_result":
            store.harness.observe(step_id, "a", Observation(status="SUCCEEDED", content="{}"))
        if window == "approval":
            store.harness.wait_call(step_id, "a")
            store.require_input(turn.id, "approve scientific plan")
    with WorkbenchStore(path) as store:
        store.interrupt_unfinished()
        recovered = store.get_turn(turn.id)
        assert recovered.status == TurnStatus.WAITING_USER
        assert recovered.resumable is (window != "approval")
        assert store._db.execute("SELECT count(*) FROM harness_attempts").fetchone()[0] == 1
        if window == "after_effect":
            with pytest.raises(ValueError, match="OUTCOME_UNKNOWN"):
                store.harness.resume(turn.id, recovered.recovery_revision, uuid4())
        elif window != "approval":
            request = uuid4()
            first = store.harness.resume(turn.id, recovered.recovery_revision, request)
            second = store.harness.resume(turn.id, recovered.recovery_revision, request)
            assert first == second
            validate_history(store.harness.history(turn.id))
        if window == "after_result":
            assert store.harness.call(step_id, "a")["status"] == "SUCCEEDED"
        if window == "before_publish":
            assert store.harness.saved_final(turn.id).content == "saved final"
