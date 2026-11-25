import importlib.util
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from bioagent.services.research import FILES, ResearchService
from bioagent.workbench.harness.claims import EvidenceResolver, FactReference

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "harness_fixture", ROOT / "tests/fixtures/harness/factory.py"
)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


@pytest.fixture
def evidence(tmp_path):
    service = ResearchService(tmp_path / "research", ROOT, "Rscript", SimpleNamespace())
    return fixture.install_run(service, uuid4())


def reference(evidence, **changes):
    run = evidence.run
    return FactReference.model_validate(
        dict(
            chat_id=run.chat,
            run_id=run.id,
            artifact="differential.csv",
            artifact_sha256=next(a.sha256 for a in run.artifacts if a.name == "differential.csv"),
            field="FDR",
            row_key="12759",
            value="2.70387082175472e-6",
            unit="probability",
            comparison="BasalvsLP",
            numerator="Basal",
            denominator="LP",
        )
        | changes
    )


def test_named_csv_not_summary_array_is_authority(evidence):
    resolver = EvidenceResolver(evidence.service, evidence.run.chat)
    assert resolver.resolve(reference(evidence))["value"] == "2.70387082175472e-06"
    assert resolver.resolve(reference(evidence, field="logFC"))["value"] == "-5.44287688411243"


@pytest.mark.parametrize("damage", ["chat", "hash", "artifact", "input", "status", "manifest"])
def test_exact_reference_fails_closed(evidence, damage):
    ref = reference(evidence)
    if damage == "chat":
        ref = ref.model_copy(update={"chat_id": uuid4()})
    elif damage == "hash":
        ref = ref.model_copy(update={"artifact_sha256": "f" * 64})
    elif damage in {"artifact", "input", "manifest"}:
        file = {
            "artifact": "differential.csv",
            "input": FILES["counts"],
            "manifest": "manifest.json",
        }[damage]
        (evidence.directory / file).write_text("changed")
    else:
        evidence.service._write(evidence.run.model_copy(update={"status": "AWAITING_APPROVAL"}))
    with pytest.raises(ValueError):
        EvidenceResolver(evidence.service, evidence.run.chat).resolve(ref)


def test_all_targets_require_both_artifacts(evidence):
    ref = reference(
        evidence,
        artifact="figure-comparisons.json",
        field="matched_targets",
        artifact_sha256=next(
            a.sha256 for a in evidence.run.artifacts if a.name == "figure-comparisons.json"
        ),
        row_key=None,
        value="16",
        unit="count",
        comparison=None,
        numerator=None,
        denominator=None,
    )
    assert EvidenceResolver(evidence.service, evidence.run.chat).resolve(ref)["value"] == "16"
    (evidence.directory / "analysis_summary.json").write_text("{}")
    with pytest.raises(ValueError):
        EvidenceResolver(evidence.service, evidence.run.chat).resolve(ref)


def test_batch_resolver_verifies_each_run_once(evidence, monkeypatch):
    calls = []
    original = evidence.service.verify_evidence

    def verify(chat, identity):
        calls.append(identity)
        return original(chat, identity)

    monkeypatch.setattr(evidence.service, "verify_evidence", verify)
    resolver = EvidenceResolver(evidence.service, evidence.run.chat)
    resolver.resolve(reference(evidence))
    resolver.resolve(reference(evidence, field="logFC"))
    assert calls == [evidence.run.id]


def test_bad_reference_never_falls_back_to_other_run(evidence, tmp_path):
    import json

    from bioagent.workbench.harness.contracts import AssistantStep
    from bioagent.workbench.harness.finalize import Finalizer
    from bioagent.workbench.models import TurnStatus
    from bioagent.workbench.store import WorkbenchStore

    with WorkbenchStore(tmp_path / "w.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        first = fixture.install_run(evidence.service, chat.id)
        second = fixture.install_run(evidence.service, chat.id)
        evidence.service._write(first.run.model_copy(update={"status": "AWAITING_APPROVAL"}))
        turn = store.begin_turn(chat.id, uuid4(), "解释 Clu 结果", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        content = json.dumps(
            dict(
                facts=[reference(first).model_dump(mode="json")],
                interpretation="wrong",
                limitations=[],
            )
        )
        review = Finalizer(store, evidence.service).review(turn.id, AssistantStep(content=content))
        assert not review["facts"]
        assert str(second.run.id) not in Finalizer.render(review)


def test_explicit_old_run_is_not_displaced_by_catalog_limit(evidence):
    from bioagent.workbench.harness.finalize import evidence_catalog

    for _ in range(9):
        fixture.install_run(evidence.service, evidence.run.chat)
    catalog = evidence_catalog(evidence.service, evidence.run.chat, targets=(evidence.run.id,))
    assert catalog["facts"]
    assert {f["run_id"] for f in catalog["facts"]} == {str(evidence.run.id)}


@pytest.mark.parametrize(
    "window",
    [
        "reserved",
        "returned",
        "returned_other_run",
        "returned_plain_repair",
        "reviewed_plain_repair",
        "reviewed",
        "before_publish",
    ],
)
def test_repair_crash_windows_keep_one_reservation_and_one_final(evidence, tmp_path, window):
    import asyncio
    import json

    from langchain_core.messages import AIMessageChunk

    from bioagent.workbench.harness.contracts import AssistantStep
    from bioagent.workbench.harness.finalize import Finalizer
    from bioagent.workbench.harness.projection import history
    from bioagent.workbench.models import TurnModelSnapshot, TurnStatus
    from bioagent.workbench.store import WorkbenchStore

    class Crash(BaseException):
        pass

    calls = []

    class Model:
        async def astream(self, messages, **kwargs):
            calls.append(1)
            if window == "reserved":
                raise Crash()
            yield AIMessageChunk(content=correct)

    path = tmp_path / "recovery.sqlite"
    with WorkbenchStore(path, harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        run = fixture.install_run(evidence.service, chat.id)
        turn = store.begin_turn(
            chat.id,
            uuid4(),
            "continue"
            if window in {"returned_plain_repair", "reviewed_plain_repair"}
            else "Clu 结果",
            None,
        )
        store.update_turn(turn.id, TurnStatus.RUNNING)
        ref = reference(
            run, field="logFC", unit="log2", value="-5.44287688411243", direction="higher"
        )
        bad = json.dumps(
            dict(facts=[ref.model_dump(mode="json")], interpretation="FAILED_RAW", limitations=[])
        )
        correct = json.dumps(
            dict(
                facts=[ref.model_copy(update={"direction": "lower"}).model_dump(mode="json")],
                interpretation="unverified biology",
                limitations=[],
            )
        )
        step_id = store.harness.reserve_request(turn.id, {})
        step = AssistantStep(step_id=step_id, content=bad)
        store.harness.settle_step(step_id, step)
        finalizer = Finalizer(store, evidence.service)
        other = None
        if window == "returned_other_run":
            other = fixture.install_run(evidence.service, chat.id)
            correct = json.dumps(
                dict(
                    facts=[reference(other).model_dump(mode="json")],
                    interpretation="substitute",
                    limitations=[],
                )
            )
        if window in {"returned_plain_repair", "reviewed_plain_repair"}:
            correct = "WRONG_PLAIN_REPAIR: Basal expression is absolutely higher."
        original_review, original_save = finalizer.review, finalizer.save_review

        def review(identity, candidate, **kwargs):
            if (
                window in {"returned", "returned_other_run", "returned_plain_repair"}
                and candidate.step_id != step_id
            ):
                raise Crash()
            return original_review(identity, candidate, **kwargs)

        def save(identity, result):
            original_save(identity, result)
            if window in {"reviewed", "reviewed_plain_repair"} and result["step_id"] != step_id:
                raise Crash()

        def publish(*args):
            raise Crash()

        finalizer.review, finalizer.save_review = review, save
        if window == "before_publish":
            finalizer.publish = publish
        prepared = SimpleNamespace(
            answer_model=Model(),
            snapshot=TurnModelSnapshot(
                provider="openai_compatible",
                model="fixture",
                revision=1,
                base_url="https://fixture.invalid",
                structured_method="function_calling",
                thinking="disabled",
            ),
        )
        with pytest.raises(Crash):
            asyncio.run(finalizer.finish(turn.id, step, prepared))
    with WorkbenchStore(path, harness_v2=False) as store:
        if window == "reviewed_plain_repair":
            # Reproduce an unpublished review saved by 856c820 before the fix.
            from hashlib import sha256

            with store._transaction() as db:
                row = db.execute(
                    "SELECT step_id,record FROM harness_reviews WHERE step_id!=?", (step_id,)
                ).fetchone()
                legacy = json.loads(row["record"])
                legacy.update(
                    scientific=False, errors=[], facts=[], interpretation="", display=correct
                )
                db.execute(
                    "UPDATE harness_reviews SET record=?,final_hash=? WHERE step_id=?",
                    (json.dumps(legacy), sha256(correct.encode()).hexdigest(), row["step_id"]),
                )
        store.interrupt_unfinished()
        interrupted = store.get_turn(turn.id)
        store.harness.resume(turn.id, interrupted.recovery_revision, uuid4())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        finalizer = Finalizer(store, evidence.service)
        candidate = store.harness.saved_final(turn.id)
        assert asyncio.run(finalizer.finish(turn.id, candidate, prepared))
        assert not asyncio.run(finalizer.finish(turn.id, candidate, prepared))
        assert len(calls) == 1
        assert (
            store._db.execute(
                "SELECT count(*) FROM harness_attempts WHERE purpose='repair'"
            ).fetchone()[0]
            == 1
        )
        assert (
            store._db.execute("SELECT count(*) FROM harness_reviews WHERE published=1").fetchone()[
                0
            ]
            == 1
        )
        visible = store.context_messages(chat.id)
        assert len([m for m in visible if m.role == "assistant"]) == 1
        assert "FAILED_RAW" not in str(history(store, visible))
        if window in {"returned_plain_repair", "reviewed_plain_repair"}:
            text = next(m.content for m in visible if m.role == "assistant")
            assert "WRONG_PLAIN_REPAIR" not in text
            assert "ANSWER_SCHEMA_INVALID" in text and "checked_facts" in text
            assert "-5.44287688411243" in text
            assert "WRONG_PLAIN_REPAIR" not in str(history(store, visible))
            assert "WRONG_PLAIN_REPAIR" not in str(store.list_events(chat.id, limit=100))
            reviews = store._db.execute("SELECT record FROM harness_reviews").fetchall()
            assert all(json.loads(r[0])["scientific"] for r in reviews)
        if window == "returned_other_run":
            text = next(m.content for m in visible if m.role == "assistant")
            assert str(other.run.id) not in text
            assert "TARGET_RUN_MISMATCH" in text
        assert not any(e.kind == "message.delta" for e in store.list_events(chat.id, limit=100))


@pytest.mark.parametrize("change", ["cancel", "delete", "drift"])
def test_publish_rechecks_after_review(evidence, tmp_path, change):
    import json

    from bioagent.workbench.harness.contracts import AssistantStep
    from bioagent.workbench.harness.finalize import Finalizer
    from bioagent.workbench.models import TurnStatus
    from bioagent.workbench.store import WorkbenchStore

    with WorkbenchStore(tmp_path / "publish.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        run = fixture.install_run(evidence.service, chat.id)
        turn = store.begin_turn(chat.id, uuid4(), "Clu 结果", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        ref = reference(run)
        step_id = store.harness.reserve_request(turn.id, {})
        step = AssistantStep(
            step_id=step_id,
            content=json.dumps(
                dict(
                    facts=[ref.model_dump(mode="json")],
                    interpretation="discard on drift",
                    limitations=[],
                )
            ),
        )
        store.harness.settle_step(step_id, step)
        finalizer = Finalizer(store, evidence.service)
        review = finalizer.review(turn.id, step)
        finalizer.save_review(turn.id, review)
        if change == "cancel":
            store.cancel_turn(turn.id)
        elif change == "delete":
            # Production deletion first cancels live work; exercise that policy.
            store.cancel_turn(turn.id)
            store.set_deleted(chat.id, conversation=True, deleted=True)
        else:
            (run.directory / "differential.csv").write_text("changed")
        published = finalizer.publish(turn.id, review)
        if change == "drift":
            assert published
            text = next(
                m.content for m in store.list_messages(chat.id).items if m.role == "assistant"
            )
            assert "EVIDENCE_REVISION_CHANGED" in text
            assert ref.value not in text and "discard on drift" not in text
            events = [
                e
                for e in store.list_events(chat.id, limit=100)
                if e.kind == "harness.review.completed"
            ]
            assert events[-1].payload["status"] == "rejected"
            assert events[-1].payload["checked_facts"] == 0
        else:
            assert not published


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e9999999"])
def test_registered_nonfinite_value_is_not_renderable_evidence(evidence, value):
    from hashlib import sha256

    path = evidence.directory / "differential.csv"
    raw = path.read_text(encoding="utf-8-sig").replace("-5.44287688411243", value).encode()
    path.write_bytes(raw)
    artifacts = tuple(
        a.model_copy(update={"sha256": sha256(raw).hexdigest(), "size": len(raw)})
        if a.name == "differential.csv"
        else a
        for a in evidence.run.artifacts
    )
    evidence.service._write(evidence.run.model_copy(update={"artifacts": artifacts}))
    ref = reference(evidence, field="logFC", artifact_sha256=sha256(raw).hexdigest())
    with pytest.raises(ValueError, match="NUMERIC_NONFINITE"):
        EvidenceResolver(evidence.service, evidence.run.chat).resolve(ref)


def test_repair_cannot_replace_failed_run_reference_with_another_run(evidence, tmp_path):
    import asyncio
    import json

    from langchain_core.messages import AIMessageChunk

    from bioagent.workbench.harness.contracts import AssistantStep
    from bioagent.workbench.harness.finalize import Finalizer
    from bioagent.workbench.models import TurnModelSnapshot, TurnStatus
    from bioagent.workbench.store import WorkbenchStore

    with WorkbenchStore(tmp_path / "scope.sqlite", harness_v2=True) as store:
        chat = store.create_conversation(store.create_project("p").id, "c")
        first = fixture.install_run(evidence.service, chat.id)
        second = fixture.install_run(evidence.service, chat.id)
        evidence.service._write(first.run.model_copy(update={"status": "AWAITING_APPROVAL"}))
        turn = store.begin_turn(chat.id, uuid4(), "Clu result", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        original = json.dumps(
            dict(
                facts=[reference(first).model_dump(mode="json")],
                interpretation="wrong",
                limitations=[],
            )
        )
        replacement = json.dumps(
            dict(
                facts=[reference(second).model_dump(mode="json")],
                interpretation="substitute",
                limitations=[],
            )
        )

        class Model:
            async def astream(self, *args, **kwargs):
                yield AIMessageChunk(content=replacement)

        identity = store.harness.reserve_request(turn.id, {})
        candidate = AssistantStep(step_id=identity, content=original)
        store.harness.settle_step(identity, candidate)
        prepared = SimpleNamespace(
            answer_model=Model(),
            snapshot=TurnModelSnapshot(
                provider="openai_compatible",
                model="fixture",
                revision=1,
                base_url="https://fixture.invalid",
                structured_method="function_calling",
                thinking="disabled",
            ),
        )
        assert asyncio.run(Finalizer(store, evidence.service).finish(turn.id, candidate, prepared))
        text = next(m.content for m in store.list_messages(chat.id).items if m.role == "assistant")
        assert str(second.run.id) not in text
        assert "TARGET_RUN_MISMATCH" in text
