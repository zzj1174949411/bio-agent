from uuid import UUID, uuid4

import pytest

from bioagent.knowledge.index_catalog import IndexCatalog
from bioagent.knowledge.retrieval_models import IndexJob
from bioagent.knowledge.store import KnowledgeError, KnowledgeStore


@pytest.fixture
def catalog(tmp_path):
    store = KnowledgeStore(tmp_path / "knowledge")
    IndexCatalog(store)
    return store


def imported(store, base, name="paper.pdf", content=b"%PDF-fixture"):
    return store.import_pdf(base["id"], name, content)["document"]


def monitor(store, **kwargs):
    from bioagent.control_center.knowledge import KnowledgeOperations

    return KnowledgeOperations(store).snapshot(**kwargs)


def index_job(store, doc, status="FAILED", error="INDEX_INTERRUPTED"):
    job = IndexJob(
        id=uuid4(),
        document_id=UUID(doc["id"]),
        parse_revision=UUID(doc["current_revision"]),
        index_revision=uuid4(),
        model_identity="fixture:embedding-v1",
        dimension=3,
        status=status,
        created_at="2026-11-12T00:00:00+00:00",
        updated_at="2026-11-12T00:01:00+00:00",
        chunking_algorithm="fixture",
        error_code=error,
    )
    with store._db() as db:
        db.execute(
            "INSERT INTO index_jobs VALUES(?,?,?)", (str(job.id), doc["id"], job.model_dump_json())
        )
    return job


def ready_record(store, doc):
    identity = str(uuid4())
    with store._db() as db:
        db.execute(
            "UPDATE documents SET status='READY',published_revision=current_revision,"
            "index_revision=? WHERE id=?",
            (identity, doc["id"]),
        )
        db.execute(
            "INSERT INTO indexes VALUES(?,?,?,?,?,?)",
            (identity, doc["id"], doc["current_revision"], "fixture:embedding-v1", 3, "a" * 64),
        )
    return identity


def test_counts_filters_pagination_and_restart(catalog):
    first, second = catalog.create_base("甲"), catalog.create_base("乙")
    for n in range(4):
        imported(catalog, first, f"{n}.pdf", b"%PDF-" + bytes([n]))
    imported(catalog, second)
    result = monitor(catalog, base_id=first["id"], limit=2)
    assert result.scope_total == result.filtered_total == 4
    assert result.status_counts["QUEUED"] == 4
    assert {b.name: b.total for b in result.bases} == {"甲": 4, "乙": 1}
    page = monitor(catalog, base_id=first["id"], limit=2, offset=2)
    assert len(page.items) == 2
    assert not {d.id for d in result.items} & {d.id for d in page.items}
    assert monitor(KnowledgeStore(catalog.root)).scope_total == 5


def test_substring_is_parameterized_not_sql_pattern(catalog):
    base = catalog.create_base("papers")
    imported(catalog, base, "a_100%.pdf")
    imported(catalog, base, "AX100X.pdf", b"%PDF-other")
    assert monitor(catalog, text="_100%").filtered_total == 1
    assert monitor(catalog, text="' OR 1=1 --").filtered_total == 0
    assert monitor(catalog, text="ax100").filtered_total == 1


def test_deleted_base_and_document_do_not_count(catalog):
    base = catalog.create_base("papers")
    doc = imported(catalog, base)
    catalog.delete_document(doc["id"])
    assert monitor(catalog).scope_total == 0
    catalog.delete_base(base["id"])
    assert not monitor(catalog).bases
    with pytest.raises(KnowledgeError, match="BASE_NOT_FOUND"):
        monitor(catalog, base_id=base["id"])


def test_failed_reindex_preserves_ready_record_and_safe_failure_filter(catalog):
    doc = imported(catalog, catalog.create_base("papers"))
    active = ready_record(catalog, doc)
    job = index_job(catalog, doc)
    result = monitor(catalog, failed_only=True)
    assert result.filtered_total == 1
    item = result.items[0]
    assert item.status == "READY" and item.index_record_matches
    assert str(item.index_revision) == active
    assert item.index_job.id == job.id and item.index_job.error_code == "INDEX_INTERRUPTED"
    assert item.index_model == "fixture:embedding-v1"
    assert result.status_counts["READY"] == 1
    assert monitor(catalog, status="FAILED").filtered_total == 0


def test_missing_index_and_parse_job_are_explicit(catalog):
    doc = imported(catalog, catalog.create_base("papers"))
    with catalog._db() as db:
        db.execute(
            "UPDATE documents SET status='READY', index_revision=? WHERE id=?",
            (str(uuid4()), doc["id"]),
        )
        db.execute("DELETE FROM jobs WHERE document_id=?", (doc["id"],))
    item = monitor(catalog).items[0]
    assert not item.index_record_matches
    assert set(item.issues) == {"INDEX_RECORD_MISMATCH", "PARSE_JOB_MISSING"}


def test_corrupt_index_job_retains_document_without_leaking(catalog):
    doc = imported(catalog, catalog.create_base("papers"))
    with catalog._db() as db:
        db.execute(
            "INSERT INTO index_jobs VALUES(?,?,?)",
            (str(uuid4()), doc["id"], "private-key broken-json /private/path"),
        )
    result = monitor(catalog)
    assert "INDEX_JOB_INVALID" in result.items[0].issues
    assert "private-key" not in result.model_dump_json()


def test_unrecognized_processing_errors_are_not_exported(catalog):
    doc = imported(catalog, catalog.create_base("papers"))
    catalog.fail(doc["job"]["id"], "private-key /private/path")
    index_job(catalog, doc, error="private-key /private/path")
    item = monitor(catalog, failed_only=True).items[0]
    assert item.parse_error == item.index_job.error_code == "PROCESSING_FAILED"
    assert "private-key" not in item.model_dump_json()


def test_metadata_read_does_not_read_parsed_or_original_files(catalog, monkeypatch):
    imported(catalog, catalog.create_base("papers"))

    def forbidden(*args, **kwargs):
        raise AssertionError("metadata view must not read content")

    monkeypatch.setattr(catalog, "document", forbidden)
    monkeypatch.setattr(catalog, "parsed", forbidden)
    monkeypatch.setattr(catalog, "original", forbidden)
    assert monitor(catalog).scope_total == 1


def test_published_parser_version_and_unknown_status_filter(catalog):
    doc = imported(catalog, catalog.create_base("papers"))
    with catalog._db() as db:
        db.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                doc["current_revision"],
                doc["id"],
                doc["job"]["id"],
                "a" * 64,
                "b" * 64,
                doc["source_sha256"],
                "fixture-parser-2",
                "c" * 64,
                "d" * 64,
                "2026-11-12T00:00:00+00:00",
            ),
        )
        db.execute(
            "UPDATE documents SET status='UNRECOGNIZED',published_revision=? WHERE id=?",
            (doc["current_revision"], doc["id"]),
        )
    result = monitor(catalog, status="UNKNOWN")
    assert result.filtered_total == result.status_counts["UNKNOWN"] == 1
    assert result.items[0].parser_version == "fixture-parser-2"
    assert result.items[0].status == "UNKNOWN"


@pytest.mark.parametrize(
    "options",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"status": "bad"}, {"text": "x" * 201}],
)
def test_invalid_internal_queries_are_rejected(catalog, options):
    with pytest.raises(KnowledgeError, match="REQUEST_INVALID"):
        monitor(catalog, **options)
