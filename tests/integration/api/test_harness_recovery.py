"""Restart the normal application against the same durable workbench database."""

import json
import time
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.extensions.models import HttpConfig, McpCallResult, McpServerConfig, McpTool
from bioagent.workbench.harness.contracts import AssistantStep, Observation, ToolCall
from bioagent.workbench.harness.protocol import validate_history
from bioagent.workbench.models import TurnModelSnapshot, TurnStatus
from bioagent.workbench.turns import PreparedChat


@pytest.mark.parametrize("background_first", [True, False])
def test_response_and_geo_background_claim_are_serialized(tmp_path, monkeypatch, background_first):
    from threading import Event, Thread

    from bioagent.workbench.models import WorkbenchError

    snapshot = TurnModelSnapshot(provider="openai_compatible", model="fixture", revision=1,
        base_url="https://fixture.invalid/v1", thinking="disabled",
        structured_method="function_calling")
    samples = []

    async def stream(messages):
        samples.append(1)
        store = app.state.dependencies.workbench
        identity = store.harness.reserve_request(turn.id, {})
        step = AssistantStep(step_id=identity, content="continued")
        store.harness.settle_step(identity, step)
        yield step

    app = create_app(Settings(_env_file=None, harness_v2=True, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "w.sqlite"), {
            "graph": object(), "planner": object(), "executor": object(),
            "chat_model_factory": lambda *_: PreparedChat(snapshot, stream),
            "readiness": lambda: True})
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        api.headers["X-CSRF-Token"] = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        store = app.state.dependencies.workbench
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", snapshot, profile_id=uuid4())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        waiting = store.require_input(turn.id, "confirm mapping")
        pending = waiting.pending_input
        before = store.list_messages(chat.id).items
        checked, claimed = Event(), Event()
        outcomes = []
        original = store.accept_response

        def accept(*args, **kwargs):
            # TurnService has returned from its final outside-transaction check.
            if not background_first:
                accepted = original(*args, **kwargs)
            checked.set()
            assert claimed.wait(5), "background thread did not reach its claim"
            return original(*args, **kwargs) if background_first else accepted

        def background():
            try:
                assert checked.wait(5), "response did not reach the transaction boundary"
                store.harness.begin_background(turn.id)
                outcomes.append("STARTED")
            except WorkbenchError as error:
                outcomes.append(error.code)
            finally:
                claimed.set()

        monkeypatch.setattr(store, "accept_response", accept)
        thread = Thread(target=background)
        thread.start()
        response = api.post(f"/api/v1/workbench/turns/{turn.id}/responses", json={
            "request_id": str(pending.request_id), "revision": pending.revision,
            "action": "clarify", "value": "confirmed"})
        thread.join(5)
        assert not thread.is_alive()
        if background_first:
            assert outcomes == ["STARTED"]
            assert response.status_code == 409, response.text
            assert response.json()["detail"]["code"] == "OUTCOME_UNKNOWN"
            saved = store.get_turn(turn.id)
            assert saved.status == TurnStatus.WAITING_USER and saved.pending_input == pending
            assert store.list_messages(chat.id).items == before
            assert samples == []
        else:
            assert outcomes == ["HARNESS_TURN_NOT_WAITING"]
            assert response.status_code == 202, response.text
            with store._lock:
                runtime = store._db.execute(
                    "SELECT background_intent FROM harness_runtime WHERE turn_id=?",
                    (str(turn.id),)).fetchone()
            assert runtime is None or runtime[0] is None


@pytest.mark.parametrize("mode", ["valid", "expired", "changed", "unknown", "budget", "deny",
                                  "clarify_unknown", "time", "no_progress", "background_started",
                                  "background_unknown", "plan_unknown"])
def test_mcp_approval_survives_restart_but_stale_authority_never_executes(
    tmp_path, mode, monkeypatch
):
    from datetime import UTC, datetime, timedelta

    calls = []
    samples = []
    current = {}
    snapshot = TurnModelSnapshot(
        provider="openai_compatible",
        model="fixture",
        base_url="https://fixture.invalid/v1",
        revision=1,
        structured_method="function_calling",
        thinking="disabled",
    )

    class Client:
        async def call_tool(self, *args, **kwargs):
            calls.append(args)
            return McpCallResult(content=("ok",))

        async def close(self):
            pass

    async def stream(messages):
        samples.append(1)
        store = current["app"].state.dependencies.workbench
        identity = store.harness.reserve_request(turn.id, {})
        step = AssistantStep(step_id=identity, content="approved tool completed")
        store.harness.settle_step(identity, step)
        yield step

    settings = Settings(
        _env_file=None,
        harness_v2=True,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "w.sqlite",
        local_allowed_hosts=("127.0.0.1", "localhost"),
    )

    def app():
        return create_app(
            settings,
            {
                "graph": object(),
                "planner": object(),
                "executor": object(),
                "chat_model_factory": lambda *_: PreparedChat(snapshot, stream),
                "mcp_client": Client(),
                "readiness": lambda: True,
            },
        )

    first = app()
    with TestClient(first, base_url="http://127.0.0.1:8000"):
        store = first.state.dependencies.workbench
        gateway = first.state.dependencies.gateway
        chat = store.create_conversation(store.create_project("p").id, "c")
        dataset = uuid4()
        turn = store.begin_turn(chat.id, uuid4(), "goal", snapshot, profile_id=uuid4(),
                                dataset_ids=(dataset,))
        store.update_turn(turn.id, TurnStatus.RUNNING)
        server = McpServerConfig(
            id=uuid4(),
            label="fixture",
            transport="http",
            http=HttpConfig(endpoint="https://fixture.invalid/mcp"),
        )
        descriptor = gateway.register_tools(
            server, (McpTool(name="write", input_schema={"type": "object"}),)
        )[0]
        identity = store.harness.reserve_request(turn.id, {})
        action = {"kind": "mcp_call", "tool_name": descriptor.qualified_name, "arguments": {}}
        step = AssistantStep(
            tool_calls=(
                ToolCall(
                    id="a",
                    name="mcp_call",
                    arguments_json=json.dumps(
                        {"tool_name": descriptor.qualified_name, "arguments": {}}
                    ),
                ),
            ),
            actions_json=(json.dumps(action),),
        )
        store.harness.settle_step(identity, step)
        if mode != "plan_unknown":
            store.harness.start_call(
                identity, "a", capability_revision=descriptor.capability_revision
            )
        approval = gateway.request_approval(
            conversation_id=str(chat.id),
            turn_id=str(turn.id),
            qualified_tool_name=descriptor.qualified_name,
            arguments={},
            now=datetime.now(UTC) - timedelta(minutes=11) if mode == "expired" else None,
        )
        payload = {
            key: approval[key]
            for key in (
                "call_id",
                "approval_id",
                "qualified_name",
                "capability_revision",
                "arguments_hash",
            )
        }
        if mode not in {"unknown", "deny", "clarify_unknown", "plan_unknown"}:
            store.harness.wait_call(identity, "a")
        if mode == "budget":
            for _ in range(11):
                store.harness.reserve_request(turn.id, {})
        store.update_turn_progress(turn.id, pending_tool_call=payload)
        waiting = store.require_input(turn.id, "clarify this" if mode == "clarify_unknown"
                                      else "TOOL_APPROVAL:" + json.dumps(payload))
        if mode.startswith("background_"):
            with store._transaction() as db:
                db.execute(
                    "INSERT INTO harness_runtime(turn_id,background_intent) VALUES (?,?)",
                    (str(turn.id), "STARTED" if mode.endswith("started") else "OUTCOME_UNKNOWN"),
                )
        if mode == "plan_unknown":
            import asyncio

            from bioagent.workbench.actions import PlanAnalysisAction

            store.accept_response(turn.id, waiting.pending_input.request_id,
                                  waiting.pending_input.revision, "compare groups")
            store.update_turn(turn.id, TurnStatus.RUNNING)
            store.harness.start_call(
                identity, "a", capability_revision=descriptor.capability_revision
            )
            created = []

            def create_run(**kwargs):
                created.append(str(uuid4()))
                return created[-1]

            monkeypatch.setattr(
                first.state.dependencies.analysis_service, "create_run", create_run
            )
            asyncio.run(
                first.state.dependencies.turn_service._run_plan_action(
                    store.get_turn(turn.id),
                    PlanAnalysisAction(
                        kind="plan_analysis", dataset_id=dataset, goal="compare groups"
                    ),
                )
            )
            waiting = store.get_turn(turn.id)
            assert len(created) == 1 and str(waiting.run_id) == created[0]
            assert waiting.pending_input is not None
        if mode == "time":
            store.update_turn_progress(turn.id, active_seconds=120)
        if mode == "no_progress":
            from bioagent.workbench.harness.budget import HarnessLimitError

            for _ in range(2):
                store.harness.progress(turn.id, "lookup", "{}", "unchanged")
            with pytest.raises(HarnessLimitError):
                store.harness.progress(turn.id, "lookup", "{}", "unchanged")
        if mode == "changed":
            gateway.register_tools(
                server.model_copy(update={"revision": 2}),
                (McpTool(name="write", input_schema={"type": "object"}),),
            )
    second = app()
    current["app"] = second
    with TestClient(second, base_url="http://127.0.0.1:8000") as api:
        api.headers["X-CSRF-Token"] = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        restored = second.state.dependencies.extension_store.get_approval(str(approval["call_id"]))
        assert restored["revoked_at"] is None
        pending = waiting.pending_input
        response = api.post(
            f"/api/v1/workbench/turns/{turn.id}/responses",
            json={
                "request_id": str(pending.request_id),
                "revision": pending.revision,
                "action": "clarify",
                "value": "deny" if mode == "deny" else "approve",
            },
        )
        if mode in {"unknown", "budget", "clarify_unknown", "time", "no_progress",
                    "background_started", "background_unknown", "plan_unknown"}:
            assert response.status_code == 409, response.text
            assert response.json()["detail"]["code"] == {
                "unknown": "OUTCOME_UNKNOWN", "clarify_unknown": "OUTCOME_UNKNOWN",
                "budget": "MODEL_REQUEST_BUDGET_EXCEEDED", "time": "TURN_BUDGET_EXCEEDED",
                "no_progress": "NO_PROGRESS", "background_started": "OUTCOME_UNKNOWN",
                "background_unknown": "OUTCOME_UNKNOWN", "plan_unknown": "OUTCOME_UNKNOWN"}[mode]
            assert second.state.dependencies.extension_store.get_approval(
                str(approval["call_id"]))["decision"] == "PENDING"
            assert samples == []
            if mode == "plan_unknown":
                assert len(created) == 1
            saved = second.state.dependencies.workbench.get_turn(turn.id)
            assert saved.status == TurnStatus.WAITING_USER
            assert saved.pending_input == pending
        elif mode == "deny":
            assert response.status_code == 202, response.text
            assert response.json()["status"] == "CANCELLED"
            assert samples == []
            denied = second.state.dependencies.extension_store.get_approval(
                str(approval["call_id"])
            )
            assert denied["revoked_at"] is not None and denied["decision"] == "PENDING"
        elif mode == "expired":
            assert response.status_code == 410, response.text
        else:
            assert response.status_code == 202, response.text
            for _ in range(300):
                saved = second.state.dependencies.workbench.get_turn(turn.id)
                if saved.status in {TurnStatus.COMPLETED, TurnStatus.FAILED}:
                    break
                time.sleep(0.01)
            assert saved.status == (TurnStatus.COMPLETED if mode == "valid" else TurnStatus.FAILED)
        assert len(calls) == (1 if mode == "valid" else 0)


@pytest.mark.parametrize(
    "window",
    ["reserved", "before_intent", "after_effect", "after_result", "approval", "before_publish"],
)
def test_normal_resume_api_reopens_six_crash_windows(tmp_path, window):
    network = []
    snapshot = TurnModelSnapshot(
        provider="openai_compatible",
        model="fixture",
        base_url="https://fixture.invalid/v1",
        revision=1,
        structured_method="function_calling",
        thinking="disabled",
    )

    def respond(request):
        network.append(json.loads(request.content))
        chunk = {
            "id": "fixture",
            "model": "fixture",
            "choices": [
                {
                    "index": 0,
                    "delta": {"role": "assistant", "content": "resumed answer"},
                    "finish_reason": "stop",
                }
            ],
        }
        return httpx.Response(
            200,
            text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
            headers={"content-type": "text/event-stream"},
        )

    settings = Settings(
        _env_file=None,
        harness_v2=True,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "w.sqlite",
        local_allowed_hosts=("127.0.0.1", "localhost"),
    )

    def app():
        http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        model = ChatOpenAI(
            model="fixture",
            api_key="fixture-value",
            max_retries=0,
            http_async_client=http,
            base_url=snapshot.base_url,
        )
        return create_app(
            settings,
            {
                "graph": object(),
                "planner": object(),
                "executor": object(),
                "model_adapter": SimpleNamespace(prepare=lambda *args: (model, snapshot)),
                "readiness": lambda: True,
            },
        )

    first = app()
    with TestClient(first, base_url="http://127.0.0.1:8000") as api:
        api.headers["X-CSRF-Token"] = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        profile = api.post(
            "/api/v1/model-profiles",
            json={
                "label": "fixture",
                "provider": snapshot.provider,
                "model": snapshot.model,
                "base_url": snapshot.base_url,
                "thinking": "disabled",
            },
        ).json()
        store = first.state.dependencies.workbench
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", snapshot, profile_id=UUID(profile["id"]))
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = store.harness.reserve_request(turn.id, {})
        if window != "reserved":
            record = (
                AssistantStep(content="saved answer")
                if window == "before_publish"
                else (
                    AssistantStep(
                        tool_calls=(
                            ToolCall(
                                id="call-a",
                                name="read_context_record",
                                arguments_json=json.dumps(
                                    {"message_id": str(store.list_messages(chat.id).items[0].id)}
                                ),
                            ),
                        ),
                        actions_json=(
                            json.dumps(
                                {
                                    "kind": "read_context_record",
                                    "message_id": str(store.list_messages(chat.id).items[0].id),
                                }
                            ),
                        ),
                    )
                )
            )
            store.harness.settle_step(step, record)
        if window in {"after_effect", "after_result", "approval"}:
            store.harness.start_call(step, "call-a", effect="external_write")
        if window == "after_result":
            store.harness.observe(
                step, "call-a", Observation(status="SUCCEEDED", content='{"value":"persisted"}')
            )
        if window == "approval":
            store.harness.wait_call(step, "call-a")
            store.require_input(turn.id, "scientific approval still required")
    second = app()
    with TestClient(second, base_url="http://127.0.0.1:8000") as api:
        api.headers["X-CSRF-Token"] = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        url = f"/api/v1/workbench/turns/{turn.id}"
        recovered = api.get(url).json()
        assert recovered["status"] == "WAITING_USER"
        payload = {
            "expected_revision": recovered["recovery_revision"],
            "client_request_id": str(uuid4()),
        }
        assert api.post(url + "/resume", json={**payload, "approved": True}).status_code == 422
        response = api.post(url + "/resume", json=payload)
        if window in {"after_effect", "approval"}:
            assert response.status_code == 409, response.text
            assert not network
            return
        assert response.status_code == 202, response.text
        assert api.post(url + "/resume", json=payload).status_code == 202
        for _ in range(500):
            finished = api.get(url).json()
            if finished["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.01)
        assert finished["status"] == "COMPLETED", finished
        assert len(network) == (0 if window == "before_publish" else 1)
        store = second.state.dependencies.workbench
        messages = store.list_messages(chat.id).items
        assert len([m for m in messages if m.role == "assistant"]) == 1
        validate_history(store.harness.history(turn.id))
        assert store._db.execute(
            "SELECT count(*) FROM harness_attempts WHERE turn_id=?", (str(turn.id),)
        ).fetchone()[0] == 1 + len(network)
        assert api.post(url + "/resume", json=payload).status_code == 202
        assert len(store.list_messages(chat.id).items) == len(messages)
