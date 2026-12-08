"""Paper input transport and independent numeric comparison."""

import gzip
from hashlib import sha256

import httpx
import pytest

from bioagent.services import research_papers
from bioagent.services.research_paper_report import _mds_comparison, _same_printed
from bioagent.services.research_papers import PaperAsset, PaperInputError


@pytest.mark.parametrize("limit", [100, 50])
def test_official_legacy_gzip_response_checks_the_representation(monkeypatch, tmp_path, limit):
    content = b"RDX2:" + b"r" * 90
    source = PaperAsset(
        id="gene_sets", title="fixed input", url="https://example.org/source",
        sha256=sha256(content).hexdigest(), use="fixture", max_bytes=limit,
    )
    client = httpx.Client
    transport = httpx.MockTransport(lambda request: httpx.Response(
        200, headers={"Content-Encoding": "x-gzip"},
        stream=httpx.ByteStream(gzip.compress(content)),
    ))
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client(transport=transport, **kwargs))
    if limit >= len(content):
        assert research_papers._verified_asset(source, tmp_path).read_bytes() == content
    else:
        with pytest.raises(PaperInputError, match="RESEARCH_PAPER_SOURCE_LIMIT"):
            research_papers._verified_asset(source, tmp_path)
        assert not tuple(tmp_path.iterdir())


def test_mds_evidence_allows_axis_sign_flips_and_detects_coordinate_drift():
    published = {f"dim{dimension}": [-1.578, 1.578] for dimension in range(1, 9)}
    published["group"] = ["Basal", "ML"]
    published["lane"] = ["L004", "L008"]
    scores = [
        {"group": group, "lane": lane, **{
            f"dim{i}": .0001 + sign * 1.578 for i in range(1, 9)
        }}
        for group, lane, sign in (("Basal", "L004", 1), ("ML", "L008", -1))
    ]
    original = {"mds": published, "variance": {"eigen": [.125] * 8}}
    calculated = {"scores": scores, "dimensions": [{"proportion": .125}] * 8}
    assert _mds_comparison(original, calculated)["mds_coordinate_mismatches"] == 0
    scores[1]["dim4"] = 1
    assert _mds_comparison(original, calculated)["mds_coordinate_mismatches"] == 1


def test_published_precision_is_relative_to_the_number_of_significant_digits():
    assert _same_printed(1.43989e-13, 1.44e-13, 3)
    assert not _same_printed(1.442e-13, 1.44e-13, 4)
    assert not _same_printed(1e-20, 0, 4)
