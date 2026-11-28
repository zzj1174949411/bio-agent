import http.client
import json
from pathlib import Path

import httpx
import pytest

from bioagent.geo.client import (
    GeoClient,
    GeoDiscoveryError,
    normalize_accession,
)
from bioagent.geo.models import DataKind

FIXTURES = Path("tests/fixtures/geo")


def test_series_reanalysis_table_markers_do_not_break_official_metadata():
    # GSE349075 includes a named reused-data table and a bare end marker.
    original = "^SERIES = GSE12345\n!Series_title = fixture\n!Series_overall_design = \n"
    original += ("\n!series_table_begin = TABLE OF REANALYZED/REUSED DATA -\n"
                 "#Accession = Reused accession\nGSE99999\n!series_table_end\n"
                 "!Series_supplementary_file = ftp://ftp.ncbi.nlm.nih.gov/counts.tsv.gz\n")
    parsed = _client(soft=original).discover("GSE12345")
    assert parsed.accession == "GSE12345"
    assert any(c.file_name == "counts.tsv.gz" for c in parsed.candidates)


def test_large_platform_family_falls_back_to_bounded_series_and_sample_metadata(monkeypatch):
    monkeypatch.setattr("bioagent.geo.client._MAX_METADATA_BYTES", 1024)
    calls = []

    def handler(request):
        if "esummary" in request.url.path:
            return httpx.Response(200, json={"records": []})
        target = request.url.params["targ"]
        calls.append(target)
        if target == "all":
            return httpx.Response(200, content=b"platform data omitted", headers={
                "content-length": "100000000",
            })
        if target == "self":
            return httpx.Response(200, text=(
                "^SERIES = GSE12345\n!Series_title = paired lung study\n"
                "!Series_supplementary_file = ftp://ftp.ncbi.nlm.nih.gov/counts.tsv.gz\n"
            ))
        assert target == "gsm"
        return httpx.Response(200, text=(
            "^SAMPLE = GSM123456\n!Sample_title = L511N\n"
            "!Sample_characteristics_ch1 = tissue: normal lung\n"
            "^SAMPLE = GSM123457\n!Sample_title = L511T\n"
            "!Sample_characteristics_ch1 = tissue: lung tumor\n"
        ))

    source = GeoClient(httpx.Client(transport=httpx.MockTransport(handler))).discover("GSE12345")
    assert calls == ["all", "self", "gsm"]
    assert [sample.title for sample in source.samples] == ["L511N", "L511T"]
    assert source.candidates[0].file_name == "counts.tsv.gz"


def _client(
    soft: str | None = None,
    catalog: dict[str, object] | None = None,
    soft_status: int = 200,
) -> GeoClient:
    soft_body = (FIXTURES / "family.soft").read_text(encoding="utf-8") if soft is None else soft
    catalog_body = (
        json.loads((FIXTURES / "counts_catalog.json").read_text(encoding="utf-8"))
        if catalog is None
        else catalog
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.ncbi.nlm.nih.gov":
            return httpx.Response(soft_status, text=soft_body, request=request)
        if request.url.host == "eutils.ncbi.nlm.nih.gov":
            return httpx.Response(200, json=catalog_body, request=request)
        raise AssertionError(f"unexpected outbound request: {request.url!s}")

    return GeoClient(httpx.Client(transport=httpx.MockTransport(handler)))


def test_accession_normalizes_without_accepting_urls() -> None:
    assert normalize_accession(" gse12345 ") == "GSE12345"
    for invalid in ("https://example.test/GSE12345", "GSM12345", "GSE0", "GSE12 GSE13"):
        with pytest.raises(ValueError, match="^GEO_ACCESSION_INVALID$"):
            normalize_accession(invalid)


def test_discover_parses_soft_metadata_preserving_duplicate_characteristics() -> None:
    source = _client().discover("gse12345")

    assert source.accession == "GSE12345"
    assert source.title == "Synthetic bulk RNA-seq study"
    assert source.organisms == ("Homo sapiens",)
    assert source.platforms == ("GPL99999",)
    assert [sample.accession for sample in source.samples] == [
        "GSM10001",
        "GSM10002",
        "GSM10003",
        "GSM10004",
    ]
    assert [field.value for field in source.samples[0].characteristics] == [
        "condition: Control",
        "tissue: liver",
    ]
    assert all(field.origin == "SOFT" for field in source.samples[0].characteristics)


def test_discover_classifies_and_deterministically_orders_candidates() -> None:
    source = _client().discover("GSE12345")
    found = {candidate.file_name: candidate for candidate in source.candidates}

    assert found["GSE12345_raw_counts_GRCh38.tsv.gz"].data_kind is DataKind.RAW_COUNTS
    assert found["GSE12345_normalized_counts_GRCh38.tsv.gz"].data_kind is DataKind.NORMALIZED
    assert found["GSE12345_gene_annotation.tsv.gz"].data_kind is DataKind.UNSUPPORTED
    assert found["GSE12345_submitter_raw_counts.tsv.gz"].data_kind is DataKind.UNKNOWN
    assert found["GSE12345_TPM.tsv.gz"].data_kind is DataKind.NORMALIZED
    assert found["GSE12345_reads.fastq.gz"].data_kind is DataKind.UNSUPPORTED
    assert found["GSE12345_count_like.txt"].data_kind is DataKind.UNKNOWN
    assert "count" in found["GSE12345_count_like.txt"].evidence[0].lower()
    assert found["GSE12345_count_like.txt"].data_kind is not DataKind.RAW_COUNTS
    assert [candidate.data_kind for candidate in source.candidates] == sorted(
        (candidate.data_kind for candidate in source.candidates),
        key=lambda kind: {
            DataKind.RAW_COUNTS: 0,
            DataKind.UNKNOWN: 1,
            DataKind.NORMALIZED: 2,
            DataKind.UNSUPPORTED: 3,
        }[kind],
    )
    assert [candidate.file_name for candidate in source.importable_candidates] == [
        "GSE12345_raw_counts_GRCh38.tsv.gz",
        "GSE12345_count_like.txt",
        "GSE12345_submitter_raw_counts.tsv.gz",
    ]


def test_no_supported_candidate_has_stable_error_and_reasons() -> None:
    source = _client(
        catalog={"records": []},
        soft=(FIXTURES / "family.soft")
        .read_text(encoding="utf-8")
        .replace("GSE12345_submitter_raw_counts.tsv.gz", "GSE12345_TPM_only.tsv.gz")
        .replace("GSE12345_count_like.txt", "GSE12345_reads_only.fastq.gz"),
    ).discover("GSE12345")

    assert source.error_code == "GEO_NO_SUPPORTED_COUNTS"
    assert source.importable_candidates == ()
    assert source.reasons


@pytest.mark.parametrize(
    ("soft", "status", "message"),
    [
        ("", 404, "GEO_NOT_FOUND"),
        ("", 200, "GEO_NOT_FOUND"),
        ("not a SOFT record", 200, "GEO_SOFT_INVALID"),
        ("^BROKEN = GSE12345\n!Series_title = bad", 200, "GEO_SOFT_INVALID"),
    ],
)
def test_discover_reports_not_found_and_invalid_soft(
    soft: str,
    status: int,
    message: str,
) -> None:
    with pytest.raises(GeoDiscoveryError, match=f"^{message}$"):
        _client(soft=soft, soft_status=status).discover("GSE12345")


def test_discover_reports_mixed_species_and_platforms() -> None:
    source = _client(
        soft=(FIXTURES / "family.soft")
        .read_text(encoding="utf-8")
        .replace("Homo sapiens", "Mus musculus", 1)
        .replace("GPL99999", "GPL11111", 1),
    ).discover("GSE12345")

    assert "GEO_MULTIPLE_ORGANISMS" in source.warnings
    assert "GEO_MULTIPLE_PLATFORMS" in source.warnings


@pytest.mark.parametrize(
    "catalog",
    [
        {"error": "Empty id list - nothing todo"},
        {
            "header": {"type": "esummary", "version": "0.3"},
            "esummaryresult": ["Empty id list - nothing todo"],
        },
    ],
)
def test_real_transport_streams_are_bounded_closed_and_include_family(catalog) -> None:
    from bioagent.geo.transport import GeoTransport

    streams = []

    class Body(httpx.SyncByteStream):
        closed = False

        def __init__(self, body):
            self.body = body

        def __iter__(self):
            yield self.body

        def close(self):
            self.closed = True

    def connector(method, url, addresses, headers, timeout):
        request = httpx.Request(method, url)
        if request.url.host == "www.ncbi.nlm.nih.gov":
            body = (FIXTURES / "family.soft").read_bytes()
        else:
            body = json.dumps(catalog).encode()
        stream = Body(body)
        streams.append((request, stream))
        return httpx.Response(200, stream=stream, request=request)

    source = GeoClient(GeoTransport(resolver=lambda _: ["8.8.8.8"], connector=connector)).discover(
        "GSE12345"
    )
    assert len(source.samples) == 4
    assert streams[0][0].url.params["targ"] == "all"
    assert all(stream.closed for _, stream in streams)
    assert source.importable_candidates  # optional catalog failure keeps submitter files


@pytest.mark.parametrize("declared", [True, False])
def test_streaming_metadata_limit_stops_reading_and_closes(monkeypatch, declared):
    from bioagent.geo import client as module
    from bioagent.geo.transport import GeoTransport

    monkeypatch.setattr(module, "_MAX_METADATA_BYTES", 8)

    class Body(httpx.SyncByteStream):
        read_count = 0
        closed = False

        def __iter__(self):
            for _ in range(10):
                self.read_count += 1
                yield b"12345"

        def close(self):
            self.closed = True

    body = Body()

    def connector(method, url, addresses, headers, timeout):
        return httpx.Response(
            200,
            stream=body,
            headers={"Content-Length": "50"} if declared else {},
            request=httpx.Request(method, url),
        )

    transport = GeoTransport(resolver=lambda _: ["8.8.8.8"], connector=connector)
    with pytest.raises(GeoDiscoveryError, match="GEO_METADATA_TOO_LARGE"):
        GeoClient(transport).discover("GSE12345")
    assert body.closed
    # The bounded fallback retries only the smaller series endpoint; if that is
    # also oversized it stops, with each response still limited to two blocks.
    assert body.read_count == (0 if declared else 4)


@pytest.mark.parametrize("phase", ["soft", "catalog"])
@pytest.mark.parametrize(
    "error", [TimeoutError, OSError, httpx.ReadError, httpx.ReadTimeout, http.client.IncompleteRead]
)
def test_metadata_body_read_failures_are_stable_and_closed(phase, error):
    from bioagent.geo.transport import GeoTransport, GeoTransportError

    class BrokenBody(httpx.SyncByteStream):
        closed = False

        def __iter__(self):
            yield b"partial body"
            if error is http.client.IncompleteRead:
                raise error(b"synthetic private transport detail")
            raise error("synthetic private transport detail")

        def close(self):
            self.closed = True

    body = BrokenBody()

    def connector(method, url, addresses, headers, timeout):
        request = httpx.Request(method, url)
        if phase == "catalog" and request.url.host == "www.ncbi.nlm.nih.gov":
            return httpx.Response(200, content=(FIXTURES / "family.soft").read_bytes())
        return httpx.Response(200, stream=body, request=request)

    transport = GeoTransport(resolver=lambda _: ["8.8.8.8"], connector=connector, rate_limiter=None)
    with pytest.raises(GeoTransportError) as caught:
        GeoClient(transport).discover("GSE12345")
    expected = (
        "DOWNLOAD_TIMEOUT"
        if error in {TimeoutError, httpx.ReadTimeout}
        else "DOWNLOAD_NETWORK_ERROR"
    )
    assert caught.value.code == expected
    assert "private" not in str(caught.value)
    assert body.closed
