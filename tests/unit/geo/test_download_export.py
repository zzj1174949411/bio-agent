from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID, uuid4

import pytest

from bioagent.geo.download import DownloadResult
from bioagent.geo.models import Compression, DataKind, GeoCandidate, GeoSource
from bioagent.geo.repository import GeoRepository
from bioagent.geo.service import GeoImportService, GeoServiceError

CONTENT = b"gene\tsample1\tsample2\nA\t1\t2\n"


class Discovery:
    def discover(self, accession):
        source_id = uuid4()
        candidate = GeoCandidate(
            id=uuid4(), source_id=source_id, accession=accession,
            url="https://ftp.ncbi.nlm.nih.gov/counts.tsv", file_name="counts.tsv",
            data_kind=DataKind.RAW_COUNTS, compression=Compression.NONE, evidence=("fixture",),
        )
        return GeoSource(id=source_id, accession=accession, candidates=(candidate,),
                         retrieved_at=datetime.now(UTC))


class Downloader:
    def download(self, url, destination, **kwargs):
        destination.write_bytes(CONTENT)
        return DownloadResult(destination, sha256(CONTENT).hexdigest(), len(CONTENT),
                              None, None, None)


def wait(read):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        state = read()
        if state["status"] not in {"DISCOVERING", "DOWNLOADING"}:
            return state
        sleep(0.01)
    pytest.fail("GEO operation did not finish")


@pytest.fixture
def downloaded(tmp_path):
    service = GeoImportService(GeoRepository(tmp_path / "sources"), Discovery(),
                               Downloader(), object())
    owner, turn = uuid4(), uuid4()
    source = service.create_source("GSE123", conversation_id=str(owner), turn_id=str(turn))
    source = wait(lambda: service.get_source(source["id"]))
    try:
        yield service, source, owner, tmp_path
    finally:
        service.close()


def test_requested_download_exports_original_filename_and_hash(downloaded):
    service, source, owner, root = downloaded
    target = root / "project" / "downloads"
    imported = service.request_import(source["id"], source["source"]["candidates"][0]["id"],
                                      source["revision"], prepare_mapping=False,
                                      export_directory=str(target))
    state = wait(lambda: service.get_import(imported["id"]))
    assert state["status"] == "DOWNLOADED", state
    assert Path(state["saved_path"]) == target.resolve() / "counts.tsv"
    assert Path(state["saved_path"]).read_bytes() == CONTENT
    assert state["raw_sha256"] == sha256(CONTENT).hexdigest()
    evidence = service.verified_download(owner, UUID(source["id"]), UUID(imported["id"]))
    assert evidence.path != Path(state["saved_path"])


def test_export_failure_preserves_verified_download_and_existing_file(downloaded):
    service, source, owner, root = downloaded
    target = root / "selected"
    target.mkdir()
    (target / "counts.tsv").write_bytes(b"user file")
    imported = service.request_import(source["id"], source["source"]["candidates"][0]["id"],
                                      source["revision"], prepare_mapping=False,
                                      export_directory=str(target))
    state = wait(lambda: service.get_import(imported["id"]))
    assert state["status"] == "DOWNLOADED", state
    assert state["export_error_code"] == "DOWNLOAD_TARGET_EXISTS"
    assert not state.get("saved_path")
    assert (target / "counts.tsv").read_bytes() == b"user file"
    service.verified_download(owner, UUID(source["id"]), UUID(imported["id"]))


def test_export_rejects_other_conversation_and_tampered_evidence(downloaded):
    service, source, owner, root = downloaded
    imported = service.request_import(source["id"], source["source"]["candidates"][0]["id"],
                                      source["revision"], prepare_mapping=False)
    wait(lambda: service.get_import(imported["id"]))
    with pytest.raises(GeoServiceError, match="GEO_IMPORT_NOT_FOUND"):
        service.export_download(uuid4(), UUID(source["id"]), UUID(imported["id"]), root / "out")
    evidence = service.verified_download(owner, UUID(source["id"]), UUID(imported["id"]))
    evidence.path.write_bytes(b"changed")
    with pytest.raises(GeoServiceError, match="SOURCE_CHANGED"):
        service.export_download(owner, UUID(source["id"]), UUID(imported["id"]), root / "out")
    assert not (root / "out").exists()


def test_repeat_request_honors_new_directory_without_redownloading(downloaded):
    service, source, owner, root = downloaded
    candidate = source["source"]["candidates"][0]["id"]
    imported = service.request_import(source["id"], candidate, source["revision"],
                                      prepare_mapping=False, export_directory=str(root / "first"))
    wait(lambda: service.get_import(imported["id"]))
    repeated = service.request_import(source["id"], candidate, source["revision"],
                                      prepare_mapping=False, export_directory=str(root / "second"))
    assert repeated["id"] == imported["id"]
    assert Path(repeated["saved_path"]) == (root / "second" / "counts.tsv").resolve()
    assert (root / "first" / "counts.tsv").read_bytes() == CONTENT
    assert (root / "second" / "counts.tsv").read_bytes() == CONTENT


def test_export_rejects_parent_traversal_before_creating_directories(downloaded):
    service, source, owner, root = downloaded
    imported = service.request_import(source["id"], source["source"]["candidates"][0]["id"],
                                      source["revision"], prepare_mapping=False,
                                      export_directory=str(root / "unexpected" / ".." / "out"))
    state = wait(lambda: service.get_import(imported["id"]))
    assert state["export_error_code"] == "DOWNLOAD_PATH_REJECTED"
    assert not (root / "unexpected").exists()


def test_invalid_save_directory_does_not_hide_completed_download(downloaded):
    service, source, owner, root = downloaded
    imported = service.request_import(source["id"], source["source"]["candidates"][0]["id"],
                                      source["revision"], prepare_mapping=False,
                                      export_directory=str(root / "invalid\x00directory"))
    state = wait(lambda: service.get_import(imported["id"]))
    assert state["status"] == "DOWNLOADED", state
    assert state["export_error_code"] == "DOWNLOAD_PATH_REJECTED"
    service.verified_download(owner, UUID(source["id"]), UUID(imported["id"]))
