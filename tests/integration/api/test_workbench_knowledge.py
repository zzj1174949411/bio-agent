import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.knowledge.answers import AnswerService
from bioagent.knowledge.store import KnowledgeError
from bioagent.workbench.actions import parse_action
from bioagent.workbench.models import TurnModelSnapshot
from bioagent.workbench.services import PlanningServices
from bioagent.workbench.store import WorkbenchStore
from bioagent.workbench.turns import PreparedChat, TurnService

sys.path.insert(0, str(Path(__file__).parents[2] / "unit" / "knowledge"))
from test_retrieval import engine, prepared  # noqa: E402, F401


def test_fixed_revision_never_silently_retrieves_rebuilt_or_new_documents(engine):  # noqa: F811
    engine, doc = engine
    engine.build(doc["id"])
    fixed = engine.snapshot([doc["base_id"]])
    assert engine.search("untrusted", [doc["base_id"]], fixed=fixed).items
    engine.build(doc["id"])
    with pytest.raises(KnowledgeError, match="EVIDENCE_STALE"):
        engine.search("untrusted", [doc["base_id"]], fixed=fixed)


def test_knowledge_action_has_no_model_selectable_scope():
    assert parse_action({"kind": "knowledge_ask", "question": "What does the paper say?"})
    with pytest.raises(ValueError):
        parse_action({"kind": "knowledge_ask", "question": "q", "knowledge_base_ids": [uuid4()]})
    for field in ("mode", "path", "wiki_generation"):
        with pytest.raises(ValueError):
            parse_action({"kind": "knowledge_ask", "question": "q", field: "hybrid"})


def test_detached_knowledge_binds_parent_budget_explicitly(engine, tmp_path):  # noqa: F811
    import httpx
    from langchain_openai import ChatOpenAI

    from bioagent.knowledge.retrieval_models import AskRequest
    from bioagent.models.call_budget import BudgetCallback, CallBudget, budget_scope
    from bioagent.models.profiles import ModelSnapshot
    from bioagent.workbench.models import TurnStatus

    engine, doc = engine
    engine.build(doc["id"])
    wire = []
    snapshot = ModelSnapshot(
        provider="openai_compatible",
        model="fixture",
        revision=1,
        base_url="https://fixture.invalid/v1",
        thinking="disabled",
        structured_method="function_calling",
    )

    def respond(request):
        payload = json.loads(request.content)
        wire.append(payload)
        evidence = json.loads(payload["messages"][-1]["content"])["evidence"]
        answer = json.dumps(
            {"answer": "fixture answer", "citations": [hit["chunk_id"] for hit in evidence]}
        )
        return httpx.Response(
            200,
            json={
                "id": "fixture",
                "model": "fixture",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": answer},
                    }
                ],
            },
        )

    async def scenario():
        with WorkbenchStore(tmp_path / "budget.sqlite", harness_v2=True) as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            turn = store.begin_turn(chat.id, uuid4(), "goal", None)
            store.update_turn(turn.id, TurnStatus.RUNNING)
            other_chat = store.create_conversation(chat.project_id, "unrelated")
            other = store.begin_turn(other_chat.id, uuid4(), "unrelated", None)
            store.update_turn(other.id, TurnStatus.RUNNING)
            for _ in range(11):
                store.harness.reserve_request(turn.id, {})
            answers = AnswerService(engine, SimpleNamespace(), SimpleNamespace())
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
                model = ChatOpenAI(
                    model="fixture",
                    api_key="fixture-value",
                    max_retries=0,
                    base_url=snapshot.base_url,
                    http_async_client=http,
                    callbacks=[BudgetCallback()],
                )
                for expected in ("COMPLETED", "FAILED"):
                    # Deliberately inherit the wrong context. The explicit parent wins.
                    with budget_scope(CallBudget(store.harness, other.id)):
                        task = await answers.submit(
                            AskRequest(
                                question="untrusted",
                                knowledge_base_ids=(UUID(doc["base_id"]),),
                                model_profile_id=uuid4(),
                            ),
                            model=model,
                            snapshot=snapshot,
                            parent_budget=CallBudget(store.harness, turn.id),
                        )
                    for _ in range(500):
                        task = answers.get(str(task.id))
                        if task.status in {"COMPLETED", "FAILED"}:
                            break
                        await asyncio.sleep(.01)
                    assert task.status == expected, task
                    if expected == "FAILED":
                        assert task.error_code == "MODEL_REQUEST_BUDGET_EXCEEDED"
                assert len(wire) == 1
                assert (
                    store._db.execute(
                        "SELECT count(*) FROM harness_attempts WHERE turn_id=?", (str(other.id),)
                    ).fetchone()[0]
                    == 0
                )
                rows = store._db.execute(
                    "SELECT purpose FROM harness_attempts WHERE turn_id=?", (str(turn.id),)
                ).fetchall()
                assert len(rows) == 12 and rows[-1][0] == "knowledge"
            await answers.close()

    asyncio.run(scenario())


def test_native_knowledge_completion_waits_for_persisted_observation(engine, tmp_path):  # noqa: F811
    from bioagent.workbench.actions import KnowledgeAskAction
    from bioagent.workbench.harness.contracts import AssistantStep, ToolCall
    from bioagent.workbench.knowledge import WorkbenchKnowledge
    from bioagent.workbench.models import TurnStatus
    from bioagent.workbench.tool_loop import ToolLoop

    engine, doc = engine
    engine.build(doc["id"])
    snapshot = TurnModelSnapshot(
        provider="openai_compatible",
        model="fixture",
        revision=1,
        base_url="https://fixture.invalid/v1",
        thinking="disabled",
        structured_method="function_calling",
    )

    class Crash(BaseException):
        pass

    class Model:
        async def ainvoke(self, messages):
            evidence = json.loads(messages[-1].content)["evidence"]
            return SimpleNamespace(content=json.dumps({"answer": "fixture", "citations": [
                hit["chunk_id"] for hit in evidence]}))

    async def scenario():
        with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            turn = store.begin_turn(
                chat.id,
                uuid4(),
                "untrusted",
                snapshot,
                profile_id=uuid4(),
                knowledge_base_ids=(UUID(doc["base_id"]),),
                knowledge_revisions=engine.snapshot([doc["base_id"]]),
            )
            store.update_turn(turn.id, TurnStatus.RUNNING)
            answers = AnswerService(engine, SimpleNamespace(), SimpleNamespace())
            bridge = WorkbenchKnowledge(store, answers)

            async def stream(messages):
                identity = store.harness.reserve_request(turn.id, {})
                step = AssistantStep(
                    step_id=identity,
                    tool_calls=(
                        ToolCall(
                            id="a", name="knowledge_ask", arguments_json='{"question":"untrusted"}'
                        ),
                    ),
                    actions_json=('{"kind":"knowledge_ask","question":"untrusted"}',),
                )
                store.harness.settle_step(identity, step)
                yield step

            def crash(*args):
                raise Crash()

            store.harness.observe = crash
            loop = ToolLoop(SimpleNamespace(available_tools=lambda: ()),
                SimpleNamespace(enabled_directory=lambda: ()), workbench=store)
            with pytest.raises(Crash):
                await loop.run(
                    stream,
                    store.context_messages(chat.id),
                    conversation_id=str(chat.id),
                    turn_id=str(turn.id),
                    on_action=lambda action: bridge.run(
                        turn,
                        KnowledgeAskAction(kind="knowledge_ask", question="untrusted"),
                        Model(),
                    ),
                )
            assert store.get_turn(turn.id).status == TurnStatus.RUNNING
            await answers.close()
        with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as reopened:
            from bioagent.workbench.harness.protocol import validate_history
            from bioagent.workbench.turns import TurnService

            def forbidden(*args):
                pytest.fail("completed knowledge must not resample or resubmit")

            service = TurnService(
                reopened,
                forbidden,
                services=PlanningServices(knowledge=WorkbenchKnowledge(reopened, answers)),
            )
            await service.start()
            recovered = reopened.get_turn(turn.id)
            request = uuid4()
            finished = await service.resume(turn.id, recovered.recovery_revision, request)
            assert finished.status == TurnStatus.COMPLETED
            validate_history(reopened.harness.history(turn.id))
            assert all(not message.partial for message in reopened.list_messages(chat.id).items)
            assert await service.resume(turn.id, recovered.recovery_revision, request) == finished
            await service.close()

    asyncio.run(scenario())


def test_chat_mode_and_wiki_are_frozen_at_submission_and_persisted(tmp_path):
    from bioagent.knowledge.retrieval_models import WikiSnapshot

    base, revision, generation, page = uuid4(), uuid4(), uuid4(), uuid4()
    frozen_wiki = (WikiSnapshot(base_id=base, generation=generation, page_ids=(page,)),)
    snapshot = TurnModelSnapshot(
        provider="ollama", model="mock", base_url="http://localhost:11434", revision=1,
        thinking="default", structured_method="function_calling",
    )

    async def stream(messages):
        yield "ordinary chat"

    async def scenario():
        path = tmp_path / "wb.sqlite"
        with WorkbenchStore(path) as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            assert chat.knowledge_mode == "rag"
            store.set_knowledge_selection(chat.id, (base,), mode="hybrid")
            service = TurnService(
                store,
                lambda *_: PreparedChat(snapshot, stream),
                services=PlanningServices(
                    knowledge=SimpleNamespace(
                        snapshot=lambda _: (revision,),
                        wiki_snapshot=lambda _: frozen_wiki,
                    )
                ),
            )
            await service.start()
            turn = await service.submit(chat.id, uuid4(), "question", uuid4())
            store.set_knowledge_selection(chat.id, (), mode="rag")
            assert turn.knowledge_mode == "hybrid"
            assert turn.knowledge_wiki_snapshot == frozen_wiki
            assert turn.knowledge_base_ids == (base,)
            assert turn.knowledge_revisions == (revision,)
            await service.close()
        with WorkbenchStore(path) as store:
            assert store.get_conversation(chat.id).knowledge_mode == "rag"
            assert store.get_turn(turn.id).knowledge_wiki_snapshot == frozen_wiki

    asyncio.run(scenario())


def test_pre_knowledge_json_records_restore_with_empty_defaults(tmp_path):
    path = tmp_path / "legacy.sqlite"
    with WorkbenchStore(path) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "legacy question", None)
        for table in ("conversations", "turns", "messages"):
            for row in store._db.execute(f"SELECT id,record FROM {table}").fetchall():
                record = json.loads(row["record"])
                for field in tuple(record):
                    if "knowledge" in field or "evidence_bundle" in field:
                        del record[field]
                store._db.execute(
                    f"UPDATE {table} SET record=? WHERE id=?", (json.dumps(record), row["id"])
                )
    with WorkbenchStore(path) as store:
        assert store.get_conversation(chat.id).selected_knowledge_base_ids == ()
        restored = store.get_turn(turn.id)
        assert restored.knowledge_base_ids == restored.knowledge_revisions == ()
        assert restored.frozen_evidence_bundle_ids == ()
        assert store.get_conversation(chat.id).selected_evidence_bundle_ids == ()
        assert restored.knowledge_ask_id is None
        assert store.list_messages(chat.id).items[0].knowledge_ask_id is None


def test_chat_knowledge_routes_require_owner_and_validate_selected_library(tmp_path):
    settings = Settings(
        _env_file=None,
        deepseek_api_key=None,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    )
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        project = client.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = client.post(
            "/api/v1/workbench/conversations", json={"project_id": project["id"], "title": "c"}
        ).json()
        prefix = f"/api/v1/workbench/conversations/{chat['id']}"
        base = client.post("/api/v1/knowledge/bases", json={"name": "empty"}).json()
        selected = client.patch(prefix, json={"selected_knowledge_base_ids": [base["id"]]})
        assert selected.status_code == 200
        assert selected.json()["selected_knowledge_base_ids"] == [base["id"]]
        changed = client.patch(prefix, json={"knowledge_mode": "hybrid"})
        assert changed.status_code == 200
        assert changed.json()["knowledge_mode"] == "hybrid"
        assert changed.json()["selected_knowledge_base_ids"] == [base["id"]]
        assert client.patch(prefix, json={"knowledge_mode": "wiki"}).status_code == 422
        invalid = client.patch(prefix, json={"selected_knowledge_base_ids": [str(uuid4())]})
        assert invalid.status_code == 404
        client.cookies.clear()
        for suffix in ["knowledge", "knowledge/events", f"evidence/{uuid4()}/pdf"]:
            response = client.get(f"{prefix}/turns/{uuid4()}/{suffix}")
            assert response.status_code == 404
            assert response.json()["detail"]["code"] == "TURN_NOT_FOUND"


def test_chat_freezes_selection_and_model_and_revokes_history(engine, tmp_path):  # noqa: F811
    from bioagent.workbench.knowledge import WorkbenchKnowledge

    engine, doc = engine
    engine.build(doc["id"])
    fixed = TurnModelSnapshot(
        provider="ollama",
        model="frozen",
        base_url="http://localhost:11434",
        revision=1,
        thinking="default",
        structured_method="function_calling",
    )
    profile = uuid4()
    gate = asyncio.Event()

    class MockModel:
        async def ainvoke(self, messages):
            evidence = json.loads(messages[-1].content)["evidence"]
            return SimpleNamespace(
                content=json.dumps(
                    {"answer": "trusted answer", "citations": [hit["chunk_id"] for hit in evidence]}
                )
            )

    async def stream(messages):
        await gate.wait()
        yield "unverified literature preamble must not be published"
        yield {"kind": "knowledge_ask", "question": "untrusted text"}

    async def scenario():
        with WorkbenchStore(tmp_path / "wb.sqlite") as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            store.set_knowledge_selection(chat.id, (UUID(doc["base_id"]),))
            answers = AnswerService(engine, SimpleNamespace(), SimpleNamespace())
            bridge = WorkbenchKnowledge(store, answers)
            service = TurnService(
                store,
                lambda *_: PreparedChat(fixed, stream, answer_model=MockModel()),
                services=PlanningServices(knowledge=bridge),
            )
            await service.start()
            turn = await service.submit(chat.id, uuid4(), "question", profile)
            store.set_knowledge_selection(chat.id, ())
            gate.set()
            for _ in range(200):
                turn = store.get_turn(turn.id)
                if turn.status in {"COMPLETED", "FAILED"}:
                    break
                await asyncio.sleep(0.01)
            assert turn.status == "COMPLETED", turn.error_code
            task = bridge.task(chat.id, turn.id)
            assert task.snapshot.model == "frozen" and task.answer == "trusted answer"
            other = store.create_conversation(chat.project_id, "other")
            with pytest.raises(ValueError, match="KNOWLEDGE_TURN_MISMATCH"):
                bridge.task(other.id, turn.id)
            engine.build(doc["id"])
            assert bridge.task(chat.id, turn.id).error_code == "EVIDENCE_STALE"
            assert not any(e.kind == "answer.delta" for e in answers.events(str(task.id), 0))
            assert "trusted answer" not in str(store.list_messages(chat.id))
            assert "trusted answer" not in str(store.list_events(chat.id))
            assert "unverified literature preamble" not in str(store.list_messages(chat.id))
            await service.close()
            await answers.close()

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["cancel", "rebuild_before_action"])
def test_knowledge_turn_cancellation_and_queued_snapshot(engine, tmp_path, mode):  # noqa: F811
    from bioagent.workbench.knowledge import WorkbenchKnowledge

    engine, doc = engine
    engine.build(doc["id"])
    snapshot = TurnModelSnapshot(
        provider="ollama",
        model="mock",
        base_url="http://localhost:11434",
        revision=1,
        thinking="default",
        structured_method="function_calling",
    )

    async def scenario():
        gate, invoked = asyncio.Event(), asyncio.Event()

        class Model:
            async def ainvoke(self, messages):
                invoked.set()
                await asyncio.Event().wait()

        async def stream(messages):
            await gate.wait()
            yield {"kind": "knowledge_ask", "question": "untrusted"}

        with WorkbenchStore(tmp_path / "wb.sqlite") as store:
            chat = store.create_conversation(store.create_project("p").id, "c")
            store.set_knowledge_selection(chat.id, (UUID(doc["base_id"]),))
            answers = AnswerService(engine, SimpleNamespace(), SimpleNamespace())
            bridge = WorkbenchKnowledge(store, answers)
            service = TurnService(
                store,
                lambda *_: PreparedChat(snapshot, stream, answer_model=Model()),
                services=PlanningServices(knowledge=bridge),
            )
            await service.start()
            try:
                turn = await service.submit(chat.id, uuid4(), "question", uuid4())
                if mode == "rebuild_before_action":
                    engine.build(doc["id"])
                gate.set()
                if mode == "cancel":
                    await asyncio.wait_for(invoked.wait(), 5)
                    await service.cancel(turn.id)
                for _ in range(200):
                    current = store.get_turn(turn.id)
                    if mode == "cancel" and bridge.task(chat.id, turn.id).status == "CANCELLED":
                        break
                    if mode != "cancel" and current.status == "FAILED":
                        break
                    await asyncio.sleep(0.01)
                current = store.get_turn(turn.id)
                if mode == "cancel":
                    assert current.status == "CANCELLED"
                    task = bridge.task(chat.id, turn.id)
                    assert task.status == "CANCELLED" and task.answer is None
                    assert not any(
                        e.kind == "answer.delta" for e in answers.events(str(task.id), 0)
                    )
                else:
                    assert current.error_code == "EVIDENCE_STALE"
                    assert not invoked.is_set() and current.knowledge_ask_id is None
            finally:
                await service.close()
                await answers.close()

    asyncio.run(scenario())
