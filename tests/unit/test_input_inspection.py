import gzip

import pytest

from bioagent.services.datasets import DatasetImportError
from bioagent.services.input_inspection import table_content, unreadable_advice
from bioagent.services.matrices import MatrixService


@pytest.mark.parametrize(
    "suffix,raw",
    [
        (".dat", b"Gene;A;B\ng1;1;2\ng2;3;4\n"),
        ("", b"Gene\tA\tB\ng1\t1\t2\n"),
        (".csv", b"Gene\tA\tB\ng1\t1\t2\n"),
        (".gz", gzip.compress(b"Gene,A,B\ng1,1,2\n")),
    ],
)
def test_content_detected_before_extension(tmp_path, suffix, raw):
    store = MatrixService(tmp_path / "db")
    draft = store.upload("chat", raw, suffix)
    assert draft["headers"] == ["Gene", "A", "B"]
    assert draft["inspection"]["recommendations"]
    assert store.latest("chat")["sha256"] == draft["sha256"]
    assert "run_id" not in draft


@pytest.mark.parametrize("raw", [b"%PDF-1.7\x00abc", b"PK\x03\x04binary", b"", b"a,b\nc\n"])
def test_unparsed_file_keeps_inspection_and_advice(tmp_path, raw):
    store = MatrixService(tmp_path / "db")
    draft = store.upload("chat", raw, ".anything")
    assert draft["status"] == "INSPECTED"
    assert draft["headers"] == []
    assert draft["inspection"]["recommendations"]
    assert store.latest("chat") == draft
    assert "run_id" not in draft


def test_decimal_values_get_advice_without_forcing_counts(tmp_path):
    draft = MatrixService(tmp_path / "db").upload("chat", b"id,A,B\ng1,1.5,2\n", ".txt")
    assert draft["status"] == "DRAFT"
    assert draft["inspection"]["fractional_values"] == 1
    assert any("小数" in s for s in draft["inspection"]["recommendations"])


def test_decompression_respects_the_existing_size_limit():
    with pytest.raises(DatasetImportError, match="UPLOAD_TOO_LARGE"):
        table_content(gzip.compress(b"x" * 10001), 10000)


def test_compressed_special_formats_and_text_have_readable_findings():
    vcf = unreadable_advice(gzip.compress(b"##fileformat=VCFv4.2\n"), "INPUT_SPECIAL_FORMAT")
    assert "VCF" in vcf["summary"]
    text = unreadable_advice(gzip.compress(b"research question"), "INPUT_UNRECOGNIZED_TABLE")
    assert text["text_preview"] == "research question"


def test_plain_text_is_available_for_discussion_with_explicit_preview_scope(tmp_path):
    text = "我希望研究药物处理后的表达变化，请评估实验设计。" * 200
    store = MatrixService(tmp_path / "db")
    draft = store.upload("chat", text.encode(), ".txt")
    inspection = store.context("chat")["inspection"]
    assert inspection["text_preview"] == text[:4096]
    assert inspection["preview_truncated"] is True
    assert draft["status"] == "INSPECTED"
    assert store.context("another-chat") is None
