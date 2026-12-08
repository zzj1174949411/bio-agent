import asyncio
import json
from dataclasses import replace
from uuid import uuid4

import httpx
import pytest

from bioagent.models.adapters import DeepSeekProtocolChat
from bioagent.workbench.context import ContextRequest
from bioagent.workbench.harness.contracts import (
    AssistantStep,
    Observation,
    ProtocolMessage,
    ToolCall,
)
from bioagent.workbench.harness.memory import TaskMemory
from bioagent.workbench.harness.protocol import validate_history
from bioagent.workbench.models import TurnModelSnapshot, TurnStatus
from bioagent.workbench.store import WorkbenchStore


def test_evidence_pages_are_bounded_bound_to_chat_and_validate_original(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        other = store.create_conversation(chat.project_id, "other")
        turn = store.begin_turn(chat.id, uuid4(), "中文" * 2500, None)
        message = store.list_messages(chat.id).items[0]
        memory = TaskMemory(store)
        reference = memory.message(chat.id, message.id)
        pieces, token = [], None
        while True:
            page = memory.read(chat.id, reference, continuation=token)
            assert len(json.dumps(page, ensure_ascii=False).encode()) <= 16 * 1024
            assert (
                len(
                    json.dumps(
                        {"status": "SUCCEEDED", "data": json.dumps(page, ensure_ascii=False)},
                        ensure_ascii=False,
                    ).encode()
                )
                <= 16 * 1024
            )
            pieces.append(page["data"])
            token = page["continuation"]
            if token is None:
                break
        assert "".join(pieces) == message.content
        with pytest.raises(ValueError, match="EVIDENCE_INVALID"):
            memory.read(other.id, reference)
        with store._transaction() as db:
            changed = message.model_copy(update={"content": "changed"})
            db.execute(
                "UPDATE messages SET record=? WHERE id=?",
                (changed.model_dump_json(), str(message.id)),
            )
        with pytest.raises(ValueError, match="EVIDENCE_CHANGED"):
            memory.read(chat.id, reference)
        store.update_turn(turn.id, TurnStatus.RUNNING)


def test_evidence_rejects_deleted_original_chat_and_unknown_fields(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "goal", None)
        message = store.list_messages(chat.id).items[0]
        memory = TaskMemory(store)
        reference = memory.message(chat.id, message.id)
        for field in ("../../local", "https://example.invalid", "__class__"):
            with pytest.raises(ValueError, match="EVIDENCE_FIELD_INVALID"):
                memory.read(chat.id, reference, field=field)
        with pytest.raises(ValueError, match="EVIDENCE_PAGE_INVALID"):
            memory.read(chat.id, reference, continuation="not-base64")
        store.cancel_turn(turn.id)
        store.set_deleted(chat.id, conversation=True, deleted=True)
        with pytest.raises(ValueError, match="EVIDENCE_INVALID"):
            memory.read(chat.id, reference)


@pytest.mark.parametrize("concurrent", [False, True])
def test_closed_group_compaction_changes_actual_wire_and_retains_original(tmp_path, concurrent):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(
            chat.id, uuid4(), "keep AD relative to Control; require approval", None
        )
        store.update_turn(turn.id, TurnStatus.RUNNING)
        identity = store.harness.reserve_request(turn.id, {})
        step = AssistantStep(
            tool_calls=(ToolCall(id="a", name="lookup", arguments_json="{}"),),
            actions_json=('{"kind":"lookup"}',),
            provider_state_json=json.dumps({"reasoning_content": "opaque" * 1200}),
        )
        store.harness.settle_step(identity, step)
        store.harness.start_call(identity, "a", effect="read_only")
        store.harness.observe(
            identity,
            "a",
            Observation(status="SUCCEEDED", content=json.dumps({"rows": list(range(1000))})),
        )
        messages = (
            ProtocolMessage(role="user", content="keep AD relative to Control; require approval"),
            *store.harness.history(turn.id),
        )
        snapshot = TurnModelSnapshot(
            provider="deepseek",
            model="fixture",
            base_url="https://fixture.invalid/v1",
            thinking="enabled",
            revision=1,
            structured_method="function_calling",
        )
        request = ContextRequest.create(
            snapshot,
            {"context_window": 32000},
            tuple((m.role, m.content) for m in messages),
            (),
            sources=tuple("history" for _ in messages),
        )
        request = replace(request, protocol_messages=messages)
        memory = TaskMemory(store)
        if concurrent:
            original = memory.project

            def race(request, record):
                result = original(request, record)
                store.harness.reserve_request(turn.id, {}, purpose="repair")
                return result

            memory.project = race
            with pytest.raises(ValueError, match="COMPACTION_SOURCE_CHANGED"):
                memory.compact(chat.id, request, turn_id=turn.id)
            assert store._db.execute("SELECT count(*) FROM harness_compactions").fetchone()[0] == 0
            return
        summary = memory.compact(chat.id, request, turn_id=turn.id)
        reduced = memory.apply(chat.id, request)
        assert summary["after_tokens"] < summary["before_tokens"]
        assert reduced.measurement()["request_hash"] != request.measurement()["request_hash"]
        validate_history(reduced.protocol_messages)
        sent = []

        async def wire():
            def respond(req):
                sent.append(json.loads(req.content))
                return httpx.Response(
                    200,
                    json={
                        "id": "fixture",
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

            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
                model = DeepSeekProtocolChat(
                    model="fixture",
                    api_key="fixture-value",
                    max_retries=0,
                    http_async_client=http,
                    base_url=snapshot.base_url,
                )
                await model.ainvoke(reduced.prompt())

        asyncio.run(wire())
        assert len(sent) == 1
        assert "opaque" not in json.dumps(sent)
        assert not any(m.get("tool_calls") or m["role"] == "tool" for m in sent[0]["messages"])
        assert "keep AD relative to Control; require approval" in json.dumps(sent)
        reference = json.loads(reduced.protocol_messages[-1].content)["historical_tool_group"][
            "evidence_id"
        ]
        page = memory.read(chat.id, reference, field="observations")
        assert "rows" in page["data"]
        assert (
            "opaque"
            in store._db.execute(
                "SELECT record FROM harness_steps WHERE id=?", (identity,)
            ).fetchone()[0]
        )
        with pytest.raises(ValueError, match="COMPACTION_ALREADY_ATTEMPTED"):
            memory.compact(chat.id, reduced, turn_id=turn.id)
