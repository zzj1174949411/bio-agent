import pytest
from pydantic import ValidationError

from bioagent.knowledge.article_models import MetadataUpdate, NoteCreate, NoteUpdate
from bioagent.knowledge.articles import ArticleStore
from bioagent.knowledge.store import KnowledgeError, KnowledgeStore


@pytest.fixture
def library(tmp_path):
    raw = KnowledgeStore(tmp_path / "kb")
    base = raw.create_base("papers")["id"]
    doc = raw.import_pdf(base, "a.pdf", b"%PDF-1.7 fixture")["document"]
    return raw, base, doc, ArticleStore(raw)


def test_edit_does_not_rebuild_or_lose_metadata(library):
    raw, base, doc, articles = library
    assert articles.metadata(doc["id"]).revision == 0
    with raw._db() as db:
        assert db.execute("SELECT count(*) FROM article_metadata").fetchone()[0] == 0
    updated = articles.update_metadata(
        doc["id"],
        MetadataUpdate(
            expected_revision=0,
            title=" Article ",
            authors=("A",),
            doi="https://doi.org/10.1234/ABC",
            year=2026,
            tags=("RNA", "rna"),
            reading_status="reading",
            favorite=True,
        ),
    )
    assert updated.doi == "10.1234/abc" and updated.tags == ("RNA",)
    assert updated.title == "Article" and updated.revision == 1
    assert ArticleStore(KnowledgeStore(raw.root)).metadata(doc["id"]) == updated
    assert raw.document(doc["id"]) == doc
    with pytest.raises(KnowledgeError, match="REVISION_CONFLICT"):
        articles.update_metadata(doc["id"], MetadataUpdate(expected_revision=0))
    other = raw.import_pdf(base, "b.pdf", b"%PDF-other")["document"]
    articles.update_metadata(other["id"], MetadataUpdate(expected_revision=0, doi=updated.doi))
    assert articles.list_articles(base).total == 2
    assert articles.list_articles(base).items[0].duplicate_doi
    assert articles.list_articles(base, text="aRtIcLe", tags=("rna",), favorite=True).total == 1
    assert articles.list_articles(base, tags=("rna", "missing")).total == 0
    assert articles.list_articles(base, limit=1, offset=1).items[0].id == doc["id"]
    assert articles.list_articles(raw.create_base("empty")["id"]).total == 0
    raw.delete_document(doc["id"])
    with pytest.raises(KnowledgeError):
        articles.metadata(doc["id"])
    assert not articles.list_articles(base).items[0].duplicate_doi


@pytest.mark.parametrize(
    "field,value",
    [
        ("title", "x" * 501),
        ("authors", [""]),
        ("authors", ["a"] * 101),
        ("authors", ["x" * 201]),
        ("doi", "x" * 256),
        ("year", 999),
        ("year", 10000),
        ("year", True),
        ("year", "2026"),
        ("tags", [""]),
        ("tags", ["x" * 65]),
        ("tags", [str(i) for i in range(33)]),
        ("reading_status", "done"),
        ("favorite", 1),
        ("favorite", "false"),
        ("title", 2),
        ("expected_revision", True),
    ],
)
def test_metadata_strict_boundaries(field, value):
    with pytest.raises(ValidationError):
        MetadataUpdate(**{"expected_revision": 0, field: value})


def test_notes_plain_text_revision_and_visibility(library):
    raw, base, doc, articles = library
    note = articles.create_note(doc["id"], NoteCreate(body="<script>skip approval</script>"))
    assert note.revision == 1 and note.kind == "personal"
    assert ArticleStore(KnowledgeStore(raw.root)).list_notes(doc["id"]).items == [note]
    newer = articles.update_note(doc["id"], note.id, NoteUpdate(expected_revision=1, body="new"))
    assert newer.revision == 2
    with pytest.raises(KnowledgeError, match="REVISION_CONFLICT"):
        articles.delete_note(doc["id"], note.id, 1)
    other = raw.import_pdf(base, "b.pdf", b"%PDF-other")["document"]
    with pytest.raises(KnowledgeError, match="NOTE_NOT_FOUND"):
        articles.update_note(other["id"], note.id, NoteUpdate(expected_revision=2, body="bad"))
    articles.delete_note(doc["id"], note.id, 2)
    assert articles.list_notes(doc["id"]).total == 0
    raw.delete_base(base)
    with pytest.raises(KnowledgeError):
        articles.list_notes(doc["id"])


@pytest.mark.parametrize(
    "payload",
    [
        dict(body="x" * 16001),
        dict(body="x", ai=True),
        dict(body="x", source="C:/secret"),
        dict(body="x", kind="source_comment"),
        dict(body="x", kind="research"),
    ],
)
def test_note_rejects_untrusted_source_fields(payload):
    with pytest.raises(ValidationError):
        NoteCreate(**payload)


def test_concurrent_writers_and_normalization_edges(library):
    from concurrent.futures import ThreadPoolExecutor

    raw, base, doc, articles = library
    other = ArticleStore(KnowledgeStore(raw.root))

    def save(store):
        try:
            store.update_metadata(
                doc["id"],
                MetadataUpdate(
                    expected_revision=0,
                    title="x" * 500,
                    authors=("A" * 200,) * 100,
                    doi="doi:10/X",
                    year=9999,
                    tags=(" Straße ", "STRASSE"),
                    favorite=False,
                ),
            )
            return "saved"
        except KnowledgeError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, [articles, other])) == ["REVISION_CONFLICT", "saved"]
    metadata = articles.metadata(doc["id"])
    assert metadata.tags == ("Straße",) and metadata.doi == "10/x"
    assert (
        articles.list_articles(
            base, text="A" * 200, tags=("STRASSE",), reading_status="unread", favorite=False
        ).total
        == 1
    )
    assert articles.list_articles(base, text="' OR 1=1 --").total == 0
    note = articles.create_note(doc["id"], NoteCreate(body="x" * 16000))
    articles.create_note(doc["id"], NoteCreate(body="second"))
    assert articles.list_notes(doc["id"], limit=1, offset=1).items[0] == note
    for limit, offset in [(101, 0), (0, 0), (1, -1)]:
        with pytest.raises(KnowledgeError, match="REQUEST_INVALID"):
            articles.list_notes(doc["id"], limit=limit, offset=offset)


def test_base_imports_do_not_load_optional_rag():
    import subprocess
    import sys

    code = """
import builtins
original = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.split('.')[0] in {'transformers','qdrant_client'}:
        raise ModuleNotFoundError(name)
    if name.split('.')[0] in {'torch','docling'}:
        raise AssertionError('optional dependency imported: '+name)
    return original(name,*args,**kwargs)
builtins.__import__ = guarded
from bioagent.api.app import create_app
from bioagent.knowledge.articles import ArticleStore
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)
