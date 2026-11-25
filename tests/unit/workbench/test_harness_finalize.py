import asyncio
from uuid import uuid4

import pytest

from bioagent.workbench.harness.contracts import AssistantStep
from bioagent.workbench.harness.finalize import AnswerCandidate, Finalizer
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.store import WorkbenchStore


def saved(store, turn, text):
    identity = store.harness.reserve_request(turn.id, {})
    step = AssistantStep(step_id=identity, content=text)
    store.harness.settle_step(identity, step)
    return step


def test_plain_candidate_is_reviewed_once_and_never_streamed_before_publish(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "hello", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = saved(store, turn, "hello")
        assert not any(e.kind == "message.delta" for e in store.list_events(chat.id))
        finalizer = Finalizer(store, None)
        assert asyncio.run(finalizer.finish(turn.id, step, None))
        assert not asyncio.run(finalizer.finish(turn.id, step, None))
        messages = store.list_messages(chat.id).items
        assert [m.content for m in messages if m.role == "assistant"] == ["hello"]
        assert not any(e.kind == "message.delta" for e in store.list_events(chat.id))
        assert any(e.kind == "harness.review.completed" for e in store.list_events(chat.id))


def test_candidate_schema_cannot_claim_all_text_is_verified():
    with pytest.raises(ValueError):
        AnswerCandidate(facts=(), interpretation="arbitrary", limitations=(), checked=True)


def test_unreviewed_candidate_cannot_use_legacy_publish(tmp_path):
    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "hello", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        saved(store, turn, "unchecked")
        with pytest.raises(ValueError, match="REVIEW_REQUIRED"):
            store.harness.publish_final(turn.id, "unchecked")


def test_reviews_migrate_from_previous_schema_and_purge_with_chat(tmp_path):
    import sqlite3

    path = tmp_path / "migration.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "hello", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = saved(store, turn, "hello")
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE harness_reviews")
        db.execute("DROP INDEX harness_one_repair")
        db.execute("UPDATE schema_version SET version=6")
    with WorkbenchStore(path, harness_v2=True) as store:
        assert asyncio.run(Finalizer(store, None).finish(turn.id, step, None))
        assert store._db.execute("SELECT count(*) FROM harness_reviews").fetchone()[0] == 1
        store.set_deleted(chat.id, conversation=True, deleted=True)
        store.purge(chat.id, conversation=True)
        assert store._db.execute("SELECT count(*) FROM harness_reviews").fetchone()[0] == 0
    with WorkbenchStore(path) as store:
        assert store._db.execute("SELECT count(*) FROM harness_reviews").fetchone()[0] == 0


def test_two_publishers_compete_for_one_final_message(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "concurrent.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "hello", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = saved(store, turn, "hello")
        finalizer = Finalizer(store, None)
        review = finalizer.review(turn.id, step)
        finalizer.save_review(turn.id, review)
    gate = Barrier(2)

    def publish():
        with WorkbenchStore(path) as store:
            gate.wait()
            return Finalizer(store, None).publish(turn.id, dict(review))

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(publish) for _ in range(2)]
        assert sorted(f.result() for f in futures) == [False, True]
    with WorkbenchStore(path) as store:
        assert len([m for m in store.list_messages(chat.id).items if m.role == "assistant"]) == 1
        assert (
            store._db.execute("SELECT count(*) FROM harness_reviews WHERE published=1").fetchone()[
                0
            ]
            == 1
        )


@pytest.mark.parametrize(
    "content", ['{"example": 1}', "x" * 16385], ids=["ordinary_json", "oversize"]
)
def test_ordinary_json_and_oversize_chat_never_request_repair(tmp_path, content):
    from types import SimpleNamespace

    from bioagent.workbench.models import TurnModelSnapshot

    class Forbidden:
        async def astream(self, *args, **kwargs):
            pytest.fail("ordinary chat must not request repair")
            yield

    with WorkbenchStore(tmp_path / "ordinary.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "hello", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = saved(store, turn, content)
        assert asyncio.run(
            Finalizer(store, None).finish(
                turn.id,
                step,
                SimpleNamespace(
                    answer_model=Forbidden(),
                    snapshot=TurnModelSnapshot(
                        provider="openai_compatible",
                        model="fixture",
                        revision=1,
                        base_url="https://fixture.invalid",
                        structured_method="function_calling",
                        thinking="disabled",
                    ),
                ),
            )
        )
        assert (
            store._db.execute(
                "SELECT count(*) FROM harness_attempts WHERE purpose='repair'"
            ).fetchone()[0]
            == 0
        )
        text = next(m.content for m in store.list_messages(chat.id).items if m.role == "assistant")
        assert len(text.encode()) <= 16384
        if len(content) < 16384:
            assert text == content
        else:
            assert "MESSAGE_TOO_LARGE" in text
