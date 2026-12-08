"""Bounded, read-only QC for a local 10x Gene Expression MEX directory."""

import gzip
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path
from statistics import median

MAX_FILE_BYTES = 128 * 1024 * 1024
MAX_LINE_BYTES = 4096
MAX_FEATURES = 100_000
MAX_CELLS = 20_000
MAX_ENTRIES = 3_000_000
MAX_COUNT = 2**31 - 1


class QCError(ValueError):
    """A stable error code without filenames or raw data."""


def _lines(root: Path, name: str, digests: dict[str, str]) -> Iterator[str]:
    options = [root / name, root / (name + ".gz")]
    matches = [path for path in options if path.exists() or path.is_symlink()]
    if len(matches) != 1:
        raise QCError("QC_EXPECTS_ONE_FILE_PER_MEX_COMPONENT")
    path = matches[0]
    if path.is_symlink() or path.resolve().parent != root or not path.is_file():
        raise QCError("QC_INPUT_UNREADABLE")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise QCError("QC_LIMIT_EXCEEDED")
    opener = gzip.open if path.suffix == ".gz" else open
    digest = sha256()
    size = 0
    with opener(path, "rb") as stream:
        while line := stream.readline(MAX_LINE_BYTES + 1):
            size += len(line)
            if len(line) > MAX_LINE_BYTES or size > MAX_FILE_BYTES:
                raise QCError("QC_LIMIT_EXCEEDED")
            digest.update(line)
            yield line.decode("utf-8").rstrip("\r\n")
    digests[name] = digest.hexdigest()


def _feature_flags(lines: Iterator[str]) -> list[bool]:
    features: set[str] = set()
    flags: list[bool] = []
    for line in lines:
        fields = line.split("\t")
        if len(fields) not in (2, 3) or not fields[0] or not fields[1]:
            raise QCError("QC_INVALID_FEATURES")
        if len(fields) == 3 and fields[2] != "Gene Expression":
            raise QCError("QC_EXPECTS_GENE_EXPRESSION")
        if fields[0] in features:
            raise QCError("QC_INVALID_FEATURES")
        features.add(fields[0])
        flags.append(fields[1].upper().startswith("MT-"))
        if len(flags) > MAX_FEATURES:
            raise QCError("QC_LIMIT_EXCEEDED")
    return flags


def _barcode_count(lines: Iterator[str]) -> int:
    barcodes: set[str] = set()
    for line in lines:
        if not line or len(line.split()) != 1 or line.strip() != line or line in barcodes:
            raise QCError("QC_INVALID_BARCODES")
        barcodes.add(line)
        if len(barcodes) > MAX_CELLS:
            raise QCError("QC_LIMIT_EXCEEDED")
    return len(barcodes)


def _uint(text: str, code: str) -> int:
    if len(text) > 10 or not text.isascii() or not text.isdecimal():
        raise QCError(code)
    return int(text)


def _matrix_qc(matrix: Iterator[str], mito_flags: list[bool], cells: int) -> dict[str, object]:
    if next(matrix, "").lower() != "%%matrixmarket matrix coordinate integer general":
        raise QCError("QC_EXPECTS_INTEGER_COORDINATES")
    dimension = next((line for line in matrix if not line.startswith("%")), "").split()
    if len(dimension) != 3:
        raise QCError("QC_INVALID_DIMENSIONS")
    features, columns, entries = (_uint(value, "QC_INVALID_DIMENSIONS") for value in dimension)
    if entries > MAX_ENTRIES or columns > MAX_CELLS or features > MAX_FEATURES:
        raise QCError("QC_LIMIT_EXCEEDED")
    if features != len(mito_flags) or columns != cells or not features or not cells:
        raise QCError("QC_DIMENSIONS_MISMATCH")
    totals = [0] * cells
    detected = [0] * cells
    mito_counts = [0] * cells
    coordinates: set[int] = set()
    for index, line in enumerate(matrix):
        if index >= entries:
            raise QCError("QC_ENTRY_COUNT_MISMATCH")
        parts = line.split()
        if len(parts) != 3:
            raise QCError("QC_INVALID_COORDINATE")
        gene = _uint(parts[0], "QC_INVALID_COORDINATE") - 1
        cell = _uint(parts[1], "QC_INVALID_COORDINATE") - 1
        count = _uint(parts[2], "QC_INVALID_COUNT")
        if not 0 <= gene < features or not 0 <= cell < cells:
            raise QCError("QC_INVALID_COORDINATE")
        if count > MAX_COUNT:
            raise QCError("QC_INVALID_COUNT")
        coord = cell * features + gene
        if coord in coordinates:
            raise QCError("QC_DUPLICATE_COORDINATE")
        coordinates.add(coord)
        totals[cell] += count
        detected[cell] += count > 0
        if mito_flags[gene]:
            mito_counts[cell] += count
    if len(coordinates) != entries:
        raise QCError("QC_ENTRY_COUNT_MISMATCH")
    mito_genes = sum(mito_flags)
    mito_percent = [
        100 * mito / total
        for mito, total in zip(mito_counts, totals, strict=True)
        if total > 0 and mito_genes
    ]
    return {
        "cells": cells,
        "features": features,
        "total_counts": sum(totals),
        "zero_count_cells": totals.count(0),
        "median_counts_per_cell": median(totals),
        "median_detected_genes_per_cell": median(detected),
        "features_with_mito_symbol_prefix": mito_genes,
        "median_mito_percent_nonempty_cells": median(mito_percent) if mito_percent else None,
    }


def summarize_counts(directory: Path) -> dict[str, object]:
    """Summarize raw integer counts. Input hashes describe decompressed bytes."""
    try:
        root = directory.resolve(strict=True)
        if not root.is_dir():
            raise QCError("QC_INPUT_UNREADABLE")
        hashes: dict[str, str] = {}
        flags = _feature_flags(_lines(root, "features.tsv", hashes))
        cells = _barcode_count(_lines(root, "barcodes.tsv", hashes))
        summary = _matrix_qc(_lines(root, "matrix.mtx", hashes), flags, cells)
        return {"status": "completed", "input_sha256": hashes, **summary}
    except (OSError, EOFError, UnicodeError) as exc:
        raise QCError("QC_INPUT_UNREADABLE") from exc
