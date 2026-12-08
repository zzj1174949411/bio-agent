"""Deterministic input preparation for files acquired in a chat."""

import csv
import gzip
import zlib
from io import BytesIO, StringIO

from bioagent.services.datasets import DatasetImportError
from bioagent.services.input_inspection import table_content


class ResearchInputError(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


def _prefix(raw: bytes) -> bytes:
    if raw.startswith(b"\x1f\x8b"):
        try:
            with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
                return stream.read(65536)
        except (OSError, EOFError, zlib.error) as error:
            raise ResearchInputError("INPUT_INVALID_GZIP") from error
    return raw[:65536]


def prepare_input(slot: str, raw: bytes, max_bytes: int) -> bytes:
    if slot == "vcf":
        if not _prefix(raw).startswith(b"##fileformat=VCF"):
            raise ResearchInputError("RESEARCH_VCF_INVALID")
        return raw
    if slot == "matrix":
        if not _prefix(raw).startswith(b"%%MatrixMarket matrix coordinate"):
            raise ResearchInputError("RESEARCH_MATRIX_INVALID")
        return raw
    if slot in {"features", "barcodes"}:
        sample = _prefix(raw)
        if b"\x00" in sample or not sample.strip():
            raise ResearchInputError("RESEARCH_INPUT_INVALID")
        return raw
    if slot == "gene_sets":
        # GMT has variable row widths and no header.
        if raw.startswith(b"\x1f\x8b"):
            try:
                with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
                    raw = stream.read(max_bytes + 1)
            except (OSError, EOFError, zlib.error) as error:
                raise ResearchInputError("INPUT_INVALID_GZIP") from error
        if len(raw) > max_bytes or not raw or any(
            line.count(b"\t") < 2 for line in raw.splitlines()
        ):
            raise ResearchInputError("RESEARCH_GMT_INVALID")
        return raw
    if slot not in {"counts", "metadata", "abundance", "statistics", "positions"}:
        raise ResearchInputError("RESEARCH_UPLOADS_INVALID")
    try:
        content, delimiter = table_content(raw, max_bytes)
        rows = csv.reader(StringIO(content.decode()), delimiter=delimiter, strict=True)
        header = next(rows)
        requirements = {
            "metadata": {"sample_id"}, "statistics": {"feature_id", "log2FoldChange", "padj"},
        }.get(slot, set())
        if not requirements <= set(header) or len(set(header)) != len(header):
            raise ResearchInputError("RESEARCH_INPUT_INVALID")
        if delimiter in {"\t", ","} and (slot != "positions" or delimiter == ","):
            return content
        output = StringIO()
        writer = csv.writer(output, delimiter="," if slot == "positions" else "\t")
        writer.writerow(header)
        writer.writerows(rows)
        prepared = output.getvalue().encode()
        if len(prepared) > max_bytes:
            raise ResearchInputError("RESEARCH_UPLOAD_SIZE")
        return prepared
    except (DatasetImportError, StopIteration, csv.Error) as error:
        code = error.code if isinstance(error, DatasetImportError) else "RESEARCH_INPUT_INVALID"
        raise ResearchInputError(code) from error
