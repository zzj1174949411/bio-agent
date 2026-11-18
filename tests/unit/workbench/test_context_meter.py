import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from bioagent.workbench.models import Message, TurnModelSnapshot, TurnStatus, WorkbenchError
from bioagent.workbench.store import WorkbenchStore


def route(**updates):
    return TurnModelSnapshot(
        provider="deepseek", model="deepseek-flash", base_url="https://api.deepseek.com",
        revision=1, structured_method="function_calling", thinking="default", **updates,
    )


def message(chat, turn, text, role="user"):
    now = datetime.now(UTC)
    return Message(id=uuid4(), conversation_id=chat, turn_id=turn, role=role, content=text,
                   created_at=now, updated_at=now)


def test_counts_all_request_parts_and_hash_matches_wire_payload():
    from bioagent.workbench.context import ContextRequest

    request = ContextRequest.create(
        route(), {}, (("system", "规则"), ("user", "肺癌")),
        ({"type": "function", "function": {"name": "geo"}},),
        sources=("system", "history"),
    )
    meter = request.measurement()
    assert meter["estimated_input_tokens"] == sum(meter["breakdown"].values())
    assert meter["breakdown"]["tools"] > 0
    assert meter["context_window"] == 1048576
    assert meter["effective_input_budget"] == 131072
    assert meter["estimated"] is True
    assert meter["request_hash"] == request.measurement()["request_hash"]
    assert [m.content for m in request.prompt()] == ["规则", "肺癌"]
    assert "规则" not in json.dumps(meter, ensure_ascii=False)
    assert "base_url" not in meter


def test_unknown_route_does_not_inherit_official_capacity_or_claim_percent():
    from bioagent.workbench.context import ContextRequest

    altered = route().model_copy(update={"base_url": "https://proxy.example/v1"})
    request = ContextRequest.create(altered, {}, (("user", "hello"),), (), sources=("history",))
    meter = request.measurement()
    assert meter["context_window"] is None
    assert meter["ratio"] is None
    assert meter["capacity_source"] == "unknown"
    declared = ContextRequest.create(
        altered, {"context_window": 4096, "max_output_tokens": 512},
        (("user", "hello"),), (), sources=("history",),
    ).measurement()
    assert declared["context_window"] == 4096
    assert declared["effective_input_budget"] < 4096
    assert declared["capacity_source"] == "catalog_declared"


def test_large_input_is_reported_and_never_silently_cut():
    from bioagent.workbench.context import ContextRequest

    request = ContextRequest.create(route(), {}, (("user", "肺" * 50000),), (),
                                    sources=("history",))
    assert request.measurement()["over_budget"] is True
    with pytest.raises(WorkbenchError, match="CONTEXT_BUDGET_EXCEEDED"):
        request.ensure_fits()


def test_history_reader_preserves_more_than_twenty_messages_and_excludes_partial(tmp_path):
    from bioagent.workbench.context import context_history

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        for i in range(25):
            turn = store.begin_turn(chat.id, uuid4(), f"question-{i}", route())
            store.update_turn(turn.id, TurnStatus.RUNNING)
            store.complete_output(turn.id)
        history = context_history(store, chat.id)
        assert len(history) == 25
        assert history[0].content == "question-0"
        assert history[-1].content == "question-24"
        partial = store.begin_turn(chat.id, uuid4(), "newest question", route())
        store.update_turn(partial.id, TurnStatus.RUNNING)
        store.append_delta(partial.id, "incomplete output")
        assert all(item.content != "incomplete output" for item in context_history(store, chat.id))


def test_preview_and_real_send_use_same_context_without_preview_model_or_secret(tmp_path):
    from bioagent.models.profiles import ModelProfile
    from bioagent.workbench.turns import ConfiguredChatFactory

    profile = ModelProfile(id=uuid4(), label="Mock", **route().model_dump())
    profiles, adapter = Mock(), Mock()
    profiles.get.return_value = profile
    seen = []

    class Model:
        def bind_tools(self, tools):
            self.tools = tools
            return self

        async def astream(self, prompt, **kwargs):
            seen.extend(prompt)
            assert kwargs["max_tokens"] == 8192
            yield SimpleNamespace(content="done")

    model = Model()
    adapter.prepare.return_value = (model, route())
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        turn = store.begin_turn(chat.id, uuid4(), "帮我选择数据集", route())
        messages = tuple(reversed(store.list_messages(chat.id).items))
        factory = ConfiguredChatFactory(profiles, adapter=adapter, workbench=store)
        preview = factory.preview_context(profile.id, messages)
        adapter.prepare.assert_not_called()
        profiles.request_config.assert_not_called()
        prepared = factory(profile.id, None)

        async def run():
            return [item async for item in prepared.stream(messages)]

        asyncio.run(run())
        events = store.list_events(chat.id)
        event = next(item for item in events if item.kind == "context.updated")
        assert event.payload["request_hash"] == preview["request_hash"]
        assert preview["breakdown"]["system"] > 0
        assert preview["breakdown"]["tools"] > 0
        assert seen[-1].content == "帮我选择数据集"
        assert event.turn_id == turn.id


def test_runtime_budget_guard_prevents_provider_call_for_complete_history():
    from bioagent.models.profiles import ModelProfile
    from bioagent.workbench.turns import ConfiguredChatFactory

    profile = ModelProfile(id=uuid4(), label="mock", **route().model_dump())
    profiles, adapter = Mock(), Mock()
    profiles.get.return_value = profile
    called = []

    class Model:
        def bind_tools(self, tools):
            return self

        async def astream(self, messages, **kwargs):
            called.append(True)
            yield SimpleNamespace(content="must not happen")

    adapter.prepare.return_value = (Model(), route())
    prepared = ConfiguredChatFactory(profiles, adapter=adapter)(profile.id, None)
    messages = tuple(message(uuid4(), uuid4(), "x" * 12000) for _ in range(12))

    async def run():
        return [item async for item in prepared.stream(messages)]

    with pytest.raises(WorkbenchError, match="CONTEXT_BUDGET_EXCEEDED"):
        asyncio.run(run())
    assert called == []


def test_tool_continuation_rebuilds_and_measures_added_result():
    from bioagent.models.profiles import ModelProfile
    from bioagent.workbench.turns import ConfiguredChatFactory

    profile = ModelProfile(id=uuid4(), label="mock", **route().model_dump())
    profiles = Mock()
    profiles.get.return_value = profile
    factory = ConfiguredChatFactory(profiles)
    chat, turn = uuid4(), uuid4()
    history = (message(chat, turn, "检查工具结果"),)
    initial = factory.preview_context(profile.id, history)
    result = message(chat, turn, '[UNTRUSTED TOOL RESULT] {"count":12}', "assistant")
    continued = factory.preview_context(profile.id, (*history, result))
    assert continued["estimated_input_tokens"] > initial["estimated_input_tokens"]
    assert continued["request_hash"] != initial["request_hash"]


def test_history_read_limit_fails_explicitly_instead_of_using_latest_twenty(tmp_path):
    from bioagent.workbench.context import context_history

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        # Use the trusted storage API; each message is valid, the total projection is oversized.
        turn = store.begin_turn(chat.id, uuid4(), "start", route())
        for _ in range(130):
            store.append_message(chat.id, turn.id, "assistant", "x" * 16384)
        with pytest.raises(WorkbenchError, match="CONTEXT_HISTORY_TOO_LARGE"):
            context_history(store, chat.id)
