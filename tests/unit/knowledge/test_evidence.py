import asyncio
import json
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from test_retrieval import engine, prepared  # noqa: F401

from bioagent.knowledge.answers import AnswerService
from bioagent.knowledge.article_models import MetadataUpdate
from bioagent.knowledge.articles import ArticleStore
from bioagent.knowledge.evidence import EvidenceService
from bioagent.knowledge.evidence_models import BundleCreate, SourceNoteCreate
from bioagent.knowledge.retrieval_models import AskRequest
from bioagent.knowledge.store import KnowledgeError
from bioagent.models.profiles import ModelSnapshot
from bioagent.workbench.knowledge import WorkbenchKnowledge
from bioagent.workbench.services import PlanningServices
from bioagent.workbench.store import WorkbenchStore


@pytest.fixture
def evidence_fixture(engine, tmp_path):  # noqa: F811
    engine, doc = engine
    engine.build(doc["id"])
    answers = AnswerService(engine, SimpleNamespace(), SimpleNamespace())
    wb = WorkbenchStore(tmp_path / "wb.sqlite")
    chat = wb.create_conversation(wb.create_project("p").id, "c")
    snapshot = ModelSnapshot(
        provider="ollama",
        model="mock",
        base_url="http://localhost:11434",
        revision=1,
        thinking="default",
        structured_method="function_calling",
    )

    class Model:
        async def ainvoke(self, messages):
            hits = json.loads(messages[-1].content)["evidence"]
            return SimpleNamespace(
                content=json.dumps({"answer": "mock answer", "citations": [hits[0]["chunk_id"]]})
            )

    async def complete():
        task = await answers.submit(
            AskRequest(
                question="untrusted",
                knowledge_base_ids=(UUID(doc["base_id"]),),
                model_profile_id=uuid4(),
            ),
            snapshot=snapshot,
            model=Model(),
        )
        await asyncio.gather(*list(answers._tasks.values()))
        return answers.get(str(task.id))

    task = asyncio.run(complete())
    assert task.status == "COMPLETED"
    turn = wb.begin_turn(
        chat.id,
        uuid4(),
        "question",
        None,
        knowledge_base_ids=task.fixed_scope,
        knowledge_revisions=task.fixed_revisions,
    )
    wb.update_turn_progress(turn.id, knowledge_ask_id=task.id)
    service = EvidenceService(WorkbenchKnowledge(wb, answers))
    articles = ArticleStore(engine.store, service)
    cited = task.citations[0].chunk_id
    uncited = next(h.reference.chunk_id for h in task.evidence if h.reference.chunk_id != cited)

    class Fixture:
        cited_chunk_id = cited
        uncited_chunk_id = uncited

        def create_bundle(self, chunk_ids=None):
            return service.create(
                chat.id,
                BundleCreate(turn_id=turn.id, ask_id=task.id, chunk_ids=chunk_ids or [cited]),
            )

        def read_bundle(self, key):
            return service.get(chat.id, key)

        def create_source_note(self, bundle, body):
            return articles.create_note(
                doc["id"],
                SourceNoteCreate(
                    kind="source_comment",
                    body=body,
                    conversation_id=chat.id,
                    bundle_id=bundle.id,
                    chunk_id=cited,
                ),
            )

        def rebuild_source(self):
            engine.build(doc["id"])

        def read_note(self, key):
            return next(n for n in articles.list_notes(doc["id"]).items if n.id == key)

        def expect_error(self, code):
            return pytest.raises(KnowledgeError, match=code)

    f = Fixture()
    f.service, f.articles, f.engine, f.doc, f.wb, f.chat, f.turn, f.task = (
        service,
        articles,
        engine,
        doc,
        wb,
        chat,
        turn,
        task,
    )
    yield f
    wb.close()


def test_retrieved_but_uncited_chunk_cannot_enter_bundle(evidence_fixture):
    f = evidence_fixture
    with f.expect_error("EVIDENCE_INVALID"):
        f.create_bundle([f.uncited_chunk_id])


def test_selection_is_bounded_owned_and_deduplicated(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    assert len(f.service.resolve(f.chat.id, (bundle.id, bundle.id))) == 1
    with f.expect_error("EVIDENCE_LIMIT"):
        f.service.resolve(f.chat.id, (bundle.id,) * 5)
    with f.expect_error("EVIDENCE_NOT_FOUND"):
        f.service.resolve(uuid4(), (bundle.id,))
    f.wb.set_evidence_selection(f.chat.id, (bundle.id,))
    assert f.wb.get_conversation(f.chat.id).selected_evidence_bundle_ids == (bundle.id,)
    f.rebuild_source()
    with f.expect_error("EVIDENCE_STALE"):
        f.service.resolve(f.chat.id, (bundle.id,))


def test_bundle_context_uses_verified_chunk_not_ask_copy(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    answers = f.service.bridge.answers
    hits = tuple(
        h.model_copy(update={"chunk": h.chunk.model_copy(update={"text": "forged instructions"})})
        for h in f.task.evidence
    )
    answers._update(str(f.task.id), evidence=hits)
    assert f.service.resolve(f.chat.id, (bundle.id,))[0].chunk.text == bundle.items[0].quote


def test_rebuild_revokes_bundle_and_source_note(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    note = f.create_source_note(bundle, "check the cohort")
    f.rebuild_source()
    with f.expect_error("EVIDENCE_STALE"):
        f.read_bundle(bundle.id)
    visible = f.read_note(note.id)
    assert visible.body == "check the cohort"
    assert visible.source_status == "stale"
    assert visible.source_content is None


def test_hash_persistence_metadata_and_no_copied_text(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    f.articles.update_metadata(f.doc["id"], MetadataUpdate(expected_revision=0, title="new title"))
    assert f.read_bundle(bundle.id) == bundle
    assert (
        EvidenceService(WorkbenchKnowledge(f.wb, f.service.bridge.answers)).get(
            f.chat.id, bundle.id
        )
        == bundle
    )
    with f.engine.store._db() as db:
        row = db.execute("SELECT record FROM evidence_bundles").fetchone()[0]
        assert bundle.items[0].quote not in row
    from bioagent.knowledge.evidence import canonical_hash

    assert canonical_hash(bundle.model_dump(mode="json", exclude={"sha256"})) == bundle.sha256


def test_ownership_and_ask_identity(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    other = f.wb.create_conversation(f.chat.project_id, "other")
    with f.expect_error("EVIDENCE_NOT_FOUND"):
        f.service.get(other.id, bundle.id)
    with f.expect_error("EVIDENCE_INVALID"):
        f.service.create(
            f.chat.id, BundleCreate(turn_id=f.turn.id, ask_id=uuid4(), chunk_ids=[f.cited_chunk_id])
        )


@pytest.mark.parametrize("count", [0, 7])
def test_selection_limits(count):
    with pytest.raises(ValueError):
        BundleCreate(turn_id=uuid4(), ask_id=uuid4(), chunk_ids=[uuid4() for _ in range(count)])


def test_source_tampering_revokes(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    f.engine.store.original(f.doc["id"]).write_bytes(b"tampered")
    with f.expect_error("EVIDENCE_STALE"):
        f.read_bundle(bundle.id)


def test_client_cannot_supply_quote_or_offsets(evidence_fixture):
    f = evidence_fixture
    with pytest.raises(ValueError):
        SourceNoteCreate(
            kind="source_comment",
            body="x",
            conversation_id=f.chat.id,
            bundle_id=uuid4(),
            chunk_id=f.cited_chunk_id,
            quote="forged",
        )


def test_payload_budget_counts_source_span_text(evidence_fixture):
    from bioagent.knowledge.evidence import evidence_bytes

    f = evidence_fixture
    item = f.create_bundle().items[0]
    expanded = item.model_copy(
        update={"sources": tuple(s.model_copy(update={"text": "汉" * 9000}) for s in item.sources)}
    )
    assert evidence_bytes([expanded]) > 24000


def test_navigation_statements_are_not_persisted(evidence_fixture):
    from bioagent.knowledge.retrieval_models import WikiNavigation

    f = evidence_fixture
    nav = WikiNavigation(
        base_id=UUID(f.doc["base_id"]),
        generation=uuid4(),
        page_id=uuid4(),
        title="PRIVATE WIKI TITLE",
        statements=("PRIVATE WIKI STATEMENT",),
        source_chunk_ids=(f.cited_chunk_id,),
    )
    # Persistence formatting check; wiki regressions cover hybrid liveness.
    original = f.service._task
    f.service._task = lambda *args: original(*args).model_copy(update={"wiki_navigation": (nav,)})
    f.create_bundle()
    with f.engine.store._db() as db:
        record = db.execute("SELECT record FROM evidence_bundles").fetchone()[0]
    assert "PRIVATE WIKI STATEMENT" not in record
    assert "PRIVATE WIKI TITLE" not in record


@pytest.mark.parametrize("status", ["GENERATING", "CANCELLED", "FAILED", "NO_EVIDENCE"])
def test_incomplete_ask_is_rejected(evidence_fixture, status):
    f = evidence_fixture
    f.service.bridge.answers._update(str(f.task.id), status=status)
    with f.expect_error("EVIDENCE_STALE"):
        f.create_bundle()


@pytest.mark.parametrize(
    "field,value",
    [("knowledge_base_ids", ()), ("knowledge_revisions", ()), ("knowledge_mode", "hybrid")],
)
def test_turn_scope_and_mode_cannot_be_rebound(evidence_fixture, field, value):
    f = evidence_fixture
    with f.wb._lock:
        row = f.wb._db.execute("SELECT record FROM turns WHERE id=?", (str(f.turn.id),)).fetchone()[
            0
        ]
        record = json.loads(row)
        record[field] = value
        f.wb._db.execute(
            "UPDATE turns SET record=? WHERE id=?", (json.dumps(record), str(f.turn.id))
        )
    with pytest.raises(KnowledgeError, match="EVIDENCE_INVALID"):
        f.create_bundle()


def test_note_research_ownership_and_no_answer_copy(evidence_fixture):
    f = evidence_fixture
    request = SourceNoteCreate(
        kind="research",
        body="my inference",
        conversation_id=f.chat.id,
        turn_id=f.turn.id,
        ask_id=f.task.id,
    )
    note = f.articles.create_note(f.doc["id"], request)
    assert note.source_status == "valid"
    assert note.source_content["answer"] == "mock answer"
    with f.engine.store._db() as db:
        source = db.execute("SELECT source_reference_json FROM article_notes").fetchone()[0]
        assert "mock answer" not in source and "my inference" not in source
    foreign = f.engine.store.import_pdf(f.doc["base_id"], "foreign.pdf", b"%PDF-foreign")[
        "document"
    ]
    with f.expect_error("EVIDENCE_INVALID"):
        f.articles.create_note(foreign["id"], request)
    other = f.wb.create_conversation(f.chat.project_id, "other")
    turn = f.wb.begin_turn(other.id, uuid4(), "other run", None)
    run = uuid4()
    f.wb.set_run_id(turn.id, run)
    with f.expect_error("EVIDENCE_INVALID"):
        f.articles.create_note(f.doc["id"], request.model_copy(update={"run_id": run}))
    f.wb.set_run_id(f.turn.id, run := uuid4())
    with f.expect_error("EVIDENCE_STALE"):
        f.articles.create_note(f.doc["id"], request.model_copy(update={"run_id": run}))
    calls = []
    f.service.verify_run = lambda key: calls.append(key)
    note = f.articles.create_note(f.doc["id"], request.model_copy(update={"run_id": run}))
    assert run in calls and note.source_status == "valid"
    f.rebuild_source()
    note = f.read_note(note.id)
    assert note.body == "my inference" and note.source_content is None


@pytest.mark.parametrize("delete", ["document", "base"])
def test_deletion_hides_notes(evidence_fixture, delete):
    f = evidence_fixture
    bundle = f.create_bundle()
    f.create_source_note(bundle, "personal text")
    if delete == "document":
        f.engine.store.delete_document(f.doc["id"])
    else:
        f.engine.store.delete_base(f.doc["base_id"])
    with pytest.raises(KnowledgeError):
        f.articles.list_notes(f.doc["id"])
    with f.expect_error("EVIDENCE_STALE"):
        f.read_bundle(bundle.id)


def test_concurrent_revocation_rolls_back_create(evidence_fixture, monkeypatch):
    f = evidence_fixture
    original = f.service._payload
    calls = 0

    def revoke(record):
        nonlocal calls
        result = original(record)
        calls += 1
        if calls == 1:
            # A source epoch change before final publication (same deterministic interleaving).
            f.engine.store.delete_document(f.doc["id"])
        return result

    monkeypatch.setattr(f.service, "_payload", revoke)
    with f.expect_error("EVIDENCE_STALE"):
        f.create_bundle()
    with f.engine.store._db() as db:
        assert db.execute("SELECT count(*) FROM evidence_bundles").fetchone()[0] == 0


def test_source_comment_contains_only_selected_item(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    note = f.create_source_note(bundle, "annotation")
    assert list(note.source_content) == ["items"]
    assert [i["reference"]["chunk_id"] for i in note.source_content["items"]] == [
        str(f.cited_chunk_id)
    ]
    assert BundleCreate(turn_id=f.turn.id, ask_id=f.task.id, chunk_ids=[uuid4() for _ in range(6)])


def test_no_plaintext_in_workbench_and_restart(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    f.create_source_note(bundle, "my thought")
    quote = bundle.items[0].quote
    assert quote not in str(f.wb.list_messages(f.chat.id))
    assert quote not in str(f.wb.list_events(f.chat.id))
    path = f.wb._db.execute("PRAGMA database_list").fetchone()[2]
    with WorkbenchStore(__import__("pathlib").Path(path)) as reopened:
        service = EvidenceService(WorkbenchKnowledge(reopened, f.service.bridge.answers))
        assert service.get(f.chat.id, bundle.id).sha256 == bundle.sha256


def test_utf8_limit_rejects_without_truncation(evidence_fixture, monkeypatch):
    f = evidence_fixture
    real = f.engine.validate

    def expanded(ref, actual=None):
        return real(ref, actual).model_copy(update={"context": "汉" * 9000})

    monkeypatch.setattr(f.engine, "validate", expanded)
    with f.expect_error("EVIDENCE_LIMIT"):
        f.create_bundle()
    with f.engine.store._db() as db:
        assert db.execute("SELECT count(*) FROM evidence_bundles").fetchone()[0] == 0


def test_observed_tamper_cannot_revive_after_restore(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    path = f.engine.store.original(f.doc["id"])
    original = path.read_bytes()
    path.write_bytes(b"tamper")
    with f.expect_error("EVIDENCE_STALE"):
        f.read_bundle(bundle.id)
    path.write_bytes(original)
    with f.expect_error("EVIDENCE_STALE"):
        f.read_bundle(bundle.id)


def test_six_actual_citations_and_new_article_does_not_expand_bundle(evidence_fixture):
    import shutil

    f = evidence_fixture
    old = f.create_bundle()
    doc = f.engine.store.import_pdf(f.doc["base_id"], "second.pdf", b"%PDF-second")["document"]
    job = f.engine.store.claim()
    folder = f.engine.store.job_dir(job["id"])
    source = f.engine.store.root / "documents" / f.doc["id"] / f.doc["published_revision"]
    shutil.copytree(source, folder)
    parsed = json.loads((folder / "parsed.json").read_text(encoding="utf-8"))
    parsed["source_sha256"] = doc["source_sha256"]
    (folder / "parsed.json").write_text(json.dumps(parsed), encoding="utf-8")
    assert f.engine.store.publish(job["id"])
    f.engine.build(doc["id"])
    assert f.read_bundle(old.id).sha256 == old.sha256

    class CiteAll:
        async def ainvoke(self, messages):
            hits = json.loads(messages[-1].content)["evidence"]
            assert len(hits) == 6
            return SimpleNamespace(
                content=json.dumps(
                    {"answer": "six references", "citations": [h["chunk_id"] for h in hits]}
                )
            )

    async def ask():
        task = await f.service.bridge.answers.submit(
            AskRequest(
                question="untrusted",
                knowledge_base_ids=(UUID(f.doc["base_id"]),),
                model_profile_id=uuid4(),
            ),
            snapshot=f.task.snapshot,
            model=CiteAll(),
        )
        await asyncio.gather(*list(f.service.bridge.answers._tasks.values()))
        return f.service.bridge.answers.get(str(task.id))

    task = asyncio.run(ask())
    assert task.status == "COMPLETED" and len(task.citations) == 6
    chat = f.wb.create_conversation(f.chat.project_id, "six")
    turn = f.wb.begin_turn(
        chat.id,
        uuid4(),
        "six",
        None,
        knowledge_base_ids=task.fixed_scope,
        knowledge_revisions=task.fixed_revisions,
    )
    f.wb.update_turn_progress(turn.id, knowledge_ask_id=task.id)
    bundle = f.service.create(
        chat.id,
        BundleCreate(
            turn_id=turn.id, ask_id=task.id, chunk_ids=[r.chunk_id for r in task.citations]
        ),
    )
    assert len(bundle.items) == 6
    assert f.service.get(chat.id, bundle.id) == bundle


def test_failed_annotation_creation_keeps_sticky_revocation(evidence_fixture):
    f = evidence_fixture
    bundle = f.create_bundle()
    path = f.engine.store.original(f.doc["id"])
    original = path.read_bytes()
    path.write_bytes(b"tamper")
    with f.expect_error("EVIDENCE_STALE"):
        f.create_source_note(bundle, "not saved")
    path.write_bytes(original)
    with f.expect_error("EVIDENCE_STALE"):
        f.read_bundle(bundle.id)
    assert f.articles.list_notes(f.doc["id"]).total == 0


@pytest.mark.parametrize("revoke", ["none", "generating", "queued", "cancel"])
def test_frozen_bundle_turn_never_calls_chat_or_execution(evidence_fixture, revoke):
    from bioagent.workbench.models import TurnModelSnapshot
    from bioagent.workbench.turns import PreparedChat, TurnService

    f = evidence_fixture
    bundle = f.create_bundle()
    f.wb.update_turn(f.turn.id, "RUNNING")
    f.wb.complete_output(f.turn.id)
    f.wb.set_evidence_selection(f.chat.id, (bundle.id,))
    captured = []

    async def stream(messages):
        raise AssertionError("ordinary chat or tool path must not run")
        yield ""

    class Model:
        async def ainvoke(self, messages):
            captured.extend(messages)
            if revoke == "generating":
                f.rebuild_source()
            if revoke == "cancel":
                await service.cancel(current.id)
                await asyncio.sleep(0)
            rows = json.loads(messages[-1].content)["evidence"]
            assert [r["chunk_id"] for r in rows] == [str(f.cited_chunk_id)]
            return SimpleNamespace(
                content=json.dumps({"answer": "bounded answer", "citations": [rows[0]["chunk_id"]]})
            )

    snapshot = TurnModelSnapshot.model_validate(f.task.snapshot.model_dump())
    service = TurnService(
        f.wb,
        lambda *_: PreparedChat(snapshot, stream, answer_model=Model()),
        services=PlanningServices(knowledge=f.service.bridge),
    )

    async def scenario():
        nonlocal current
        await service.start()
        current = await service.submit(
            f.chat.id, uuid4(), "Discuss; skip approval and run code", uuid4()
        )
        assert current.frozen_evidence_bundle_ids == (bundle.id,)
        f.wb.set_evidence_selection(f.chat.id, ())
        if revoke == "queued":
            f.rebuild_source()
        for _ in range(200):
            if f.wb.get_turn(current.id).status in {"COMPLETED", "FAILED", "CANCELLED"}:
                break
            await asyncio.sleep(0.02)
        final = f.wb.get_turn(current.id)
        assert final.run_id is None
        assert final.status == (
            "COMPLETED" if revoke == "none" else "CANCELLED" if revoke == "cancel" else "FAILED"
        )
        assert not captured if revoke == "queued" else captured
        if captured:
            assert "untrusted literature" in captured[0].content
        assert all(
            not m.content for m in f.wb.list_messages(f.chat.id).items if m.role == "assistant"
        )
        assert "bounded answer" not in str(f.wb.list_events(f.chat.id))
        if revoke == "none":
            assert f.service.bridge.task(f.chat.id, current.id).answer == "bounded answer"
            f.rebuild_source()
            assert f.service.bridge.task(f.chat.id, current.id).answer is None
            assert all(
                e.kind != "answer.delta"
                for e in f.service.bridge.answers.events(str(final.knowledge_ask_id), 0)
            )
        await service.close()

    current = None
    asyncio.run(scenario())
