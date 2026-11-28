import asyncio
import contextlib
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from bioagent.workbench.models import TurnModelSnapshot, TurnStatus, WorkbenchError
from bioagent.workbench.services import PlanningServices
from bioagent.workbench.store import WorkbenchStore


def route():
    return TurnModelSnapshot(
        provider="deepseek",
        model="deepseek-flash",
        base_url="https://api.deepseek.com",
        revision=1,
        structured_method="function_calling",
        thinking="default",
    )


def seed(store, count=15):
    chat = store.create_conversation(store.create_project("RNA").id, "chat")
    for i in range(count):
        turn = store.begin_turn(chat.id, uuid4(), f"constraint-{i} " + "x" * 8000, route())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        store.complete_output(turn.id)
    return chat


def factory(store, services=None):
    from unittest.mock import Mock

    from bioagent.models.profiles import ModelProfile
    from bioagent.workbench.turns import ConfiguredChatFactory

    profiles = Mock()
    profile = ModelProfile(id=uuid4(), label="mock", **route().model_dump())
    profiles.get.return_value = profile
    return ConfiguredChatFactory(profiles, workbench=store, services=services), profile.id


class SummaryModel:
    def __init__(self, mutate=None, invalid=None):
        self.calls = 0
        self.mutate = mutate
        self.invalid = invalid

    async def astream(self, prompt, **kwargs):
        self.calls += 1
        payload = json.loads(prompt[-1].content)
        if self.mutate:
            self.mutate()
        summary = {
            key: []
            for key in ("goals", "constraints", "decisions", "references", "todos", "questions")
        }
        summary["constraints"] = [
            {"text": "constraint-0", "message_ids": [payload["messages"][0]["id"]]}
        ]
        if self.invalid == "source":
            summary["constraints"][0]["message_ids"] = [str(uuid4())]
        if self.invalid == "long":
            summary["constraints"][0]["text"] = "x" * 20000
        yield SimpleNamespace(
            content=json.dumps(summary),
            tool_calls=[],
            response_metadata={"finish_reason": "length" if self.invalid == "length" else "stop"},
        )


def compact(store, chat, model):
    from bioagent.workbench.compaction import ContextCompactor

    build, profile = factory(store)
    messages = store.context_messages(chat.id)
    return asyncio.run(
        ContextCompactor(store).compact(
            chat.id,
            messages,
            lambda items: build._request(route(), {}, items, [], [], []),
            model,
            force=True,
        )
    )


def test_compaction_preserves_originals_and_preview_uses_persisted_projection(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        original = store.context_messages(chat.id)
        model = SummaryModel()
        result = compact(store, chat, model)
        assert result["status"] == "SUCCEEDED"
        assert result["after_tokens"] < result["before_tokens"] * 0.7
        assert store.context_messages(chat.id) == original
        summary = store.compactions.summary(chat.id)
        assert summary["revision"] == 1
        assert str(original[0].id) in summary["source_ids"]
        assert len(summary["source_hash"]) == 64
        build, profile = factory(store)
        preview = build.preview_context(profile, original)
        assert preview["summary_revision"] == 1
        assert preview["breakdown"]["summary"] > 0
        assert preview["estimated_input_tokens"] < result["before_tokens"]
        assert original[-1].content in str(
            build._request(route(), {}, original, [], [], []).entries
        )
        assert model.calls == 1
    with WorkbenchStore(tmp_path / "wb") as reopened:
        assert reopened.compactions.summary(chat.id)["revision"] == 1


@pytest.mark.parametrize("invalid", ["source", "long", "length"])
def test_invalid_summary_never_publishes(tmp_path, invalid):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        with pytest.raises(WorkbenchError):
            compact(store, chat, SummaryModel(invalid=invalid))
        assert store.compactions.summary(chat.id) is None
        assert store.compactions.latest(chat.id)["status"] == "FAILED"


def test_history_change_during_call_cannot_publish(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        last = store.context_messages(chat.id)[-1]
        with pytest.raises(WorkbenchError, match="COMPACTION_CONFLICT"):
            compact(
                store,
                chat,
                SummaryModel(
                    lambda: store.append_message(chat.id, last.turn_id, "user", "new constraint")
                ),
            )
        assert store.compactions.summary(chat.id) is None


def test_restart_marks_attempt_interrupted_without_new_model_call(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        store.compactions.begin(chat.id, "request", 123)
    with WorkbenchStore(tmp_path / "wb") as store:
        store.compactions.interrupt()
        assert store.compactions.latest(chat.id)["status"] == "INTERRUPTED"
        assert store.compactions.summary(chat.id) is None


def test_tail_keeps_whole_turn_and_newest_user(tmp_path):
    from bioagent.workbench.compaction import select_prefix

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store, 3)
        turn = store.begin_turn(chat.id, uuid4(), "latest user", route())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        store.append_message(chat.id, turn.id, "assistant", "[UNTRUSTED TOOL RESULT]" + "x" * 16000)
        messages = store.context_messages(chat.id)
        prefix = select_prefix(messages, 100)
        assert all(m.turn_id != turn.id for m in prefix)
        assert messages[-2:] == tuple(m for m in messages if m not in prefix)[-2:]


@pytest.mark.parametrize("change", ["pointer", "cancel", "profile"])
def test_changed_authority_or_cancel_rejects_candidate(tmp_path, change):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        if change == "cancel":
            turn = store.begin_turn(chat.id, uuid4(), "latest", route())
            store.update_turn(turn.id, TurnStatus.RUNNING)

            def mutate():
                return store.cancel_turn(turn.id)
        elif change == "pointer":

            def mutate():
                return store.set_geo_source(chat.id, uuid4())
        else:

            def mutate():
                return store.update_conversation(
                    chat.id, selected_profile_id=uuid4(), select_profile=True
                )

        with pytest.raises(WorkbenchError, match="COMPACTION_CONFLICT"):
            compact(store, chat, SummaryModel(mutate))
        assert store.compactions.summary(chat.id) is None


def test_cancelled_model_preserves_previous_summary(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        compact(store, chat, SummaryModel())
        old = store.compactions.summary(chat.id)
        for i in range(8):
            t = store.begin_turn(chat.id, uuid4(), str(i) + "y" * 8000, route())
            store.update_turn(t.id, TurnStatus.RUNNING)
            store.complete_output(t.id)

        def cancel():
            raise asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            compact(store, chat, SummaryModel(cancel))
        assert store.compactions.summary(chat.id) == old
        assert store.compactions.latest(chat.id)["status"] == "CANCELLED"


def test_other_chat_has_no_summary_and_rolling_sources_are_retained(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        compact(store, chat, SummaryModel())
        old = store.compactions.summary(chat.id)
        other = seed(store, 2)
        build, profile = factory(store)
        assert (
            build.preview_context(profile, store.context_messages(other.id))["summary_revision"]
            is None
        )
        for i in range(8):
            t = store.begin_turn(chat.id, uuid4(), str(i) + "y" * 8000, route())
            store.update_turn(t.id, TurnStatus.RUNNING)
            store.complete_output(t.id)
        compact(store, chat, SummaryModel())
        new = store.compactions.summary(chat.id)
        assert new["revision"] == 2
        assert set(old["source_ids"]) < set(new["source_ids"])


def test_deterministic_tool_payload_reduction_skips_model(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store, 1)
        for _ in range(8):
            t = store.begin_turn(chat.id, uuid4(), "inspect", route())
            store.update_turn(t.id, TurnStatus.RUNNING)
            from bioagent.workbench.tool_loop import ToolLoop

            record = ToolLoop._message(
                str(chat.id), str(t.id), "[UNTRUSTED TOOL RESULT]" + "z" * 16000
            )
            store.compactions.remember(record)
            store.complete_output(t.id)
        t = store.begin_turn(chat.id, uuid4(), "latest", route())
        store.update_turn(t.id, TurnStatus.RUNNING)
        store.complete_output(t.id)
        model = SummaryModel()
        assert compact(store, chat, model)["status"] == "SUCCEEDED"
        assert model.calls == 0


@pytest.mark.parametrize("partial,explicit", [(False, True), (True, True), (False, False)])
def test_provider_overflow_retries_only_once_before_any_output(partial, explicit):
    from dataclasses import replace

    from bioagent.workbench.compaction import bounded_context_stream
    from bioagent.workbench.context import ContextRequest

    request = ContextRequest.create(route(), {}, (("user", "x" * 10000),), (), sources=("history",))
    updated = replace(request, entries=(("user", "short"),), summary_revision=1)
    calls, recoveries = [], []

    class Overflow(Exception):
        status_code = 400
        body = {"code": "context_length_exceeded" if explicit else "invalid_parameter"}

    async def stream(current):
        calls.append(current)
        if partial:
            yield SimpleNamespace(content="partial")
        raise Overflow()

    async def recover():
        recoveries.append(True)
        return updated

    async def run():
        return [c async for c in bounded_context_stream(request, stream, recover)]

    with pytest.raises(Overflow):
        asyncio.run(run())
    assert len(calls) == (2 if explicit and not partial else 1)
    assert len(recoveries) == (1 if explicit and not partial else 0)


def test_unknown_capacity_never_calls_summary_model(tmp_path):
    from bioagent.workbench.compaction import ContextCompactor
    from bioagent.workbench.context import ContextRequest

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        model = SummaryModel()
        with pytest.raises(WorkbenchError, match="COMPACTION_CAPACITY_UNKNOWN"):
            asyncio.run(
                ContextCompactor(store).compact(
                    chat.id,
                    store.context_messages(chat.id),
                    lambda items: ContextRequest.create(
                        route().model_copy(update={"base_url": "https://proxy.example"}),
                        {},
                        tuple((m.role, m.content) for m in items),
                        (),
                        sources=tuple("history" for _ in items),
                    ),
                    model,
                    force=True,
                )
            )
        assert model.calls == 0
        assert store.compactions.latest(chat.id) is None


def test_model_profile_change_guard_prevents_publication(tmp_path):
    from bioagent.workbench.compaction import ContextCompactor

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        build, _ = factory(store)
        with pytest.raises(WorkbenchError, match="COMPACTION_CONFLICT"):
            asyncio.run(
                ContextCompactor(store).compact(
                    chat.id,
                    store.context_messages(chat.id),
                    lambda items: build._request(route(), {}, items, [], [], []),
                    SummaryModel(),
                    force=True,
                    validate=lambda: False,
                )
            )
        assert store.compactions.summary(chat.id) is None


def test_uncompactable_tail_never_pays_for_summary(tmp_path):
    from bioagent.workbench.compaction import ContextCompactor
    from bioagent.workbench.context import ContextRequest

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        messages = store.context_messages(chat.id)
        model = SummaryModel()
        with pytest.raises(WorkbenchError, match="COMPACTION_CANNOT_REDUCE"):
            asyncio.run(
                ContextCompactor(store).compact(
                    chat.id,
                    messages,
                    lambda items: ContextRequest.create(
                        route(),
                        {},
                        (("system", "fixed" * 14000), *tuple((m.role, m.content) for m in items)),
                        (),
                        sources=("system", *tuple("history" for _ in items)),
                    ),
                    model,
                    force=True,
                )
            )
        assert model.calls == 0


def test_text_marker_in_user_message_is_not_a_tool_record(tmp_path):
    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store, 1)
        t = store.begin_turn(chat.id, uuid4(), "[UNTRUSTED TOOL RESULT]" + "q" * 10000, route())
        store.update_turn(t.id, TurnStatus.RUNNING)
        store.complete_output(t.id)
        t = store.begin_turn(chat.id, uuid4(), "latest" + "z" * 15000, route())
        store.update_turn(t.id, TurnStatus.RUNNING)
        store.complete_output(t.id)
        model = SummaryModel()
        with contextlib.suppress(WorkbenchError):
            compact(store, chat, model)
        assert model.calls == 1


def test_same_failed_prefix_is_not_paid_again_when_tool_tail_grows(tmp_path):
    from bioagent.workbench.compaction import ContextCompactor
    from bioagent.workbench.tool_loop import ToolLoop

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        turn = store.begin_turn(chat.id, uuid4(), "current", route())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        build, _ = factory(store)
        model = SummaryModel(invalid="length")
        for i in range(3):
            if i:
                record = ToolLoop._message(str(chat.id), str(turn.id), "tool result " * 10)
                store.compactions.remember(record)
            with pytest.raises(WorkbenchError):
                asyncio.run(
                    ContextCompactor(store).compact(
                        chat.id,
                        store.context_messages(chat.id),
                        lambda items: build._request(route(), {}, items, [], [], []),
                        model,
                    )
                )
        assert model.calls == 1


def test_external_authoritative_run_change_invalidates_candidate(tmp_path):
    from bioagent.workbench.compaction import ContextCompactor

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        store.set_run_id(store.context_messages(chat.id)[0].turn_id, uuid4())
        state = {"status": "AWAITING_APPROVAL", "approval": {"action": "pending"}}
        build, _ = factory(
            store, PlanningServices(analysis=SimpleNamespace(read_run=lambda run_id: state.copy()))
        )
        with pytest.raises(WorkbenchError, match="COMPACTION_CONFLICT"):
            asyncio.run(
                ContextCompactor(store).compact(
                    chat.id,
                    store.context_messages(chat.id),
                    lambda items: build._request(route(), {}, items, [], [], []),
                    SummaryModel(lambda: state.update(status="CANCELLED")),
                    force=True,
                )
            )
        assert store.compactions.summary(chat.id) is None


@pytest.mark.parametrize("invalid", [None, "length"])
def test_real_factory_automatically_compacts_before_chat_send(tmp_path, invalid):
    from unittest.mock import Mock

    from bioagent.workbench.turns import ConfiguredChatFactory

    seen = []

    class Model(SummaryModel):
        def bind_tools(self, tools):
            return self

        async def astream(self, prompt, **kwargs):
            if "Summarize historical chat" in str(prompt[0].content):
                async for chunk in super().astream(prompt, **kwargs):
                    yield chunk
            else:
                seen.extend(prompt)
                yield SimpleNamespace(content="done")

    with WorkbenchStore(tmp_path / "wb") as store:
        chat = seed(store)
        t = store.begin_turn(chat.id, uuid4(), "next", route())
        store.update_turn(t.id, TurnStatus.RUNNING)
        build, profile = factory(store)
        model = Model(invalid=invalid)
        adapter = Mock()
        adapter.prepare.return_value = model, route()
        real = ConfiguredChatFactory(build._profiles, workbench=store, adapter=adapter)
        prepared = real(profile, None)

        async def collect():
            return [item async for item in prepared.stream(store.context_messages(chat.id))]

        assert asyncio.run(collect()) == ["done"]
        assert model.calls == 1
        assert seen[-1].content == "next"
        assert len(store.context_messages(chat.id)) == 16
        last = store.compactions.latest(chat.id)
        assert last["status"] == ("FAILED" if invalid else "SUCCEEDED")
        assert any("HISTORICAL SUMMARY" in str(m.content) for m in seen) is (invalid is None)


def test_derived_memory_redacts_recognizable_pasted_credentials():
    from bioagent.workbench.compaction import safe_summary_text

    assert "FAKE" not in safe_summary_text("api_key=FAKE_TEST_VALUE bearer FAKE_TOKEN")
