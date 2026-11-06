import gzip
from pathlib import Path

import pytest

from bioagent.tools.single_cell_qc import QCError, summarize_counts

MATRIX = """%%MatrixMarket matrix coordinate integer general
% gene x cell
3 3 5
1 1 2
2 1 6
3 1 2
1 2 4
2 2 1
"""


@pytest.fixture
def mex(tmp_path: Path) -> Path:
    (tmp_path / "matrix.mtx").write_text(MATRIX, encoding="utf-8")
    (tmp_path / "features.tsv").write_text(
        "mt\tMT-ND1\tGene Expression\na\tGENE_A\tGene Expression\n"
        "b\tGENE_B\tGene Expression\n",
        encoding="utf-8",
    )
    (tmp_path / "barcodes.tsv").write_text("cell-a\ncell-b\ncell-c\n", encoding="utf-8")
    return tmp_path


def test_sparse_qc_counts_zero_libraries_and_mitochondrial_fraction(mex: Path) -> None:
    result = summarize_counts(mex)
    assert result["cells"] == 3
    assert result["features"] == 3
    assert result["total_counts"] == 15
    assert result["zero_count_cells"] == 1
    assert result["median_counts_per_cell"] == 5
    assert result["median_detected_genes_per_cell"] == 2
    assert result["median_mito_percent_nonempty_cells"] == 50
    assert "cell-a" not in str(result)


def test_accepts_gzip_and_reports_unknown_mitochondrial_fraction(mex: Path) -> None:
    for name in ("matrix.mtx", "features.tsv", "barcodes.tsv"):
        path = mex / name
        data = path.read_bytes().replace(b"MT-ND1", b"GENE_C")
        (mex / (name + ".gz")).write_bytes(gzip.compress(data))
        path.unlink()
    assert summarize_counts(mex)["median_mito_percent_nonempty_cells"] is None


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ("3 3 5", "3 4 5", "QC_DIMENSIONS_MISMATCH"),
        ("1 2 4", "1 1 4", "QC_DUPLICATE_COORDINATE"),
        ("1 2 4", "1 2 -4", "QC_INVALID_COUNT"),
        ("1 2 4", "1 2 4.2", "QC_INVALID_COUNT"),
        ("1 2 4", "4 2 4", "QC_INVALID_COORDINATE"),
        ("3 3 5", "3 3 4", "QC_ENTRY_COUNT_MISMATCH"),
        ("3 3 5", "3 3 3000001", "QC_LIMIT_EXCEEDED"),
        ("integer general", "real general", "QC_EXPECTS_INTEGER_COORDINATES"),
    ],
)
def test_invalid_matrix_fails_closed(mex: Path, old: str, new: str, code: str) -> None:
    (mex / "matrix.mtx").write_text(MATRIX.replace(old, new), encoding="utf-8")
    with pytest.raises(QCError, match=code):
        summarize_counts(mex)
