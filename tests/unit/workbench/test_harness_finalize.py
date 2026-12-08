import asyncio
from uuid import uuid4

import pytest

from bioagent.workbench.harness.contracts import AssistantStep
from bioagent.workbench.harness.finalize import AnswerCandidate, Finalizer, needs_facts
from bioagent.workbench.models import TurnStatus
from bioagent.workbench.store import WorkbenchStore


def saved(store, turn, text):
    identity = store.harness.reserve_request(turn.id, {})
    step = AssistantStep(step_id=identity, content=text)
    store.harness.settle_step(identity, step)
    return step


@pytest.mark.parametrize("text", [
    "做一下差异表达分析，画一下火山图", "请运行差异表达分析并画火山图",
    "用 DESeq2 比较 AD 与 Control，生成火山图", "复现一下这篇论文",
    "Please run differential expression analysis and generate a volcano plot",
    "现在帮我做一下差异表达分析", "请对这个数据做差异分析并画火山图",
    "你能帮我做差异表达吗", "怎么做差异表达分析",
])
def test_starting_analysis_is_not_a_request_for_existing_result_facts(text):
    assert not needs_facts(text)


@pytest.mark.parametrize("text", [
    "解释这次差异表达分析结果", "运行完成了吗？", "复现结果和作者一样吗？",
    "显著基因有多少？", "解释 Clu 结果", "show the completed run results",
    "分析这次差异表达结果", "比较这两个复现结果",
    "本次差异表达做完了吗", "分析已有结果", "结果有多少",
])
def test_result_questions_still_require_scientific_evidence(text):
    assert needs_facts(text)


def test_analysis_clarification_without_a_run_is_published_without_fact_repair(tmp_path):
    with WorkbenchStore(tmp_path / "planning.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "做一下差异表达分析，画一下火山图", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        text = "请确认要比较的两组样本和分组方向，我会据此准备分析方案。"
        step = saved(store, turn, text)
        finalizer = Finalizer(store, None)
        review = finalizer.review(turn.id, step)
        assert review["scientific"] is False
        assert review["errors"] == []
        assert asyncio.run(finalizer.finish(turn.id, step, None))
        assert next(m.content for m in store.list_messages(chat.id).items
                    if m.role == "assistant") == text


def test_start_analysis_cannot_publish_fabricated_completion(tmp_path):
    with WorkbenchStore(tmp_path / "fabricated.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "做一下差异表达分析，画一下火山图", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = saved(store, turn, "已完成差异表达分析，发现 125 个显著基因，已生成火山图。")
        review = Finalizer(store, None).review(turn.id, step)
        assert review["scientific"] is True
        assert "ANSWER_SCHEMA_INVALID" in review["errors"]
        assert review["facts"] == []


@pytest.mark.parametrize("text", [
    "当前没有已完成的差异分析结果，请确认分组后准备方案。",
    "批准后会完成差异分析并生成火山图。",
    "尚未完成差异分析，也没有生成火山图。",
    "No analysis has been completed yet. Please confirm the comparison groups.",
    "已完成文件检查，当前没有正常对照，还不能进行差异表达分析。",
    "样本元数据检查结果显示只有肿瘤标签，需要补正常肺对照，之后才能分析并画火山图。",
    "检查发现 58233 个基因和 50 个样本，还没有开展差异分析。",
    "计划使用 DESeq2，FDR=0.05 作为阈值，先确认正常对照，再进行分析。",
    "拟设 FDR 阈值为0.05，目前尚未运行。",
    "接下来将生成火山图，尚未执行分析。",
    "分析成功后会生成火山图。",
])
def test_planning_limitations_and_future_actions_are_not_completion_claims(tmp_path, text):
    with WorkbenchStore(tmp_path / "planning-limits.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "做一下差异表达分析，画一下火山图", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        step = saved(store, turn, text)
        review = Finalizer(store, None).review(turn.id, step)
        assert review["scientific"] is False
        assert review["errors"] == []


@pytest.mark.parametrize("text", [
    "我已完成差异分析。", "已完成文件检查，也已完成差异表达分析。",
    "当前没有已完成的元数据检查，但我已完成差异分析。",
    "文件检查已完成；差异分析结果显示 125 个显著基因。",
    "Analysis has been completed. There are 125 significant genes.",
    "已完成差异分析，发现125个显著基因，阈值FDR=0.05。",
    "差异分析成功，生成了火山图。", "分析成功。", "生成了火山图。", "火山图已保存。",
])
def test_input_diagnostics_do_not_hide_mixed_fabricated_statistical_success(tmp_path, text):
    with WorkbenchStore(tmp_path / "mixed-claims.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        turn = store.begin_turn(chat.id, uuid4(), "做一下差异表达分析，画一下火山图", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        review = Finalizer(store, None).review(turn.id, saved(store, turn, text))
        assert review["scientific"] is True
        assert "ANSWER_SCHEMA_INVALID" in review["errors"]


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
