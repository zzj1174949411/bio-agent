"""Approval-bound local analysis pipelines for the workbench."""

from __future__ import annotations

import base64
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from html import escape
from importlib.metadata import distributions
from pathlib import Path
from platform import python_version
from tempfile import TemporaryDirectory
from threading import RLock
from time import monotonic
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, model_validator

from bioagent.datasets.parser import load_dataset
from bioagent.datasets.validator import validate_dataset
from bioagent.domain.plans import Comparison
from bioagent.domain.progress import TaskProgress
from bioagent.execution.job_runner import LocalJobRunner
from bioagent.execution.r_runner import RExecutionCancelledError, RRunner, RRunnerError
from bioagent.geo.service import GeoImportService, GeoServiceError
from bioagent.services.research_inputs import ResearchInputError, prepare_input
from bioagent.services.research_paper_report import (
    DATA_ARTIFACTS,
    VIEW_SCRIPT,
    paper_report,
    publish_paper,
)
from bioagent.services.research_papers import PaperInputError, prepare_paper_inputs, read_paper
from bioagent.services.research_progress import load_progress, record_progress, research_steps
from bioagent.workflows.capabilities import BULK_DIFFERENTIAL_EXPRESSION, Capability

UPLOAD_BYTES = 32 * 1024 * 1024
FILES = {
    "counts": "counts.txt",
    "metadata": "metadata.txt",
    "statistics": "statistics.txt",
    "gene_sets": "gene_sets.gmt",
    "matrix": "matrix.mtx",
    "features": "features.tsv",
    "barcodes": "barcodes.tsv",
    "positions": "positions.csv",
    "abundance": "abundances.txt",
    "vcf": "variants.vcf",
    "paper_annotations": "paper_annotations.tsv",
    "paper_reference": "paper_reference.json",
    "paper_gene_sets": "paper_gene_sets.rdata",
}
_LABELS = {
    "edger": "edgeR quasi-likelihood",
    "limma-voom": "limma-voom",
    "batch": "Batch correction of TMM log-CPM",
    "pathway": "Pathway over-representation",
    "scrna": "Seurat single-cell RNA-seq",
    "spatial": "Visium spatial transcriptomics",
    "proteomics": "Protein abundance with limma",
    "genome": "Genome variant call set QC",
}
_EXPECTED = {
    "edger": {"differential.csv", "significant.csv", "pca.csv", "pca.png", "volcano.png"},
    "limma-voom": {"differential.csv", "significant.csv", "pca.csv", "pca.png", "volcano.png"},
    "batch": {"pca.csv", "pca.png"},
    "spatial": {"spots.csv", "pca.csv", "spatial_domains.png", "spatial_qc.png"},
    "proteomics": {
        "differential.csv", "significant.csv", "pca.csv", "pca.png", "volcano.png",
        "missingness.csv", "missingness.png",
    },
    "genome": {"variant_types.csv", "contigs.csv", "filters.csv", "sample_qc.csv", "variants.png"},
    "pathway": {"pathways.csv", "pathways.png"},
    "scrna": {"qc.csv", "qc.png", "clusters.csv", "pca.csv", "features.csv", "umap.png",
              "markers.csv", "cells.rds"},
}
_PACKAGES = {
    "edger": ("edgeR", "limma", "statmod"),
    "limma-voom": ("edgeR", "limma", "statmod"),
    "batch": ("edgeR", "limma"),
    "pathway": (),
    "scrna": ("Seurat", "Matrix", "uwot", "igraph"),
    "spatial": ("Matrix", "irlba", "RANN"),
    "proteomics": ("limma",),
    "genome": (),
    "paper": ("edgeR", "limma", "gplots", "RColorBrewer", "statmod"),
}
_METHOD_PACKAGE = {
    "edger": "edgeR", "limma-voom": "limma", "batch": "limma", "scrna": "Seurat",
    "spatial": "Matrix", "proteomics": "limma", "paper": "edgeR",
}
_INPUTS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "edger": (frozenset({"counts", "metadata"}), frozenset({"gene_sets"})),
    "limma-voom": (frozenset({"counts", "metadata"}), frozenset({"gene_sets"})),
    "batch": (frozenset({"counts", "metadata"}), frozenset()),
    "pathway": (frozenset({"statistics", "gene_sets"}), frozenset()),
    "scrna": (frozenset({"matrix", "features", "barcodes"}), frozenset({"gene_sets"})),
    "spatial": (frozenset({"matrix", "features", "barcodes", "positions"}), frozenset()),
    "proteomics": (frozenset({"abundance", "metadata"}), frozenset()),
    "genome": (frozenset({"vcf"}), frozenset()),
    "paper": (frozenset({
        "counts", "metadata", "paper_annotations", "paper_reference", "paper_gene_sets",
    }), frozenset()),
}


class ResearchError(ValueError):
    def __init__(self, code: str, status: int = 422, *, detail: str | None = None) -> None:
        self.code = code
        self.status = status
        self.detail = detail
        super().__init__(code)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


Label = Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f]+$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class _Plan(_Model):
    seed: int = Field(default=42, ge=1, le=2**31 - 1)


class _ComparisonPlan(_Plan):
    factor: Label
    numerator: Label
    denominator: Label
    alpha: float = Field(default=0.05, gt=0, lt=1)

    @model_validator(mode="after")
    def compare(self) -> Self:
        if self.numerator == self.denominator:
            raise ValueError("comparison groups must be distinct")
        return self


class BulkPlan(_ComparisonPlan):
    kind: Literal["edger", "limma-voom"]
    batch: Label | None = None

    @model_validator(mode="after")
    def check_batch(self) -> Self:
        if self.batch == self.factor:
            raise ValueError("group and batch columns must be distinct")
        return self


class ProteomicsPlan(_ComparisonPlan):
    kind: Literal["proteomics"]
    normalization: Literal["median", "none"] = "median"


class BatchPlan(_Plan):
    kind: Literal["batch"]
    batch: Label
    factor: Label | None = None

    @model_validator(mode="after")
    def check_columns(self) -> Self:
        if self.factor == self.batch:
            raise ValueError("group and batch columns must be distinct")
        return self


class PathwayPlan(_Plan):
    kind: Literal["pathway"]
    alpha: float = Field(default=0.05, gt=0, lt=1)


class CellPlan(_Plan):
    kind: Literal["scrna"]
    min_genes: int = Field(default=200, ge=10, le=10000)
    max_mito_pct: float = Field(default=20, gt=0, le=100)
    resolution: float = Field(default=0.6, gt=0, le=2)


class SpatialPlan(_Plan):
    kind: Literal["spatial"]
    min_genes: int = Field(default=100, ge=10, le=10000)
    resolution: float = Field(default=0.6, gt=0, le=2)
    gene: Label | None = None


class GenomePlan(_Plan):
    kind: Literal["genome"]
    pass_only: bool = False


class PaperPlan(_Plan):
    kind: Literal["paper"]
    paper_id: Label


ResearchPlan = Annotated[
    BulkPlan | BatchPlan | PathwayPlan | CellPlan | SpatialPlan | ProteomicsPlan | GenomePlan
    | PaperPlan,
    Field(discriminator="kind"),
]
_MODULES = {"spatial": "spatial.R", "proteomics": "proteomics.R", "genome": "genome.R"}
PLAN = TypeAdapter[ResearchPlan](ResearchPlan)
State = Literal[
    "AWAITING_APPROVAL", "QUEUED", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED", "CANCELLED",
]


class ResearchArtifact(_Model):
    name: str
    sha256: Digest
    size: int = Field(ge=0)


class ResearchSource(_Model):
    source_id: str
    accession: str
    catalog_url: str
    download_url: str
    processing: str
    download_sha256: Digest


class ResearchChatBinding(_Model):
    turn_id: UUID
    input_revision: int
    user_message_id: UUID
    goal: str
    rationale: str
    source_id: UUID | None = None
    files: dict[str, tuple[UUID, Digest]]
    environment: dict[str, str]
    file_urls: dict[str, str]
    mapped_import_id: UUID | None = None
    selection_hash: Digest | None = None


class ResearchRun(_Model):
    id: UUID
    chat: UUID
    plan: ResearchPlan
    input_hashes: dict[str, Digest]
    script_sha256: Digest
    digest: Digest
    source: ResearchSource | None = None
    chat_binding: ResearchChatBinding | None = None
    status: State = "AWAITING_APPROVAL"
    created_at: datetime
    approved_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    summary: dict[str, JsonValue] | None = None
    artifacts: tuple[ResearchArtifact, ...] = ()
    progress: TaskProgress | None = None


@dataclass(frozen=True)
class _Entrypoint:
    entrypoint: Path = Path("r/research/run.R")
    timeout_seconds: int = 900


def _file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        digest = sha256()
        for data in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(data)
        return digest.hexdigest()


_TECHNICAL_FEATURE_IDS = frozenset({
    "__no_feature", "__ambiguous", "__too_low_aqual", "__not_aligned",
    "__alignment_not_unique", "n_unmapped", "n_multimapping", "n_nofeature", "n_ambiguous",
})


def _match_geo_sample_group(
    col: str, clean_name: str, geo_samples: tuple[object, ...], numerator: str, denominator: str,
) -> str | None:
    if not geo_samples:
        return None
    gsm_tokens = {m.upper() for m in re.findall(r"\bGSM[1-9][0-9]*\b", col, flags=re.I)}
    col_cf = clean_name.casefold()
    num_cf = numerator.casefold()
    den_cf = denominator.casefold()
    for sample in geo_samples:
        acc = str(getattr(sample, "accession", "")).upper()
        title = str(getattr(sample, "title", "") or "")
        if acc not in gsm_tokens and acc.casefold() != col_cf and title.casefold() != col_cf:
            continue
        texts = [title]
        for field in (*getattr(sample, "characteristics", ()), *getattr(sample, "fields", ())):
            texts.append(str(getattr(field, "value", "")))
        combined = " ".join(texts).casefold()
        has_num = bool(re.search(rf"(?<![a-z0-9]){re.escape(num_cf)}(?![a-z0-9])", combined)) or (
            num_cf in combined
        )
        has_den = bool(re.search(rf"(?<![a-z0-9]){re.escape(den_cf)}(?![a-z0-9])", combined)) or (
            den_cf in combined
        )
        if has_num and not has_den:
            return numerator
        if has_den and not has_num:
            return denominator
    return None


def _slice_single_matrix(
    raw_content: bytes,
    plan: BulkPlan | ProteomicsPlan,
    sample_groups: Mapping[str, str] | None = None,
    geo_samples: tuple[object, ...] = (),
) -> tuple[bytes, bytes]:
    import csv
    from io import StringIO

    text = raw_content.decode("utf-8-sig")
    first_line = text.splitlines()[0] if text else ""
    delim = "\t" if "\t" in first_line else ","
    reader = csv.reader(StringIO(text), delimiter=delim)
    try:
        header = next(reader)
    except StopIteration as error:
        raise ResearchError("RESEARCH_INPUT_INVALID") from error
    if len(header) < 5:
        raise ResearchError("RESEARCH_TWO_GROUPS_REQUIRED")

    id_title = "protein_id" if isinstance(plan, ProteomicsPlan) else "feature_id"
    is_bulk = isinstance(plan, BulkPlan)
    explicit = dict(sample_groups or {})
    selected_idx: list[int] = []
    selected_names: list[str] = []
    assigned_groups: list[str] = []
    used_names: set[str] = set()

    for idx, col in enumerate(header[1:], start=1):
        clean_name = col.split(" ")[0].strip()
        if not clean_name or clean_name in used_names:
            continue
        group = explicit.get(col) or explicit.get(clean_name)
        if group not in {plan.numerator, plan.denominator}:
            prefix_match = re.match(r"^([A-Za-z]+)", clean_name)
            prefix = prefix_match.group(1).casefold() if prefix_match else ""
            col_lower = clean_name.casefold()
            num_lower = plan.numerator.casefold()
            den_lower = plan.denominator.casefold()
            if prefix == num_lower or col_lower.startswith(num_lower):
                group = plan.numerator
            elif prefix == den_lower or col_lower.startswith(den_lower):
                group = plan.denominator
            elif prefix and (prefix in explicit or prefix.upper() in explicit):
                mapped = explicit.get(prefix) or explicit.get(prefix.upper())
                if mapped in {plan.numerator, plan.denominator}:
                    group = mapped
            if group not in {plan.numerator, plan.denominator}:
                group = _match_geo_sample_group(
                    col, clean_name, geo_samples, plan.numerator, plan.denominator
                )
        if group in {plan.numerator, plan.denominator}:
            selected_idx.append(idx)
            selected_names.append(clean_name)
            assigned_groups.append(group)
            used_names.add(clean_name)

    if (
        assigned_groups.count(plan.numerator) < 2
        or assigned_groups.count(plan.denominator) < 2
    ):
        raise ResearchError("GEO_SAMPLE_MAPPING_REQUIRED")

    matrix_out = StringIO()
    mw = csv.writer(matrix_out, delimiter="\t", lineterminator="\n")
    mw.writerow([id_title, *selected_names])
    seen_features: set[str] = set()
    for row in reader:
        if len(row) != len(header):
            raise ResearchError("RESEARCH_INPUT_INVALID")
        fid = row[0].strip()
        if not fid or fid in seen_features or fid.casefold() in _TECHNICAL_FEATURE_IDS:
            continue
        seen_features.add(fid)
        cells = []
        for i in selected_idx:
            val = row[i].strip()
            if is_bulk and (m := re.fullmatch(r"([0-9]+)\.0+", val)):
                val = m.group(1)
            cells.append(val)
        mw.writerow([fid, *cells])
    if len(seen_features) < 3:
        raise ResearchError("RESEARCH_TOO_FEW_GENES")

    meta_out = StringIO()
    metaw = csv.writer(meta_out, delimiter="\t", lineterminator="\n")
    metaw.writerow(["sample_id", plan.factor])
    for name, grp in zip(selected_names, assigned_groups, strict=True):
        metaw.writerow([name, grp])

    return matrix_out.getvalue().encode("utf-8"), meta_out.getvalue().encode("utf-8")


def expected_uploads(plan: ResearchPlan) -> tuple[frozenset[str], frozenset[str]]:
    return _INPUTS[plan.kind]


def _digest(
    plan: ResearchPlan, hashes: Mapping[str, str], script_sha256: str,
    source: ResearchSource | None = None,
    binding: ResearchChatBinding | None = None,
) -> str:
    payload = {"plan": plan.model_dump(mode="json"), "inputs": hashes, "script": script_sha256}
    if source is not None:
        payload["source"] = source.model_dump(mode="json")
    if binding is not None:
        payload["chat_binding"] = binding.model_dump(mode="json")
    return sha256(json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode()).hexdigest()


_CORE_HUMAN_ENSEMBL: dict[str, tuple[str, str]] = {
    "ENSG00000000003": ("TSPAN6", "tetraspanin 6"),
    "ENSG00000000005": ("TNMD", "tenomodulin"),
    "ENSG00000012048": ("BRCA1", "BRCA1 DNA repair associated"),
    "ENSG00000051180": ("RAD51", "RAD51 recombinase"),
    "ENSG00000075624": ("ACTB", "actin beta"),
    "ENSG00000087088": ("BAX", "BCL2 associated X, apoptosis regulator"),
    "ENSG00000111640": ("GAPDH", "glyceraldehyde-3-phosphate dehydrogenase"),
    "ENSG00000121410": ("A1BG", "alpha-1-B glycoprotein"),
    "ENSG00000124762": ("CDKN1A", "cyclin dependent kinase inhibitor 1A"),
    "ENSG00000131747": ("TOP2A", "DNA topoisomerase II alpha"),
    "ENSG00000133703": ("KRAS", "KRAS proto-oncogene, GTPase"),
    "ENSG00000135679": ("MDM2", "MDM2 proto-oncogene"),
    "ENSG00000136997": ("MYC", "MYC proto-oncogene, bHLH transcription factor"),
    "ENSG00000139618": ("BRCA2", "BRCA2 DNA repair associated"),
    "ENSG00000141510": ("TP53", "tumor protein p53"),
    "ENSG00000141736": ("ERBB2", "erb-b2 receptor tyrosine kinase 2"),
    "ENSG00000146648": ("EGFR", "epidermal growth factor receptor"),
    "ENSG00000148773": ("MKI67", "marker of proliferation Ki-67"),
    "ENSG00000149311": ("ATM", "ATM serine/threonine kinase"),
    "ENSG00000157764": ("BRAF", "B-Raf proto-oncogene, serine/threonine kinase"),
    "ENSG00000171862": ("PTEN", "phosphatase and tensin homolog"),
    "ENSG00000183765": ("CHEK2", "checkpoint kinase 2"),
}
_ENSEMBL_RE = re.compile(r"^(ENSG[0-9]{6,})(?:\.[0-9]+)?$", re.IGNORECASE)
_BUILTIN_PATHWAYS: dict[str, tuple[str, ...]] = {
    "HALLMARK_P53_PATHWAY": (
        "TP53", "CDKN1A", "MDM2", "BAX", "GADD45A", "BBC3", "PMAIP1", "FAS", "DDB2", "CCNG1",
        "PCNA", "PTEN",
    ),
    "KEGG_EGFR_RAS_MAPK_SIGNALING": (
        "EGFR", "KRAS", "BRAF", "NRG1", "ERBB2", "ERBB3", "MAP2K1", "MAPK1", "MAPK3", "GRB2",
        "SOS1", "MYC", "JUN",
    ),
    "HALLMARK_G2M_CELL_CYCLE_CHECKPOINT": (
        "CDK1", "CCNB1", "CCNA2", "TOP2A", "MKI67", "AURKA", "AURKB", "PLK1", "BUB1", "CDC20",
        "E2F1", "MYC",
    ),
    "HALLMARK_DNA_REPAIR_HOMOLOGOUS_RECOMBINATION": (
        "BRCA1", "BRCA2", "RAD51", "ATM", "ATR", "CHEK1", "CHEK2", "PALB2", "PARP1", "XRCC1",
        "FANCD2", "TP53",
    ),
    "HALLMARK_INFLAMMATORY_INTERFERON_RESPONSE": (
        "STAT1", "IRF1", "ISG15", "IFIT1", "IFIT3", "MX1", "OAS1", "CXCL10", "CCL2", "IL6",
        "TNF", "NFKB1",
    ),
    "HALLMARK_EPITHELIAL_MESENCHYMAL_TRANSITION": (
        "VIM", "CDH2", "FN1", "SNAI1", "SNAI2", "TWIST1", "ZEB1", "MMP2", "MMP9", "COL1A1",
        "COL1A2", "TGFB1",
    ),
    "HALLMARK_PI3K_AKT_MTOR_SIGNALING": (
        "PIK3CA", "AKT1", "MTOR", "PTEN", "TSC1", "TSC2", "RPS6KB1", "EIF4EBP1", "FOXO3", "GSK3B",
    ),
    "HALLMARK_APOPTOSIS": (
        "BCL2", "BAX", "BAK1", "CASP3", "CASP8", "CASP9", "CYCS", "BID", "XIAP", "MCL1", "FAS",
        "PMAIP1",
    ),
}
_CANONICAL_CELL_SIGNATURES: dict[str, tuple[str, ...]] = {
    "T cell": ("CD3D", "CD3E", "CD3G", "IL7R", "CCR7", "CD2", "TRAC", "LTB"),
    "CD8+ T / Cytotoxic T cell": ("CD8A", "CD8B", "GZMK", "GZMA", "CCL5"),
    "NK cell": ("NKG7", "GNLY", "KLRD1", "KLRB1", "PRF1", "GZMB", "NCAM1"),
    "B cell": ("MS4A1", "CD79A", "CD79B", "CD19", "BANK1", "CD74", "HLA-DRA"),
    "Monocyte / Macrophage": (
        "LYZ", "CD14", "S100A8", "S100A9", "FCGR3A", "MS4A7", "CST3", "CD68",
    ),
    "Dendritic cell": ("FCER1A", "CLEC10A", "CLEC9A", "ITGAX", "LILRA4"),
    "Megakaryocyte / Platelet": ("PPBP", "PF4", "GNG11", "SDPR", "TUBB1"),
    "Epithelial cell": ("EPCAM", "KRT8", "KRT18", "KRT19", "CDH1", "MUC1"),
    "Fibroblast / Stromal": ("COL1A1", "COL1A2", "DCN", "LUM", "ACTA2", "FAP"),
    "Endothelial cell": ("PECAM1", "VWF", "CDH5", "CLDN5", "ENG", "KDR"),
}


def _find_org_hs_sqlite() -> Path | None:
    import os

    candidates: list[Path] = []
    for lib in os.environ.get("R_LIBS", "").split(os.pathsep):
        if lib.strip():
            candidates.append(Path(lib) / "org.Hs.eg.db" / "extdata" / "org.Hs.eg.sqlite")
    candidates.append(Path("D:/R-4.5.2/library/org.Hs.eg.db/extdata/org.Hs.eg.sqlite"))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def _resolve_gene_annotations(feature_ids: list[str]) -> dict[str, tuple[str, str]]:
    import sqlite3

    base_to_fids: dict[str, list[str]] = {}
    for fid in feature_ids:
        match = _ENSEMBL_RE.match(fid.strip())
        if match:
            base_to_fids.setdefault(match.group(1).upper(), []).append(fid)
    if not base_to_fids:
        return {}

    resolved_base: dict[str, tuple[str, str]] = {}
    unresolved: list[str] = []
    for base_id in base_to_fids:
        if base_id in _CORE_HUMAN_ENSEMBL:
            resolved_base[base_id] = _CORE_HUMAN_ENSEMBL[base_id]
        else:
            unresolved.append(base_id)

    db_path = _find_org_hs_sqlite() if unresolved else None
    if db_path is not None:
        try:
            uri = f"file:{db_path.as_posix()}?mode=ro"
            with sqlite3.connect(uri, uri=True) as conn:
                for start in range(0, len(unresolved), 500):
                    batch = unresolved[start : start + 500]
                    placeholders = ",".join("?" for _ in batch)
                    query = (
                        "SELECT e.ensembl_id, g.symbol, g.gene_name "
                        "FROM ensembl e JOIN gene_info g ON e._id = g._id "
                        f"WHERE e.ensembl_id IN ({placeholders})"
                    )
                    for ens_id, sym, gname in conn.execute(query, batch):
                        if ens_id and sym and ens_id not in resolved_base:
                            resolved_base[str(ens_id)] = (str(sym), str(gname or ""))
        except sqlite3.Error:
            pass

    result: dict[str, tuple[str, str]] = {}
    for base_id, fids in base_to_fids.items():
        if base_id in resolved_base:
            for fid in fids:
                result[fid] = resolved_base[base_id]
    return result


def _annotate_csv_table(path: Path, annotations: Mapping[str, tuple[str, str]]) -> None:
    import csv
    import io

    if not path.is_file() or not annotations:
        return
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        if "feature_id" not in fieldnames or "gene_symbol" in fieldnames:
            return
        rows = list(reader)
    new_fields = [
        "feature_id",
        "gene_symbol",
        "gene_name",
        *[c for c in fieldnames if c != "feature_id"],
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=new_fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        fid = (row.get("feature_id") or "").strip()
        sym, gname = annotations.get(fid, (fid, ""))
        row["gene_symbol"] = sym
        row["gene_name"] = gname
        writer.writerow(row)
    path.write_text(buf.getvalue(), encoding="utf-8")


def _hypergeom_sf(k: int, n_universe: int, k_pathway: int, n_query: int) -> float:
    import math

    if k <= 0 or n_universe <= 0 or k_pathway <= 0 or n_query <= 0:
        return 1.0
    denom = math.comb(n_universe, n_query)
    if denom == 0:
        return 1.0
    max_k = min(k_pathway, n_query)
    num = sum(
        math.comb(k_pathway, i) * math.comb(n_universe - k_pathway, n_query - i)
        for i in range(k, max_k + 1)
        if 0 <= n_query - i <= n_universe - k_pathway
    )
    return min(1.0, max(0.0, num / denom))


def _bh_adjust(pvalues: list[float]) -> list[float]:
    m = len(pvalues)
    if m == 0:
        return []
    indexed = sorted(enumerate(pvalues), key=lambda x: x[1])
    adjusted = [1.0] * m
    running = 1.0
    for rank_minus_1 in range(m - 1, -1, -1):
        orig_idx, pval = indexed[rank_minus_1]
        rank = rank_minus_1 + 1
        running = min(running, pval * m / rank)
        adjusted[orig_idx] = min(1.0, max(0.0, running))
    return adjusted


def _enrich_pathways(
    directory: Path,
    summary: dict[str, JsonValue],
    universe_symbols: set[str],
    up_symbols: set[str],
    down_symbols: set[str],
    alpha: float,
) -> None:
    import csv
    import math

    pathways_csv = directory / "pathways.csv"
    if pathways_csv.is_file():
        custom_hits: list[tuple[float, int, dict[str, JsonValue]]] = []
        with pathways_csv.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    overlap = int(row.get("overlap") or 0)
                    psize = int(row.get("pathway_size") or 0)
                    pval = float(row.get("pvalue") or "nan")
                    padj = float(row.get("padj") or "nan")
                except ValueError:
                    continue
                if overlap <= 0 or not math.isfinite(padj):
                    continue
                pname = (row.get("pathway") or "").strip()
                direction = (row.get("direction") or "").strip()
                genes_str = (row.get("genes") or "").strip()
                custom_hits.append((
                    padj,
                    -overlap,
                    {
                        "pathway": pname,
                        "direction": direction,
                        "overlap": overlap,
                        "pathway_size": psize,
                        "pvalue": round(pval, 6) if math.isfinite(pval) else 1.0,
                        "padj": round(padj, 6),
                        "genes": [g for g in genes_str.split(";") if g],
                        "source": "custom_gmt",
                    },
                ))
        custom_hits.sort(key=lambda x: (x[0], x[1]))
        if custom_hits:
            summary["top_pathways"] = [item for _, _, item in custom_hits[:10]]
        return

    if len(universe_symbols) < 5:
        return
    active_sets = {
        name: sorted(set(genes) & universe_symbols)
        for name, genes in _BUILTIN_PATHWAYS.items()
        if len(set(genes) & universe_symbols) >= 2
    }
    if not active_sets:
        return

    builtin_hits: list[tuple[float, int, str, dict[str, JsonValue]]] = []
    n_univ = len(universe_symbols)
    for direction, query_set in (("up", up_symbols), ("down", down_symbols)):
        if not query_set:
            continue
        n_query = len(query_set)
        names_list = list(active_sets.keys())
        overlaps_list: list[list[str]] = []
        pvals: list[float] = []
        for pname in names_list:
            p_genes = active_sets[pname]
            ov = sorted(set(p_genes) & query_set)
            overlaps_list.append(ov)
            pvals.append(_hypergeom_sf(len(ov), n_univ, len(p_genes), n_query))
        padjs = _bh_adjust(pvals)
        for pname, ov, pval, padj in zip(names_list, overlaps_list, pvals, padjs, strict=True):
            if len(ov) >= 2 and (padj <= max(alpha, 0.1) or pval <= 0.05):
                builtin_hits.append((
                    padj,
                    -len(ov),
                    pname,
                    {
                        "pathway": pname,
                        "direction": direction,
                        "overlap": len(ov),
                        "pathway_size": len(active_sets[pname]),
                        "pvalue": round(pval, 6),
                        "padj": round(padj, 6),
                        "genes": list(ov),
                        "source": "builtin_ora",
                    },
                ))
    builtin_hits.sort(key=lambda x: (x[0], x[1], x[2]))
    if builtin_hits:
        summary["top_pathways"] = [item for _, _, _, item in builtin_hits[:10]]


def _enrich_summary(directory: Path, summary: dict[str, JsonValue], alpha: float = 0.05) -> None:
    import csv
    import math

    universe_symbols: set[str] = set()
    up_symbols: set[str] = set()
    down_symbols: set[str] = set()
    diff_path = directory / "differential.csv"
    if diff_path.is_file():
        all_fids: list[str] = []
        valid_rows: list[tuple[str, float, float]] = []
        up_rows: list[tuple[float, float, str]] = []
        down_rows: list[tuple[float, float, str]] = []
        with diff_path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                fid = (row.get("feature_id") or "").strip()
                if fid:
                    all_fids.append(fid)
                try:
                    lfc = float(row.get("log2FoldChange") or "nan")
                    padj = float(row.get("padj") or "nan")
                except ValueError:
                    continue
                if not fid or not math.isfinite(lfc) or not math.isfinite(padj):
                    continue
                valid_rows.append((fid, lfc, padj))
                if padj > alpha:
                    continue
                if lfc > 0:
                    up_rows.append((padj, -lfc, fid))
                elif lfc < 0:
                    down_rows.append((padj, lfc, fid))
        annotations = _resolve_gene_annotations(all_fids)
        if annotations:
            _annotate_csv_table(diff_path, annotations)
            _annotate_csv_table(directory / "significant.csv", annotations)
        for fid, lfc, padj in valid_rows:
            sym = annotations.get(fid, (fid, ""))[0].upper()
            universe_symbols.add(sym)
            if padj <= alpha:
                if lfc > 0:
                    up_symbols.add(sym)
                elif lfc < 0:
                    down_symbols.add(sym)
        up_rows.sort()
        down_rows.sort()
        summary["top_up"] = [
            {
                "feature_id": fid,
                "gene_symbol": annotations.get(fid, (fid, ""))[0],
                "gene_name": annotations.get(fid, (fid, ""))[1],
                "log2FoldChange": round(-neg_lfc, 4),
                "padj": round(padj, 6),
            }
            for padj, neg_lfc, fid in up_rows[:5]
        ]
        summary["top_down"] = [
            {
                "feature_id": fid,
                "gene_symbol": annotations.get(fid, (fid, ""))[0],
                "gene_name": annotations.get(fid, (fid, ""))[1],
                "log2FoldChange": round(lfc, 4),
                "padj": round(padj, 6),
            }
            for padj, lfc, fid in down_rows[:5]
        ]
    _enrich_pathways(directory, summary, universe_symbols, up_symbols, down_symbols, alpha)

    markers_path = directory / "markers.csv"
    if markers_path.is_file():
        _annotate_scrna_clusters(directory, summary)
    _compute_pca_qc_diagnostics(directory, summary)


def _parse_sample_pca(path: Path) -> dict[str, list[tuple[str, float, float]]]:
    import csv
    import math

    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields = set(reader.fieldnames or [])
        if not {"sample_id", "plot_group", "PC1", "PC2"} <= fields:
            return {}
        groups: dict[str, list[tuple[str, float, float]]] = {}
        for row in reader:
            sid = (row.get("sample_id") or "").strip()
            grp = (row.get("plot_group") or "").strip()
            try:
                pc1 = float(row.get("PC1") or "nan")
                pc2 = float(row.get("PC2") or "nan")
            except ValueError:
                continue
            if sid and grp and math.isfinite(pc1) and math.isfinite(pc2):
                groups.setdefault(grp, []).append((sid, pc1, pc2))
    return groups


def _pca_separation_and_outliers(
    groups: Mapping[str, list[tuple[str, float, float]]],
) -> tuple[float, list[str]]:
    import math

    valid = {g: pts for g, pts in groups.items() if pts}
    if len(valid) < 2:
        return 0.0, []
    centroids: dict[str, tuple[float, float]] = {}
    dispersions: dict[str, float] = {}
    for g, pts in valid.items():
        cx = sum(p[1] for p in pts) / len(pts)
        cy = sum(p[2] for p in pts) / len(pts)
        centroids[g] = (cx, cy)
        dispersions[g] = sum(math.hypot(p[1] - cx, p[2] - cy) for p in pts) / len(pts)

    g_names = list(centroids.keys())
    pair_dists: list[float] = []
    for i, ga in enumerate(g_names):
        for gb in g_names[i + 1 :]:
            pair_dists.append(
                math.hypot(
                    centroids[ga][0] - centroids[gb][0],
                    centroids[ga][1] - centroids[gb][1],
                )
            )
    between = sum(pair_dists) / len(pair_dists) if pair_dists else 0.0
    within = max(1e-6, sum(dispersions.values()) / len(dispersions))
    ratio = round(between / within, 3)

    outliers: list[str] = []
    for g, pts in valid.items():
        cx, cy = centroids[g]
        disp = dispersions[g]
        for sid, x, y in pts:
            d_own = math.hypot(x - cx, y - cy)
            d_other = min(
                math.hypot(x - centroids[og][0], y - centroids[og][1])
                for og in g_names
                if og != g
            )
            cross_group = between > 0.5 and d_other < d_own * 0.9
            far_within = len(pts) >= 3 and disp > 1e-4 and d_own > 2.3 * disp and d_own > between
            if (cross_group or far_within) and sid not in outliers:
                outliers.append(sid)
    return ratio, outliers


def _detect_unmodeled_covariates(
    directory: Path,
    summary: Mapping[str, JsonValue],
    modeled_groups: set[str],
) -> list[str]:
    import csv

    meta_path = directory / "metadata.txt"
    if not meta_path.is_file():
        return []
    text = meta_path.read_text(encoding="utf-8", errors="replace")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 3:
        return []
    delim = "\t" if "\t" in lines[0] else ","
    reader = csv.DictReader(lines, delimiter=delim)
    fields = [c for c in (reader.fieldnames or []) if c and c != "sample_id"]
    rows = list(reader)
    if not rows:
        return []
    modeled_cols: set[str] = set()
    for key in ("batch", "preserved_group"):
        val = summary.get(key)
        if isinstance(val, str) and val:
            modeled_cols.add(val)
    for col in fields:
        vals = {(r.get(col) or "").strip() for r in rows if (r.get(col) or "").strip()}
        if vals and vals == modeled_groups:
            modeled_cols.add(col)

    unmodeled: list[str] = []
    for col in fields:
        if col in modeled_cols:
            continue
        col_vals = [(r.get(col) or "").strip() for r in rows if (r.get(col) or "").strip()]
        distinct = set(col_vals)
        if 2 <= len(distinct) < len(col_vals):
            unmodeled.append(col)
    return unmodeled


def _compute_pca_qc_diagnostics(directory: Path, summary: dict[str, JsonValue]) -> None:
    groups = _parse_sample_pca(directory / "pca.csv")
    if not groups:
        return
    ratio, outliers = _pca_separation_and_outliers(groups)
    level = "strong" if ratio >= 2.0 else "moderate" if ratio >= 1.0 else "weak"
    unmodeled = _detect_unmodeled_covariates(directory, summary, set(groups.keys()))

    post_groups = _parse_sample_pca(directory / "pca_batch_corrected.csv")
    batch_corrected = bool(post_groups)
    post_ratio = _pca_separation_and_outliers(post_groups)[0] if post_groups else None

    recs: list[JsonValue] = []
    if outliers:
        recs.append(
            f"Detected potential PCA outlier sample(s): {', '.join(outliers)}; "
            "verify sample group labels and sequencing/library quality."
        )
    if unmodeled:
        recs.append(
            f"Unmodeled metadata covariate(s) detected ({', '.join(unmodeled)}); "
            "consider including batch correction if technical variation is present."
        )
    if batch_corrected and post_ratio is not None:
        recs.append(
            f"Batch covariate modeled (PCA group separation ratio: {ratio} -> {post_ratio})."
        )
    if not recs:
        recs.append(
            f"PCA shows {level} group separation (ratio {ratio}) with no extreme sample outliers."
        )

    diag: dict[str, JsonValue] = {
        "separation_ratio": ratio,
        "separation_level": level,
        "outlier_samples": list(outliers),
        "unmodeled_covariates": list(unmodeled),
        "batch_corrected": batch_corrected,
        "recommendations": recs,
    }
    if post_ratio is not None:
        diag["post_batch_separation_ratio"] = post_ratio
    summary["qc_diagnostics"] = diag


def _qc_diagnostics_section(summary: Mapping[str, JsonValue]) -> str:
    raw = summary.get("qc_diagnostics")
    if not isinstance(raw, dict):
        return ""
    outliers = raw.get("outlier_samples")
    out_str = (
        ", ".join(str(x) for x in outliers)
        if isinstance(outliers, list) and outliers
        else "None"
    )
    unmodeled = raw.get("unmodeled_covariates")
    unmod_str = (
        ", ".join(str(x) for x in unmodeled)
        if isinstance(unmodeled, list) and unmodeled
        else "None"
    )
    recs = raw.get("recommendations")
    rec_str = "; ".join(str(x) for x in recs) if isinstance(recs, list) else ""
    sep_str = f"{raw.get('separation_level', '')} (ratio: {raw.get('separation_ratio', '')})"
    return (
        "<section><h2>Quality Control &amp; PCA Diagnostics</h2>"
        "<table><thead><tr><th>Diagnostic Metric</th><th>Assessment</th></tr></thead>"
        f"<tbody><tr><th>PCA Group Separation</th><td>{escape(sep_str)}</td></tr>"
        f"<tr><th>Potential Outlier Samples</th><td><code>{escape(out_str)}</code></td></tr>"
        f"<tr><th>Unmodeled Metadata Covariates</th><td><code>{escape(unmod_str)}</code></td></tr>"
        f"<tr><th>QC Recommendations</th><td>{escape(rec_str)}</td></tr></tbody></table></section>"
    )


def _annotate_scrna_clusters(directory: Path, summary: dict[str, JsonValue]) -> None:
    import csv

    markers_path = directory / "markers.csv"
    clusters_path = directory / "clusters.csv"
    sig_path = directory / "signature_scores.csv"

    cluster_counts: dict[str, int] = {}
    if clusters_path.is_file():
        with clusters_path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                cid = (row.get("cluster") or "").strip()
                if cid:
                    cluster_counts[cid] = cluster_counts.get(cid, 0) + 1

    custom_candidates: dict[str, str] = {}
    if sig_path.is_file():
        with sig_path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                cid = (row.get("cluster") or "").strip()
                label = (row.get("reference_label") or "").strip()
                cand = (row.get("candidate") or "").strip().upper()
                if cid and label and cand == "TRUE" and cid not in custom_candidates:
                    custom_candidates[cid] = label

    raw_rows: list[tuple[str, str, str]] = []
    if markers_path.is_file():
        with markers_path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                cid = (row.get("cluster") or "").strip()
                gene = (row.get("gene") or "").strip()
                padj = (row.get("p_val_adj") or "").strip()
                if cid and gene:
                    raw_rows.append((cid, gene, padj))

    ens_map = _resolve_gene_annotations([g for _, g, _ in raw_rows])
    by_cluster_count: dict[str, int] = {}
    top_markers: list[JsonValue] = []
    cluster_genes: dict[str, list[str]] = {}
    for cid, gene, padj in raw_rows:
        sym = ens_map.get(gene, (gene, ""))[0]
        if sym not in cluster_genes.setdefault(cid, []):
            cluster_genes[cid].append(sym)
        if by_cluster_count.get(cid, 0) < 2 and len(top_markers) < 10:
            by_cluster_count[cid] = by_cluster_count.get(cid, 0) + 1
            top_markers.append({"cluster": cid, "gene": sym, "p_val_adj": padj})
    if top_markers:
        summary["top_markers"] = top_markers

    all_clusters = sorted(
        set(cluster_counts) | set(cluster_genes) | set(custom_candidates),
        key=lambda c: (int(c) if c.isdigit() else 999999, c),
    )
    annotations: list[JsonValue] = []
    for cid in all_clusters:
        genes = cluster_genes.get(cid, [])
        top_3: list[JsonValue] = list(genes[:3])
        if cid in custom_candidates:
            predicted = custom_candidates[cid]
            source = "custom_gmt"
            matched: list[JsonValue] = list(top_3)
        else:
            upper_to_orig = {g.upper(): g for g in genes}
            rank_map = {g.upper(): idx for idx, g in enumerate(genes)}
            best_label = ""
            best_key = (0, 0.0)
            best_matched: list[str] = []
            for label, sig_genes in _CANONICAL_CELL_SIGNATURES.items():
                hits = [upper_to_orig[g] for g in sig_genes if g in upper_to_orig]
                if not hits:
                    continue
                score = sum(1.0 / (1.0 + rank_map[g.upper()] * 0.15) for g in hits)
                key = (len(hits), score)
                if key > best_key:
                    best_key = key
                    best_label = label
                    best_matched = hits
            if best_label:
                predicted = best_label
                source = "canonical_markers"
                matched = list(best_matched)
            else:
                predicted = f"Cluster {cid} ({genes[0]})" if genes else f"Cluster {cid}"
                source = "top_marker"
                matched = []
        annotations.append({
            "cluster": cid,
            "cell_count": cluster_counts.get(cid, 0),
            "predicted_cell_type": predicted,
            "source": source,
            "top_markers": top_3,
            "matched_markers": matched,
        })
    if annotations:
        summary["cluster_annotations"] = annotations


def _cluster_annotations_section(summary: Mapping[str, JsonValue]) -> str:
    raw = summary.get("cluster_annotations")
    if not isinstance(raw, list):
        return ""
    items = [r for r in raw if isinstance(r, dict)]
    if not items:
        return ""
    trs_list: list[str] = []
    for r in items:
        top_m = r.get("top_markers")
        top_str = ", ".join(str(x) for x in top_m) if isinstance(top_m, list) else ""
        mat_m = r.get("matched_markers")
        mat_str = ", ".join(str(x) for x in mat_m) if isinstance(mat_m, list) and mat_m else "-"
        trs_list.append(
            f"<tr><td><code>{escape(str(r.get('cluster', '')))}</code></td>"
            f"<td>{escape(str(r.get('cell_count', '')))}</td>"
            f"<td><strong>{escape(str(r.get('predicted_cell_type', '')))}</strong></td>"
            f"<td>{escape(top_str)}</td>"
            f"<td>{escape(mat_str)}</td></tr>"
        )
    return (
        "<section><h2>Single-Cell Cluster Annotations &amp; Top Markers</h2>"
        "<table><thead><tr><th>Cluster</th><th>Cells</th><th>Predicted Cell Type</th>"
        "<th>Top Markers</th><th>Matched Signature Genes</th></tr></thead>"
        f"<tbody>{''.join(trs_list)}</tbody></table></section>"
    )


def _top_pathways_section(summary: Mapping[str, JsonValue]) -> str:
    raw = summary.get("top_pathways")
    if not isinstance(raw, list):
        return ""
    items = [r for r in raw if isinstance(r, dict)]
    if not items:
        return ""
    trs_list: list[str] = []
    for r in items:
        genes = r.get("genes")
        genes_str = (
            ", ".join(str(x) for x in genes) if isinstance(genes, list) else str(genes or "")
        )
        overlap_str = f"{r.get('overlap', '')}/{r.get('pathway_size', '')}"
        trs_list.append(
            f"<tr><td><code>{escape(str(r.get('pathway', '')))}</code></td>"
            f"<td>{escape(str(r.get('direction', '')))}</td>"
            f"<td>{escape(overlap_str)}</td>"
            f"<td>{escape(str(r.get('pvalue', '')))}</td>"
            f"<td>{escape(str(r.get('padj', '')))}</td>"
            f"<td>{escape(genes_str)}</td></tr>"
        )
    return (
        "<section><h2>Enriched Biological Pathways (ORA)</h2>"
        "<table><thead><tr><th>Pathway</th><th>Direction</th><th>Overlap</th>"
        "<th>P-value</th><th>Adjusted P-value</th><th>Matched Genes</th></tr></thead>"
        f"<tbody>{''.join(trs_list)}</tbody></table></section>"
    )


def _top_features_section(summary: Mapping[str, JsonValue]) -> str:
    top_up = summary.get("top_up")
    top_down = summary.get("top_down")
    items: list[tuple[str, dict[str, JsonValue]]] = []
    if isinstance(top_up, list):
        items.extend(("Up", r) for r in top_up if isinstance(r, dict))
    if isinstance(top_down, list):
        items.extend(("Down", r) for r in top_down if isinstance(r, dict))
    if not items:
        return ""
    trs = "".join(
        f"<tr><td><code>{escape(str(r.get('feature_id', '')))}</code></td>"
        f"<td><strong>{escape(str(r.get('gene_symbol') or r.get('feature_id') or ''))}"
        f"</strong></td>"
        f"<td>{direction}</td>"
        f"<td>{escape(str(r.get('log2FoldChange', '')))}</td>"
        f"<td>{escape(str(r.get('padj', '')))}</td></tr>"
        for direction, r in items
    )
    return (
        "<section><h2>Top Differentially Expressed Features</h2>"
        "<table><thead><tr><th>Feature ID</th><th>Gene Symbol</th><th>Direction</th>"
        "<th>log2FC</th><th>Adjusted P-value</th></tr></thead>"
        f"<tbody>{trs}</tbody></table></section>"
    )


def _report(directory: Path, run: ResearchRun, summary: Mapping[str, JsonValue]) -> str:
    labels = {
        "edger": "TMM, filterByExpr and edgeR quasi-likelihood F test.",
        "limma-voom": "TMM, filterByExpr, voom precision weights and moderated t tests.",
        "batch": "TMM log-CPM and limma batch correction with optional group preservation.",
        "pathway": "One-sided hypergeometric test and BH correction within each direction.",
        "spatial": "10x tissue coordinates, spot QC, exploratory domains and optional gene map.",
        "proteomics": (
            "Log2 protein intensities, complete cases across samples, moderated limma t tests "
            "and BH adjustment. Missing intensities are summarized without imputation."
        ),
        "genome": "Descriptive QC on existing variant calls and sample genotypes.",
        "scrna": (
            "Seurat: detected genes and mitochondrial QC, log normalization, variable genes, "
            "PCA, SNN/Louvain, UMAP and exploratory Wilcoxon cluster markers."
        ),
    }
    notes = [labels[run.plan.kind]]
    if run.source is not None:
        notes.append(
            f"Public source: {run.source.accession}. {run.source.processing} "
            f"Source and checksum are recorded in the manifest."
        )
    if isinstance(run.plan, BulkPlan) and run.plan.batch is not None:
        notes.append(
            "The model includes a batch covariate. Use the corrected log-CPM for visualization."
        )
    if "gene_sets" in run.input_hashes:
        notes.append(
            "Signature scores suggest candidate cluster labels."
            if isinstance(run.plan, CellPlan)
            else "ORA uses genes with finite statistics as background."
        )
    if isinstance(run.plan, CellPlan):
        notes.append(
            "One gene-expression matrix. Review doublets, sample effects and signature labels "
            "before interpreting cell identities or comparing conditions."
        )
    rows = "".join(
        f"<tr><th>{escape(name)}</th><td>{escape(json.dumps(value, ensure_ascii=False))}</td></tr>"
        for name, value in summary.items()
    )
    images = []
    for plot in ("qc.png", "pca.png", "pca_batch_corrected.png", "volcano.png",
                 "pathways.png", "umap.png", "spatial_qc.png", "spatial_domains.png",
                 "spatial_gene.png", "missingness.png", "variants.png"):
        path = directory / plot
        if path.is_file():
            image = base64.b64encode(path.read_bytes()).decode()
            images.append(f'<figure><img width="720" src="data:image/png;base64,{image}" '
                          f'alt="{plot}"></figure>')
    method = _LABELS[run.plan.kind]
    paragraphs = "".join(f"<p>{escape(note)}</p>" for note in notes)
    top_section = _top_features_section(summary)
    pathway_section = _top_pathways_section(summary)
    cluster_section = _cluster_annotations_section(summary)
    qc_section = _qc_diagnostics_section(summary)
    return (
        '<!DOCTYPE html><html lang="en"><meta charset="utf-8">'
        f"<title>{method}</title><body><h1>{method}</h1>"
        f"{paragraphs}{qc_section}{top_section}{pathway_section}{cluster_section}"
        f"<table>{rows}</table>{''.join(images)}</body></html>"
    )


class ResearchService:
    def __init__(self, root: Path, project_root: Path, rscript: str, jobs: LocalJobRunner) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._script = project_root / _Entrypoint().entrypoint
        self._jobs = jobs
        self._runner = RRunner(
            project_root=project_root, workspace_root=self._root, rscript=rscript
        )
        self._lock = RLock()
        self._geo: GeoImportService | None = None
        self._selected_source: Callable[[UUID], UUID | None] | None = None
        self._published_turn: Callable[[ResearchChatBinding], bool] | None = None
        self._runtime: tuple[float, dict[str, str]] = (float("-inf"), {})
        self._python = {
            distribution.metadata["Name"]: distribution.version
            for distribution in distributions() if distribution.metadata["Name"]
        }
        self._recover()

    def bind_geo(
        self, geo: GeoImportService, selected_source: Callable[[UUID], UUID | None],
        published_turn: Callable[[ResearchChatBinding], bool],
    ) -> None:
        self._geo = geo
        self._selected_source = selected_source
        self._published_turn = published_turn

    def _r_versions(self, *, refresh: bool = False) -> dict[str, str]:
        if refresh or monotonic() - self._runtime[0] > 30:
            self._runtime = monotonic(), self._runner.package_versions()
        return self._runtime[1]

    def capabilities(self) -> dict[str, object]:
        versions = self._runtime[1]
        return {
            "r_available": "R" in versions,
            "r_version": versions.get("R"),
            "python_version": python_version(),
            "python_packages": dict(sorted(self._python.items())[:180]),
            "r_packages": dict(sorted(versions.items())[:180]),
            "registered": [{
                "method": kind,
                "registered_adapter": "research" if kind != "deseq2" else "analysis",
                "required": list(dependencies),
                "missing": [package for package in dependencies if package not in versions],
                "installed": {package: versions[package] for package in dependencies
                              if package in versions},
                "required_files": sorted(_INPUTS.get(kind, _INPUTS["batch"])[0]),
                "optional_files": sorted(_INPUTS.get(kind, _INPUTS["batch"])[1]),
            } for kind, packages in {**_PACKAGES, "deseq2": ("DESeq2",)}.items()
                for dependencies in [("R", "jsonlite", *packages)]],
        }

    def refresh_capabilities(self) -> None:
        self._r_versions()

    def registered_capabilities(self) -> tuple[Capability, ...]:
        versions = self._r_versions()
        capabilities = []
        for kind, packages in _PACKAGES.items():
            required = ("R", "jsonlite", *packages)
            bulk = kind in {"edger", "limma-voom"}
            inputs, optional = _INPUTS[kind]
            capabilities.append(Capability(
                id=kind, label=_LABELS.get(kind, "Law RNAseq123 v2"),
                status="verified" if set(required) <= versions.keys() else "unavailable",
                version=versions.get(_METHOD_PACKAGE.get(kind, "R")),
                tasks=(BULK_DIFFERENTIAL_EXPRESSION,) if bulk else (kind,),
                input_kinds=("raw_counts",) if bulk or kind == "batch" else ("other",),
                outputs=tuple(sorted(
                    _EXPECTED.get(kind, set()) | {"report.html", "manifest.json"}
                )),
                environment=tuple(f"{name} {versions[name]}" if name in versions else name
                                  for name in required),
                dispatch="research", required_files=tuple(sorted(inputs)),
                optional_files=tuple(sorted(optional)),
            ))
        return tuple(capabilities)

    def _environment(self, plan: ResearchPlan, *, refresh: bool = False) -> dict[str, str]:
        versions = self._r_versions(refresh=refresh)
        packages = ("R", "jsonlite", *_PACKAGES[plan.kind])
        missing = [package for package in packages if package not in versions]
        if missing:
            raise ResearchError("RESEARCH_PACKAGE_MISSING", detail="、".join(missing))
        return {name: versions[name] for name in packages}

    def _script_files(self, plan: ResearchPlan) -> dict[str, str]:
        files = {self._script.name: _file_hash(self._script)}
        if isinstance(plan, PaperPlan):
            paper = read_paper(plan.paper_id)
            for name in (paper.implementation, paper.configuration, VIEW_SCRIPT):
                files[name] = _file_hash(self._script.with_name(name))
            for name in ("research_papers.py", "research_paper_report.py"):
                files[name] = _file_hash(Path(__file__).with_name(name))
        elif module := _MODULES.get(plan.kind):
            files[module] = _file_hash(self._script.with_name(module))
        return files

    def _fingerprint(self, plan: ResearchPlan) -> str:
        files = self._script_files(plan)
        if len(files) == 1:
            return files[self._script.name]
        return sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()

    def _directory(self, chat: UUID, identity: UUID) -> Path:
        destination = (self._root / str(chat) / str(identity)).resolve()
        if not destination.is_relative_to(self._root):
            raise ResearchError("RESEARCH_NOT_FOUND", 404)
        return destination

    def _write(self, run: ResearchRun) -> None:
        directory = self._directory(run.chat, run.id)
        temporary = directory / f".{uuid4().hex}.json"
        temporary.write_text(run.model_dump_json(exclude={"progress"}), encoding="utf-8")
        temporary.replace(directory / "run.json")

    def _recover(self) -> None:
        for path in self._root.glob("*/*/run.json"):
            try:
                run = ResearchRun.model_validate_json(path.read_bytes())
                if path.parent != self._directory(run.chat, run.id):
                    continue
                if run.status in {"QUEUED", "RUNNING"}:
                    self._write(run.model_copy(update={
                        "status": "INTERRUPTED", "error": "RESEARCH_INTERRUPTED",
                        "finished_at": datetime.now(UTC),
                    }))
            except (OSError, ValueError):
                continue

    def create(
        self, chat: UUID, plan: ResearchPlan, uploads: Mapping[str, bytes],
        *, source: ResearchSource | None = None, binding: ResearchChatBinding | None = None,
    ) -> ResearchRun:
        required, optional = expected_uploads(plan)
        if not required <= uploads.keys() or not uploads.keys() <= required | optional:
            raise ResearchError("RESEARCH_UPLOADS_INVALID")
        if not all(uploads.values()) or sum(map(len, uploads.values())) > UPLOAD_BYTES:
            raise ResearchError("RESEARCH_UPLOAD_SIZE", 413)
        script_sha256 = self._fingerprint(plan)
        identity = uuid5(binding.turn_id, str(binding.input_revision)) if binding else uuid4()
        directory = self._directory(chat, identity)
        directory.parent.mkdir(parents=True, exist_ok=True)
        hashes = {name: sha256(content).hexdigest() for name, content in uploads.items()}
        run = ResearchRun(
            id=identity, chat=chat, plan=plan, input_hashes=hashes,
            script_sha256=script_sha256,
            digest=_digest(plan, hashes, script_sha256, source, binding),
            source=source, chat_binding=binding,
            created_at=datetime.now(UTC),
        )
        with TemporaryDirectory(prefix=".research-", dir=directory.parent) as temporary:
            staging = Path(temporary) / "payload"
            staging.mkdir()
            for name, content in uploads.items():
                (staging / FILES[name]).write_bytes(content)
            (staging / "run.json").write_text(
                run.model_dump_json(exclude={"progress"}), encoding="utf-8",
            )
            staging.rename(directory)
        return run

    def propose_from_geo(
        self, chat: UUID, plan: ResearchPlan, *, turn: UUID, revision: int, user_message: UUID,
        goal: str, rationale: str, source_id: UUID, files: Mapping[str, UUID],
        active: Callable[[], bool], mapped_import_id: UUID | None = None,
        required_version: str | None = None,
        sample_groups: Mapping[str, str] | None = None,
    ) -> ResearchRun:
        if self._geo is None or self._selected_source is None:
            raise ResearchError("RESEARCH_SOURCE_UNAVAILABLE")
        if self._selected_source(chat) != source_id:
            raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)
        required, optional = expected_uploads(plan)
        primary_slot = "abundance" if isinstance(plan, ProteomicsPlan) else "counts"
        auto_slice_single = (
            isinstance(plan, BulkPlan | ProteomicsPlan)
            and mapped_import_id is None
            and "metadata" not in files
            and primary_slot in files
        )
        mapped_slots = (
            {"counts", "metadata"}
            if mapped_import_id
            else {"metadata"} if auto_slice_single else set()
        )
        if (files.keys() & mapped_slots or not required <= files.keys() | mapped_slots
                or not files.keys() | mapped_slots <= required | optional):
            raise ResearchError("RESEARCH_UPLOADS_INVALID")
        if len(set(files.values())) != len(files):
            raise ResearchError("RESEARCH_UPLOADS_INVALID")
        uploads: dict[str, bytes] = {}
        evidence: dict[str, tuple[UUID, str]] = {}
        urls: dict[str, str] = {}
        total = 0
        mapping_digest = None
        if mapped_import_id is not None:
            try:
                record = self._geo.mapped_inputs(chat, source_id, mapped_import_id)
                source = self._geo.verified_download(chat, source_id, mapped_import_id)
                mapped = {"counts": record.counts_path, "metadata": record.metadata_path}
                if sum(path.stat().st_size for path in mapped.values()) > UPLOAD_BYTES:
                    raise ResearchError("RESEARCH_UPLOAD_SIZE", 413)
                if isinstance(plan, BulkPlan):
                    dataset = load_dataset(record.counts_path, record.metadata_path)
                    check = validate_dataset(dataset, Comparison(
                        factor=plan.factor, numerator=plan.numerator, denominator=plan.denominator,
                    ))
                    if not check.is_valid:
                        raise ResearchError("RESEARCH_INPUT_INVALID")
                uploads.update({slot: path.read_bytes() for slot, path in mapped.items()})
                if (sha256(uploads["counts"]).hexdigest() != record.counts_sha256
                        or sha256(uploads["metadata"]).hexdigest() != record.metadata_sha256):
                    raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)
            except GeoServiceError as error:
                raise ResearchError(error.code) from error
            total = sum(map(len, uploads.values()))
            mapping_digest = record.selection_hash
            evidence.update({slot: (mapped_import_id, record.raw_sha256) for slot in mapped})
            urls.update({slot: source.candidate.url for slot in mapped})
        geo_samples: tuple[object, ...] = ()
        for slot, identity in files.items():
            try:
                item = self._geo.verified_download(chat, source_id, identity)
                if slot == primary_slot:
                    geo_samples = getattr(item.source, "samples", ())
                if slot == "counts" and item.candidate.data_kind.value != "RAW_COUNTS":
                    raise ResearchError("RESEARCH_COUNTS_REQUIRED")
                with item.path.open("rb") as stream:
                    raw = stream.read(UPLOAD_BYTES - total + 1)
                if len(raw) > UPLOAD_BYTES - total:
                    raise ResearchError("RESEARCH_UPLOAD_SIZE", 413)
                if sha256(raw).hexdigest() != item.sha256:
                    raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)
                content = prepare_input(slot, raw, UPLOAD_BYTES - total)
            except (GeoServiceError, ResearchInputError) as error:
                raise ResearchError(error.code) from error
            total += len(content)
            uploads[slot] = content
            evidence[slot] = identity, item.sha256
            urls[slot] = item.candidate.url
        if auto_slice_single and isinstance(plan, BulkPlan | ProteomicsPlan):
            sliced_matrix, sliced_meta = _slice_single_matrix(
                uploads[primary_slot], plan, sample_groups, geo_samples
            )
            uploads[primary_slot] = sliced_matrix
            uploads["metadata"] = sliced_meta
            evidence["metadata"] = evidence[primary_slot]
            urls["metadata"] = urls[primary_slot]
        binding = ResearchChatBinding(
            turn_id=turn, input_revision=revision, user_message_id=user_message,
            goal=goal, rationale=rationale, source_id=source_id, files=evidence, file_urls=urls,
            environment=self._environment(plan, refresh=True),
            mapped_import_id=mapped_import_id, selection_hash=mapping_digest,
        )
        if required_version and (
            binding.environment.get(_METHOD_PACKAGE.get(plan.kind, "R")) != required_version
        ):
            raise ResearchError("TOOL_VERSION_UNAVAILABLE")
        return self._publish_chat_plan(chat, plan, uploads, binding, active)

    def propose_paper(
        self, chat: UUID, plan: PaperPlan, *, turn: UUID, revision: int, user_message: UUID,
        user_text: str, goal: str, rationale: str, active: Callable[[], bool],
    ) -> ResearchRun:
        try:
            paper = read_paper(plan.paper_id)
            if paper.doi.casefold() not in user_text.casefold() and paper.id not in user_text:
                raise ResearchError("RESEARCH_PAPER_SELECTION_REQUIRED")
            environment = self._environment(plan, refresh=True)
            uploads = prepare_paper_inputs(paper, self._root / ".paper-cache")
        except PaperInputError as error:
            raise ResearchError(error.code, error.status) from error
        binding = ResearchChatBinding(
            turn_id=turn, input_revision=revision, user_message_id=user_message, goal=goal,
            rationale=rationale, files={}, file_urls={item.id: item.url for item in paper.sources},
            environment=environment,
        )
        return self._publish_chat_plan(chat, plan, uploads, binding, active)

    def _publish_chat_plan(
        self, chat: UUID, plan: ResearchPlan, uploads: Mapping[str, bytes],
        binding: ResearchChatBinding, active: Callable[[], bool],
    ) -> ResearchRun:
        identity = uuid5(binding.turn_id, str(binding.input_revision))
        with self._lock:
            if not active() or (binding.source_id is not None and (
                self._selected_source is None or self._selected_source(chat) != binding.source_id
            )):
                raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)
            try:
                existing = self.read(chat, identity)
            except ResearchError as error:
                if error.status != 404:
                    raise
            else:
                if existing.chat_binding == binding and existing.plan == plan:
                    return existing
                raise ResearchError("RESEARCH_APPROVAL_CONFLICT", 409)
            return self.create(chat, plan, uploads, binding=binding)

    def prepare_paper(self, chat: UUID, identity: str) -> ResearchRun:
        try:
            paper = read_paper(identity)
            uploads = prepare_paper_inputs(paper, self._root / ".paper-cache")
        except PaperInputError as error:
            raise ResearchError(error.code, error.status) from error
        plan = PaperPlan(kind="paper", paper_id=paper.id)
        return self.create(chat, plan, uploads)

    def read(self, chat: UUID, identity: UUID) -> ResearchRun:
        with self._lock:
            path = self._directory(chat, identity) / "run.json"
            try:
                run = ResearchRun.model_validate_json(path.read_bytes())
            except (OSError, ValueError) as error:
                raise ResearchError("RESEARCH_NOT_FOUND", 404) from error
            if run.chat != chat or run.id != identity:
                raise ResearchError("RESEARCH_NOT_FOUND", 404)
            return run.model_copy(update={"progress": load_progress(
                path.parent, run.plan.kind, run.status,
                with_gene_sets="gene_sets" in run.input_hashes,
                with_spatial_gene=isinstance(run.plan, SpatialPlan) and run.plan.gene is not None,
                finished_at=run.finished_at,
            )})

    def history(self, chat: UUID) -> tuple[ResearchRun, ...]:
        with self._lock:
            folder = (self._root / str(chat)).resolve()
            if not folder.is_relative_to(self._root) or not folder.is_dir():
                return ()
            runs = []
            for item in folder.iterdir():
                try:
                    runs.append(self.read(chat, UUID(item.name)))
                except ValueError:
                    continue
            return tuple(sorted(runs, key=lambda run: run.created_at, reverse=True))

    def latest(self, chat: UUID) -> ResearchRun | None:
        return next(iter(self.history(chat)), None)

    def monitor_runs(self, *, limit: int = 501) -> tuple[ResearchRun, ...]:
        """Read persisted states across chats without approving or scheduling work."""
        with self._lock:
            runs = [
                self.read(UUID(path.parent.parent.name), UUID(path.parent.name))
                for path in self._root.glob("*/*/run.json")
            ]
        return tuple(sorted(
            runs,
            key=lambda run: (run.finished_at or run.approved_at or run.created_at, str(run.id)),
            reverse=True,
        )[:limit])

    def _check_inputs(self, run: ResearchRun, directory: Path) -> None:
        if (
            self._fingerprint(run.plan) != run.script_sha256
            or run.digest != _digest(
                run.plan, run.input_hashes, run.script_sha256, run.source, run.chat_binding
            )
        ):
            raise ResearchError("RESEARCH_INPUT_CHANGED", 409)
        for name, expected in run.input_hashes.items():
            path = directory / FILES[name]
            if not path.is_file() or path.is_symlink() or _file_hash(path) != expected:
                raise ResearchError("RESEARCH_INPUT_CHANGED", 409)
        binding = run.chat_binding
        if binding is not None:
            try:
                current = self._environment(run.plan, refresh=True)
            except ResearchError as error:
                raise ResearchError("RESEARCH_ENVIRONMENT_CHANGED", 409) from error
            if current != binding.environment:
                raise ResearchError("RESEARCH_ENVIRONMENT_CHANGED", 409)
            if binding.source_id is None:
                return
            if self._geo is None:
                raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)
            if binding.mapped_import_id is not None:
                try:
                    mapped = self._geo.mapped_inputs(
                        run.chat, binding.source_id, binding.mapped_import_id,
                    )
                except GeoServiceError as error:
                    raise ResearchError("RESEARCH_SOURCE_CHANGED", 409) from error
                if (mapped.selection_hash != binding.selection_hash
                        or mapped.counts_sha256 != run.input_hashes["counts"]
                        or mapped.metadata_sha256 != run.input_hashes["metadata"]):
                    raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)
            for identity, expected in set(binding.files.values()):
                try:
                    actual = self._geo.verified_download(run.chat, binding.source_id, identity)
                except GeoServiceError as error:
                    raise ResearchError("RESEARCH_SOURCE_CHANGED", 409) from error
                if actual.sha256 != expected:
                    raise ResearchError("RESEARCH_SOURCE_CHANGED", 409)

    def approve(self, chat: UUID, identity: UUID, digest: str) -> ResearchRun:
        with self._lock:
            run = self.read(chat, identity)
            if digest != run.digest or run.status != "AWAITING_APPROVAL":
                raise ResearchError("RESEARCH_APPROVAL_CONFLICT", 409)
            if run.chat_binding is not None and (
                self._published_turn is None
                or not self._published_turn(run.chat_binding)
                or (run.chat_binding.source_id is not None and (
                    self._selected_source is None
                    or self._selected_source(chat) != run.chat_binding.source_id
                ))
                or any(item.chat_binding and item.created_at > run.created_at
                       for item in self.history(chat))
            ):
                raise ResearchError("RESEARCH_APPROVAL_CONFLICT", 409)
            self._check_inputs(run, self._directory(chat, identity))
            queued = run.model_copy(update={"status": "QUEUED", "approved_at": datetime.now(UTC)})
            self._write(queued)
            try:
                self._jobs.submit(
                    f"research:{identity}", lambda cancelled: self._run(queued, cancelled)
                )
            except RuntimeError:
                self._write(run)
                raise ResearchError("RESEARCH_RUNNER_UNAVAILABLE", 503) from None
            return queued

    def reject(self, chat: UUID, identity: UUID, digest: str) -> ResearchRun:
        with self._lock:
            run = self.read(chat, identity)
            if digest != run.digest or run.status != "AWAITING_APPROVAL":
                raise ResearchError("RESEARCH_APPROVAL_CONFLICT", 409)
            cancelled = run.model_copy(update={
                "status": "CANCELLED", "finished_at": datetime.now(UTC),
            })
            self._write(cancelled)
            return cancelled

    def _run(self, run: ResearchRun, cancelled: Callable[[], bool]) -> None:
        directory = self._directory(run.chat, run.id)
        parameter_path = directory / "parameters.json"
        with self._lock:
            self._write(run.model_copy(update={"status": "RUNNING"}))
        try:
            record_progress(directory, "check_inputs")
            self._check_inputs(run, directory)
            (directory / "progress-plan.json").write_text(json.dumps([
                step.id for step in research_steps(
                    run.plan.kind, with_gene_sets="gene_sets" in run.input_hashes,
                    with_spatial_gene=(
                        isinstance(run.plan, SpatialPlan) and run.plan.gene is not None
                    ),
                )
            ]), encoding="utf-8")
            parameter_path.write_text(run.plan.model_dump_json(), encoding="utf-8")
            self._runner.run(
                spec=_Entrypoint(), attempt_dir=directory, parameters=parameter_path,
                cancelled=cancelled,
            )
            summary = json.loads((directory / "analysis_summary.json").read_bytes())
            if not isinstance(summary, dict) or not summary.get("method"):
                raise ResearchError("RESEARCH_OUTPUT_INVALID")
            alpha_val = getattr(run.plan, "alpha", 0.05)
            _enrich_summary(
                directory, summary, float(alpha_val) if isinstance(alpha_val, int | float) else 0.05
            )
            (directory / "analysis_summary.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            record_progress(directory, "publish")
            artifacts = self._publish(run, directory, summary)
            self._check_inputs(run, directory)
            updates = {"status": "COMPLETED", "summary": summary, "artifacts": artifacts}
        except (ResearchError, RRunnerError, OSError, ValueError) as error:
            code = self._code(directory, error)
            state = "INTERRUPTED" if isinstance(error, RExecutionCancelledError) else "FAILED"
            with self._lock:
                self._write(run.model_copy(update={
                    "status": state, "error": code, "finished_at": datetime.now(UTC),
                }))
            raise
        with self._lock:
            self._write(run.model_copy(update={**updates, "finished_at": datetime.now(UTC)}))

    def _publish(
        self, run: ResearchRun, directory: Path, summary: dict[str, JsonValue],
    ) -> tuple[ResearchArtifact, ...]:
        paper = read_paper(run.plan.paper_id) if isinstance(run.plan, PaperPlan) else None
        expected = {"analysis_summary.json", "session_info.txt"}
        if (directory / "progress.jsonl").is_file():
            expected.add("progress.jsonl")
        if paper is None:
            expected |= _EXPECTED[run.plan.kind]
        else:
            publish_paper(directory, paper, summary, self._script.with_name(VIEW_SCRIPT))
            expected |= DATA_ARTIFACTS
            expected.update(name for target in paper.targets for name in target.artifacts)
        if isinstance(run.plan, BulkPlan | BatchPlan) and run.plan.batch is not None:
            expected |= {
                "pca_batch_corrected.png", "pca_batch_corrected.csv", "batch_corrected_logcpm.csv",
            }
        if isinstance(run.plan, BulkPlan) and "gene_sets" in run.input_hashes:
            expected |= _EXPECTED["pathway"]
        if isinstance(run.plan, SpatialPlan) and run.plan.gene is not None:
            expected |= {"spatial_gene.png", "gene_expression.csv"}
        if isinstance(run.plan, CellPlan) and "gene_sets" in run.input_hashes:
            expected |= {"signature_scores.csv"}
        for name in expected:
            path = directory / name
            if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
                raise ResearchError("RESEARCH_OUTPUT_INVALID")
        report = (
            paper_report(directory, paper, summary) if paper else _report(directory, run, summary)
        )
        (directory / "report.html").write_text(report, encoding="utf-8")
        records = [
            ResearchArtifact(name=name, sha256=_file_hash(directory / name),
                             size=(directory / name).stat().st_size)
            for name in sorted(expected | {"report.html"})
        ]
        manifest = directory / "manifest.json"
        manifest.write_text(json.dumps({
            "run_id": str(run.id), "approval_digest": run.digest,
            "approved_at": run.approved_at.isoformat() if run.approved_at else None,
            "plan": run.plan.model_dump(mode="json"), "inputs": run.input_hashes,
            "script_sha256": run.script_sha256, "script_files": self._script_files(run.plan),
            "source": run.source.model_dump(mode="json") if run.source else None,
            "chat_binding": run.chat_binding.model_dump(mode="json") if run.chat_binding else None,
            **({"paper": paper.model_dump(mode="json")} if paper else {}),
            "summary": summary, "artifacts": [item.model_dump() for item in records],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        records.append(ResearchArtifact(
            name="manifest.json", sha256=_file_hash(manifest), size=manifest.stat().st_size,
        ))
        return tuple(records)

    @staticmethod
    def _code(directory: Path, error: Exception) -> str:
        if isinstance(error, ResearchError):
            return error.code
        try:
            contents = (directory / "logs/stderr.log").read_text(encoding="utf-8")
        except OSError:
            contents = ""
        code = re.search(r"^RESEARCH_[A-Z_]+\s*$", contents, flags=re.MULTILINE)
        if code:
            return code.group().strip()
        return error.code if isinstance(error, RRunnerError) else "RESEARCH_FAILED"

    def verify_evidence(self, chat: UUID, identity: UUID) -> ResearchRun:
        """Read-only provenance check; never approves, schedules or recomputes."""
        with self._lock:
            run = self.read(chat, identity)
            if run.status != "COMPLETED":
                raise ResearchError("EVIDENCE_RUN_NOT_COMPLETED", 409)
            self._check_inputs(run, self._directory(chat, identity))
            manifest = json.loads(self.artifact(chat, identity, "manifest.json").read_bytes())
            if manifest.get("script_files") != self._script_files(run.plan) or (
                manifest.get("inputs") != run.input_hashes
                or manifest.get("script_sha256") != run.script_sha256
            ):
                raise ResearchError("EVIDENCE_VERSION_CHANGED", 409)
            return run

    def artifact(self, chat: UUID, identity: UUID, name: str) -> Path:
        run = self.read(chat, identity)
        if run.status != "COMPLETED":
            raise ResearchError("RESEARCH_ARTIFACT_NOT_FOUND", 404)
        record = next((item for item in run.artifacts if item.name == name), None)
        if record is None or not re.fullmatch(r"[a-zA-Z0-9_.-]+", name):
            raise ResearchError("RESEARCH_ARTIFACT_NOT_FOUND", 404)
        path = self._directory(chat, identity) / name
        if not path.is_file() or path.is_symlink() or _file_hash(path) != record.sha256:
            raise ResearchError("RESEARCH_ARTIFACT_CHANGED", 409)
        return path
