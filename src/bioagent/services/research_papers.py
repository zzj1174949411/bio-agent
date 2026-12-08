"""Read-only registry and bounded preparation for independently reproduced papers."""

from __future__ import annotations

import csv
import gzip
import io
import json
import re
import shutil
import sqlite3
import tarfile
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Annotated, Any
from urllib.parse import urljoin, urlsplit
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field, JsonValue

_ROOT = Path(__file__).resolve().parents[3] / "r/research"
_REGISTRY = {"law-rnaseq123-v2": "paper-law-v2.json"}
_CHECKSUM = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
_JSON_PREFIX = "glimma.storage.chartData.push(glimma.transform.toRowMajor("
_MAX_TEXT = 2 * 1024 * 1024


class PaperInputError(ValueError):
    def __init__(self, code: str, status: int = 422) -> None:
        self.code = code
        self.status = status
        super().__init__(code)


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PaperAsset(_Record):
    id: str
    title: str
    url: str
    sha256: _CHECKSUM
    max_bytes: int
    use: str
    redirect_hosts: tuple[str, ...] = ()


class PaperSample(_Record):
    accession: str
    id: str
    group: str
    lane: str


class PaperCheck(_Record):
    metric: str
    expected: JsonValue = None
    tolerance: float = 0
    range: tuple[float, float] | None = None


class PaperTarget(_Record):
    id: str
    label: str
    page: int
    method: str
    comparison: str
    artifacts: tuple[str, ...]
    checks: tuple[PaperCheck, ...]
    reference: str


class CameraReference(_Record):
    contrast: str
    set: str
    genes: int
    direction: str
    pvalue: float
    fdr: float


class PaperDefinition(_Record):
    id: str
    doi: str
    version: str
    citation: str
    article: str
    pdf: str
    pdf_sha256: _CHECKSUM
    accession: str
    implementation: str
    configuration: str
    preparation: str
    sources: tuple[PaperAsset, ...]
    samples: tuple[PaperSample, ...]
    targets: tuple[PaperTarget, ...]
    camera_reference: tuple[CameraReference, ...]


class PaperCatalog(_Record):
    items: tuple[PaperDefinition, ...]


def read_paper(identity: str) -> PaperDefinition:
    configuration = _REGISTRY.get(identity)
    if configuration is None:
        raise PaperInputError("RESEARCH_PAPER_UNKNOWN", 404)
    return PaperDefinition.model_validate_json((_ROOT / configuration).read_bytes())


def find_papers(doi: str) -> PaperCatalog:
    query = doi.strip().lower().removeprefix("https://doi.org/")
    papers = (read_paper(identity) for identity in _REGISTRY)
    return PaperCatalog(items=tuple(paper for paper in papers if not query or paper.doi == query))


def _matches(path: Path, asset: PaperAsset) -> bool:
    if path.is_symlink() or not path.is_file() or path.stat().st_size > asset.max_bytes:
        return False
    with path.open("rb") as content:
        digest = sha256()
        for block in iter(lambda: content.read(65536), b""):
            digest.update(block)
    return digest.hexdigest() == asset.sha256


def _write_bounded(blocks: Iterable[bytes], path: Path, limit: int, deadline: float) -> None:
    total = 0
    with path.open("xb") as output:
        for block in blocks:
            total += len(block)
            if total > limit or monotonic() > deadline:
                raise PaperInputError("RESEARCH_PAPER_SOURCE_LIMIT", 502)
            output.write(block)


def _save_response(
    response: httpx.Response, asset: PaperAsset, path: Path, deadline: float,
) -> None:
    encoding = response.headers.get("content-encoding", "identity").lower().strip()
    chunks = response.iter_raw(chunk_size=65536)
    if encoding == "identity":
        _write_bounded(chunks, path, asset.max_bytes, deadline)
        return
    if encoding not in {"gzip", "x-gzip"}:
        raise PaperInputError("RESEARCH_PAPER_SOURCE_UNAVAILABLE", 502)
    wire = path.with_suffix(".wire")
    try:
        _write_bounded(chunks, wire, asset.max_bytes, deadline)
        if _matches(wire, asset):
            wire.replace(path)
        else:
            with gzip.open(wire, "rb") as decoded:
                _write_bounded(
                    iter(lambda: decoded.read(65536), b""), path, asset.max_bytes, deadline,
                )
    finally:
        wire.unlink(missing_ok=True)


def _download(asset: PaperAsset, path: Path) -> None:
    deadline = monotonic() + 120
    url = asset.url
    hosts = {urlsplit(url).hostname, *asset.redirect_hosts}
    with httpx.Client(follow_redirects=False, timeout=20) as client:
        for _ in range(4):
            with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    parsed = urlsplit(url)
                    if (
                        parsed.scheme != "https" or parsed.hostname not in hosts
                        or parsed.username is not None or parsed.password is not None
                        or parsed.port not in {None, 443}
                    ):
                        raise PaperInputError("RESEARCH_PAPER_SOURCE_UNAVAILABLE", 502)
                    continue
                response.raise_for_status()
                _save_response(response, asset, path, deadline)
                return
    raise PaperInputError("RESEARCH_PAPER_SOURCE_UNAVAILABLE", 502)


def _verified_asset(asset: PaperAsset, cache: Path) -> Path:
    destination = cache / f"{asset.sha256}.bin"
    if _matches(destination, asset):
        return destination
    candidate = cache / f"{uuid4().hex}.part"
    try:
        _download(asset, candidate)
        if not _matches(candidate, asset):
            raise PaperInputError("RESEARCH_PAPER_SOURCE_CHECKSUM", 502)
        candidate.replace(destination)
    except (httpx.HTTPError, EOFError, KeyError, OSError) as error:
        if _matches(destination, asset):
            return destination
        raise PaperInputError("RESEARCH_PAPER_SOURCE_UNAVAILABLE", 502) from error
    finally:
        candidate.unlink(missing_ok=True)
    return destination


def _tsv(header: Sequence[str], rows: Sequence[Sequence[object]]) -> bytes:
    buffer = io.StringIO(newline="")
    table = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    table.writerow(header)
    table.writerows(rows)
    return buffer.getvalue().encode()


def _geo_counts(path: Path, samples: Sequence[PaperSample]) -> tuple[tuple[str, ...], bytes]:
    genes: tuple[str, ...] = ()
    columns = []
    with tarfile.open(path, "r:") as archive:
        for sample in samples:
            member = archive.getmember(f"{sample.accession}_{sample.id}.txt.gz")
            if not member.isfile() or member.size > _MAX_TEXT:
                raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
            handle = archive.extractfile(member)
            if handle is None:
                raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
            with handle, gzip.GzipFile(fileobj=handle) as content:
                raw = content.read(_MAX_TEXT + 1)
            if len(raw) > _MAX_TEXT:
                raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
            stream = csv.reader(io.StringIO(raw.decode()), delimiter="\t")
            if next(stream, None) != ["EntrezID", "GeneLength", "Count"]:
                raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
            counts: dict[str, int] = {}
            for feature, _, count in stream:
                if feature in counts or not feature.isascii() or not feature.isdecimal():
                    raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
                value = int(count)
                if not 0 <= value < 2**31:
                    raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
                counts[feature] = value
            if not genes:
                genes = tuple(counts)
            if counts.keys() != set(genes):
                raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
            columns.append(tuple(counts[feature] for feature in genes))
    by_gene = zip(genes, zip(*columns, strict=True), strict=True)
    return genes, _tsv(
        ["feature_id", *(sample.id for sample in samples)],
        [(feature, *values) for feature, values in by_gene],
    )


def _query_annotation(path: Path, member: str, sql: str, folder: Path) -> list[tuple[str, str]]:
    sqlite_file = folder / "annotation.sqlite"
    try:
        # Only this exact sqlite member is copied. R package code is never extracted or run.
        with tarfile.open(path, "r|gz") as archive:
            for item in archive:
                if item.name == member and item.isfile() and item.size <= 280 * 1024**2:
                    handle = archive.extractfile(item)
                    if handle is None:
                        raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
                    with handle, sqlite_file.open("xb") as file:
                        shutil.copyfileobj(handle, file, length=65536)
                    break
            else:
                raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
        uri = f"{sqlite_file.as_uri()}?mode=ro&immutable=1"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            return [(str(feature), str(value)) for feature, value in db.execute(sql)]
    finally:
        sqlite_file.unlink(missing_ok=True)


def _historical_annotation(
    assets: Mapping[str, Path], genes: Sequence[str], folder: Path,
) -> bytes:
    symbols = dict(_query_annotation(
        assets["org_annotation"], "org.Mm.eg.db/inst/extdata/org.Mm.eg.sqlite",
        "SELECT g.gene_id, i.symbol FROM genes g JOIN gene_info i ON g._id=i._id",
        folder,
    ))
    txdb = "TxDb.Mmusculus.UCSC.mm10.knownGene"
    chromosomes: dict[str, dict[str, None]] = defaultdict(dict)
    for feature, chromosome in _query_annotation(
        assets["tx_annotation"], f"{txdb}/inst/extdata/{txdb}.sqlite",
        "SELECT g.gene_id, t.tx_chrom FROM gene g "
        "JOIN transcript t USING (_tx_id) ORDER BY t._tx_id",
        folder,
    ):
        chromosomes[feature][chromosome] = None
    return _tsv(["feature_id", "symbol", "chromosome", "mappings"], [
        (gene, symbols.get(gene, ""), next(iter(chromosomes.get(gene, {})), ""),
         max(1, len(chromosomes.get(gene, {}))))
        for gene in genes
    ])


def _author_data(path: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    # Extract two literal JSON objects from the pinned author file. Never evaluate JavaScript.
    sections = path.read_text(encoding="utf-8").split(_JSON_PREFIX)
    if len(sections) != 3:
        raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
    decoder = json.JSONDecoder()
    first = decoder.raw_decode(sections[1])[0]
    second = decoder.raw_decode(sections[2])[0]
    if not isinstance(first, dict) or not isinstance(second, dict):
        raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
    return first, second


def prepare_paper_inputs(paper: PaperDefinition, cache: Path) -> dict[str, bytes]:
    cache = cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    assets = {item.id: _verified_asset(item, cache) for item in paper.sources}
    try:
        genes, matrix = _geo_counts(assets["counts"], paper.samples)
        with TemporaryDirectory(prefix="annotation-", dir=cache) as directory:
            annotation = _historical_annotation(assets, genes, Path(directory))
        md, md_samples = _author_data(assets["md_reference"])
        mds, variance = _author_data(assets["mds_reference"])
        if any(not re.fullmatch(r"[0-9]+", gene) for gene in md["ENTREZID"]):
            raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID")
        comparison = json.dumps(
            {"md": md, "md_samples": md_samples, "mds": mds, "variance": variance},
            separators=(",", ":"), allow_nan=False,
        ).encode()
        return {
            "counts": matrix,
            "metadata": _tsv(["sample_id", "accession", "group", "lane"], [
                (sample.id, sample.accession, sample.group, sample.lane) for sample in paper.samples
            ]),
            "paper_annotations": annotation,
            "paper_reference": comparison,
            "paper_gene_sets": assets["gene_sets"].read_bytes(),
        }
    except PaperInputError:
        raise
    except (EOFError, KeyError, OSError, ValueError, sqlite3.Error, tarfile.TarError) as error:
        raise PaperInputError("RESEARCH_PAPER_INPUT_INVALID") from error
