import asyncio
from uuid import uuid4

import httpx
import pytest
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from bioagent.models.call_budget import BudgetCallback, CallBudget, budget_scope, purpose_scope
from bioagent.models.jev import JevClient, JevError
from bioagent.workbench.harness.budget import HarnessLimitError, ProgressGuard
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.services import PlanningServices
from bioagent.workbench.store import WorkbenchStore


def test_three_unchanged_observations_stop_loop():
    guard = ProgressGuard(limit=3)
    for _ in range(2):
        guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision="r1")
    with pytest.raises(HarnessLimitError, match="NO_PROGRESS"):
        guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision="r1")


def test_changed_revision_is_progress():
    guard = ProgressGuard(limit=3)
    for revision in ("r1", "r2", "r3", "r4"):
        guard.observe(tool="lookup", arguments_json='{"id":"x"}', revision=revision)


def test_interrupted_activity_is_charged_and_timeout_is_persisted(tmp_path):
    import time

    from bioagent.workbench.tool_loop import TurnBudget, TurnBudgetExceeded

    path = tmp_path / "time.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        store.harness.activity(turn.id, 119)
        store._db.execute("UPDATE harness_runtime SET active_at=?", (time.time() - 3,))
    with WorkbenchStore(path) as store:
        store.interrupt_unfinished()
        recovered = store.get_turn(turn.id)
        assert recovered.active_seconds == 120
        with pytest.raises(ValueError, match="TURN_BUDGET_EXCEEDED"):
            store.harness.resume(turn.id, recovered.recovery_revision, uuid4())
    budget = TurnBudget(active_seconds=119)
    with pytest.raises(TurnBudgetExceeded):
        budget.record_active(2)
    assert budget.active_seconds == 120


@pytest.mark.parametrize("used,cancel", [(12, False), (11, False), (11, True)])
def test_geo_mapping_ready_callback_uses_explicit_parent_budget(tmp_path, used, cancel):
    from types import SimpleNamespace

    from bioagent.workbench.models import TurnModelSnapshot
    from bioagent.workbench.turns import PreparedChat, TurnService

    network = []

    def respond(request):
        network.append(request)
        return httpx.Response(
            200,
            json={
                "id": "fixture",
                "model": "fixture",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "plan"},
                    }
                ],
            },
        )

    with WorkbenchStore(tmp_path / "geo.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        snapshot = TurnModelSnapshot(
            provider="openai_compatible",
            model="fixture",
            revision=1,
            base_url="https://fixture.invalid/v1",
            thinking="disabled",
            structured_method="function_calling",
        )
        turn = store.begin_turn(chat.id, uuid4(), "compare groups", snapshot, profile_id=uuid4())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        for _ in range(used):
            store.harness.reserve_request(turn.id, {})
        store.require_input(turn.id, "wait for confirmed mapping")
        with httpx.Client(transport=httpx.MockTransport(respond)) as http:
            model = ChatOpenAI(model="fixture", api_key="fixture-value", max_retries=0,
                base_url=snapshot.base_url, http_client=http, callbacks=[BudgetCallback()])

            def create_run(**kwargs):
                model.invoke("prepare plan")
                run_id = str(uuid4())
                if cancel:
                    store.cancel_turn(turn.id)
                if "publication_guard" in kwargs:
                    with kwargs["publication_guard"](run_id) as publish:
                        assert publish is not cancel
                return run_id

            service = TurnService(
                store,
                lambda *_: PreparedChat(snapshot, None, planner=object()),
                services=PlanningServices(analysis=SimpleNamespace(create_run=create_run)),
            )
            service.resume_geo_ready(
                {
                    "prepare_mapping": True,
                    "dataset_id": str(uuid4()),
                    "source_id": str(uuid4()),
                    "context": {"turn_id": str(turn.id), "conversation_id": str(chat.id)},
                }
            )
            service.resume_geo_ready(
                {
                    "prepare_mapping": True,
                    "dataset_id": str(uuid4()),
                    "source_id": str(uuid4()),
                    "context": {"turn_id": str(turn.id), "conversation_id": str(chat.id)},
                }
            )
        assert len(network) == (0 if used == 12 else 1)
        if used == 12:
            assert store.get_turn(turn.id).run_id is None
            assert any(event.payload.get("error_code") == "MODEL_REQUEST_BUDGET_EXCEEDED"
                       for event in store.list_events(chat.id) if event.kind == "run.updated")
        else:
            assert (store.get_turn(turn.id).run_id is None) is cancel
            assert (
                store._db.execute(
                    "SELECT purpose FROM harness_attempts WHERE turn_id=? ORDER BY ordinal DESC",
                    (str(turn.id),),
                ).fetchone()[0]
                == "plan"
            )


def test_persistent_guard_and_all_purposes_share_budget(tmp_path):
    path = tmp_path / "w.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        for purpose in ("route", "chat", "compact", "plan", "knowledge", "repair",
                                "route", "chat", "compact", "plan", "knowledge", "chat"):
            store.harness.reserve_request(turn.id, {}, purpose=purpose)
        for _ in range(2):
            store.harness.progress(turn.id, "lookup", '{"a":1}', "r1")
    with WorkbenchStore(path) as store:
        with pytest.raises(ValueError, match="MODEL_REQUEST_BUDGET_EXCEEDED"):
            store.harness.reserve_request(turn.id, {}, purpose="chat")
        with pytest.raises(HarnessLimitError, match="NO_PROGRESS"):
            store.harness.progress(turn.id, "lookup", '{"a":1}', "r1")


def test_all_entry_purposes_stop_before_thirteenth_http_including_jev(tmp_path):
    wire = []

    def transport(request):
        wire.append(request.url.path)
        if "chat/completions" not in request.url.path:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "id": "fixture",
                "object": "chat.completion",
                "model": "fixture",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "ok"},
                    }
                ],
            },
        )

    async def run():
        path = tmp_path / "calls.sqlite"
        with WorkbenchStore(path, harness_v2=True) as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            turn = store.begin_turn(chat.id, uuid4(), "goal", None)
            store.update_turn(turn.id, TurnStatus.RUNNING)
            async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as http:
                model = ChatOpenAI(
                    model="fixture",
                    api_key="fixture-value",
                    max_retries=0,
                    base_url="https://fixture.invalid/v1",
                    http_async_client=http,
                    callbacks=[BudgetCallback()],
                )
                jev = JevClient(httpx.MockTransport(transport))
                with budget_scope(CallBudget(store.harness, turn.id)):
                    for purpose in ("route", "chat", "compact", "plan", "knowledge", "repair",
                                "route", "chat", "compact", "plan", "knowledge", "chat"):
                        if purpose == "route":
                            with pytest.raises(JevError):
                                await jev.evaluate("jev-1", SecretStr("fixture-value"), {})
                        else:
                            with purpose_scope(purpose):
                                assert (await model.ainvoke("fixture")).content == "ok"
                    with pytest.raises(ValueError, match="MODEL_REQUEST_BUDGET_EXCEEDED"):
                        await model.ainvoke("thirteenth")
                    with pytest.raises(ValueError, match="MODEL_REQUEST_BUDGET_EXCEEDED"):
                        await jev.evaluate("jev-1", SecretStr("fixture-value"), {})
                rows = store._db.execute(
                    "SELECT purpose,outcome,ordinal FROM harness_attempts ORDER BY ordinal"
                ).fetchall()
                assert len(rows) == 12
                assert [row[2] for row in rows] == list(range(1, 13))
                assert sum(row[1] == "FAILED" for row in rows) == 2
        with (
            WorkbenchStore(path) as store,
            budget_scope(CallBudget(store.harness, turn.id)),
            pytest.raises(ValueError, match="MODEL_REQUEST_BUDGET_EXCEEDED"),
        ):
            await JevClient(httpx.MockTransport(transport)).evaluate(
                "jev-1", SecretStr("fixture-value"), {}
            )
        assert len(wire) == 12

    asyncio.run(run())
