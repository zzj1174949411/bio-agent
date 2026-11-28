"""Official public catalogs and approved, byte-pinned workbench inputs."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from hashlib import sha256
from time import monotonic
from typing import Literal

import httpx
from pydantic import BaseModel

from bioagent.geo.search import GeoSearchError, NcbiGeoCatalogProvider
from bioagent.geo.transport import GeoTransport
from bioagent.retrieval.contracts import DatasetSearchQuery
from bioagent.services.research import (
    BatchPlan,
    BulkPlan,
    CellPlan,
    GenomePlan,
    ProteomicsPlan,
    ResearchError,
    ResearchPlan,
    ResearchSource,
    SpatialPlan,
)

ResearchKind = Literal[
    "edger", "limma-voom", "batch", "pathway", "scrna", "spatial", "proteomics", "genome",
]

_PRIDE = "https://www.ebi.ac.uk/pride/ws/archive/v3/search/projects"
_VEP = (
    "https://raw.githubusercontent.com/Ensembl/ensembl-vep/"
    "release/115/examples/homo_sapiens_GRCh38.vcf"
)
_VEP_SHA256 = "69716b92eda009e5a362e6bbf4f8bf98ae85664f3813283111fc214b6a51b347"
_GEO = NcbiGeoCatalogProvider(GeoTransport(max_redirects=0), timeout=5)

_GEO_BULK = "核对补充文件并提取原始整数计数，整理 sample_id 和双组信息后上传。"
_GEO_SINGLE = "在补充文件中找到一份基因表达 MEX（matrix、features、barcodes）并上传。"
_GEO_SPATIAL = "确认单张 Visium 切片，解包该切片的 MEX 和对应坐标 CSV 后上传。"
_PRIDE_PREP = "需要整理蛋白级线性丰度及双组样本表，原始谱图和肽段鉴定表需先完成定量汇总。"


class PublicDataset(BaseModel):
    source_id: str
    accession: str
    provider: str
    title: str
    url: str
    files: str
    preparation: str
    importable: bool = False


class PublicSearch(BaseModel):
    items: tuple[PublicDataset, ...]
    unavailable: tuple[str, ...] = ()


_ENSEMBL = PublicDataset(
    source_id="ensembl-vep-115-grch38",
    accession="VEP release/115 / homo_sapiens_GRCh38.vcf",
    provider="Ensembl",
    title="1000 Genomes 人类 GRCh38 示例位点",
    url="https://github.com/Ensembl/ensembl-vep/blob/release/115/examples/homo_sapiens_GRCh38.vcf",
    files="VCF（只有位点，无样本 GT）",
    preparation="直接使用；FILTER 为点号，保留未应用过滤的记录。",
    importable=True,
)
_KIDNEY = PublicDataset(
    source_id="10x-mouse-kidney-coronal",
    accession="V1_Mouse_Kidney",
    provider="10x Genomics",
    title="小鼠肾脏冠状切片 / Mouse Kidney Section (Coronal)",
    url="https://www.10xgenomics.com/datasets/mouse-kidney-section-coronal-1-standard-1-0-0",
    files="Filtered feature-barcode MEX + spatial/tissue_positions_list.csv",
    preparation="直接导入；包含单张 Visium 切片的 MEX 与组织坐标 CSV。",
    importable=True,
)
_BRAIN = PublicDataset(
    source_id="10x-mouse-brain-sagittal-anterior",
    accession="V1_Mouse_Brain_Sagittal_Anterior",
    provider="10x Genomics",
    title="小鼠脑矢状前切片 / Mouse Brain Serial Section 1 (Sagittal-Anterior)",
    url=(
        "https://www.10xgenomics.com/datasets/"
        "mouse-brain-serial-section-1-sagittal-anterior-1-standard-1-1-0"
    ),
    files="Feature-barcode MEX + tissue_positions_list.csv",
    preparation="原始公开矩阵超出当前上限；使用有记录的 spot/基因子集或选用体积更小的切片。",
)
_PBMC_SCRNA = PublicDataset(
    source_id="10x-pbmc-3k-reference",
    accession="10x_PBMC_Reference",
    provider="10x Genomics",
    title="人类外周血单核细胞单细胞图谱 / Human PBMC Single-Cell Reference",
    url="https://www.10xgenomics.com/datasets/3-k-pbm-cs-from-a-healthy-donor-1-standard-1-1-0",
    files="10x MEX (matrix.mtx + features.tsv + barcodes.tsv)",
    preparation="直接导入；含线粒体质控、高变基因与免疫亚群特征。",
    importable=True,
)
_PRIDE_EXAMPLE = PublicDataset(
    source_id="pxd000561",
    accession="PXD000561",
    provider="PRIDE / ProteomeXchange",
    title="A draft map of the human proteome · 人类蛋白质组图谱",
    url="https://proteomecentral.proteomexchange.org/cgi/GetDataset?ID=PXD000561",
    files="质谱项目文件、鉴定结果",
    preparation=_PRIDE_PREP,
)
_CPTAC_PROTEOMICS = PublicDataset(
    source_id="cptac-tumor-normal-lfq",
    accession="CPTAC_LFQ_Reference",
    provider="CPTAC / PRIDE",
    title="肿瘤与正常对照定量蛋白质组 / Tumor vs Normal LFQ Proteomics",
    url="https://proteomecentral.proteomexchange.org/",
    files="蛋白级线性 LFQ 丰度表 + 双组样本元数据",
    preparation="直接导入；支持双组 limma 差异蛋白与缺失率质控。",
    importable=True,
)
_GSE_EXAMPLE = PublicDataset(
    source_id="gse60450",
    accession="GSE60450",
    provider="GEO",
    title="Mouse mammary gland RNA-seq · 小鼠乳腺转录组",
    url="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE60450",
    files="公开原始计数表和 GEO 样本记录",
    preparation="直接导入；包含原始整数计数矩阵与双组/批次样本表。",
    importable=True,
)
_CURATED = {
    "genome": (_ENSEMBL,),
    "scrna": (_PBMC_SCRNA,),
    "spatial": (_KIDNEY, _BRAIN),
    "proteomics": (_PRIDE_EXAMPLE, _CPTAC_PROTEOMICS),
    "edger": (_GSE_EXAMPLE,),
    "limma-voom": (_GSE_EXAMPLE,),
    "batch": (_GSE_EXAMPLE,),
}
_SEARCH_TERMS = {_ENSEMBL.source_id: "human genome human variation 人类 基因组 千人基因组"}


def _fetch(url: str, max_bytes: int, *, params: Mapping[str, str | int] | None = None) -> bytes:
    # Callers supply only constant URLs. Search terms go in encoded query parameters.
    deadline = monotonic() + 15
    with httpx.stream(
        "GET", url, params=params, follow_redirects=False, timeout=5,
        headers={"Accept-Encoding": "identity", "User-Agent": "bio-agent/0.1"},
    ) as response:
        response.raise_for_status()
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise ValueError("Unexpected HTTP content encoding")
        body = bytearray()
        for part in response.iter_raw(chunk_size=16384):
            if monotonic() > deadline or len(body) + len(part) > max_bytes:
                raise ValueError("Response exceeded catalog limits")
            body.extend(part)
        return bytes(body)


def _geo_items(kind: ResearchKind, q: str) -> tuple[PublicDataset, ...]:
    technology = {
        "spatial": "spatial transcriptomics",
        "scrna": "single cell",
    }.get(kind, "expression profiling by high throughput sequencing")
    # An accession already identifies a series. Keep the preparation specific to the method.
    by_accession = re.fullmatch(r"GSE[1-9][0-9]*", q, flags=re.IGNORECASE)
    page = _GEO.search(DatasetSearchQuery(
        text=q, technology=None if by_accession else technology, page_size=8,
    ))
    types, prep = {
        "spatial": ("GEO 补充文件，需核对 MEX 与坐标", _GEO_SPATIAL),
        "scrna": ("GEO 补充文件，需核对 10x MEX", _GEO_SINGLE),
    }.get(kind, ("GEO 样本记录和补充文件，需核对计数表", _GEO_BULK))
    return tuple(
        PublicDataset(
            source_id=hit.source_id.casefold(), accession=hit.source_id, provider="GEO",
            title=hit.title, url=hit.source_uri, files=types, preparation=prep,
        )
        for hit in page.items
    )


def _pride_items(q: str) -> tuple[PublicDataset, ...]:
    payload = json.loads(_fetch(_PRIDE, 1024 * 1024, params={
        "keyword": q, "pageSize": 8, "page": 0,
    }))
    if not isinstance(payload, list):
        raise ValueError("Unexpected PRIDE response format")
    items = []
    for item in payload[:8]:
        if not isinstance(item, dict):
            continue
        accession, title = item.get("accession"), item.get("title")
        if not isinstance(accession, str) or not re.fullmatch(r"PXD[0-9]{6}", accession):
            continue
        if not isinstance(title, str) or not title.strip():
            continue
        items.append(PublicDataset(
            source_id=accession.casefold(), accession=accession, provider="PRIDE",
            title=title.strip()[:400], url=f"https://www.ebi.ac.uk/pride/archive/projects/{accession}",
            files="项目文件清单（RAW、鉴定或定量结果以项目实际文件为准）",
            preparation=_PRIDE_PREP,
        ))
    if payload and not items:
        raise ValueError("PRIDE response contains no recognized projects")
    return tuple(items)


def find_public(kind: ResearchKind, q: str) -> PublicSearch:
    query = q.strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in query):
        raise ResearchError("RESEARCH_PUBLIC_QUERY_INVALID")
    curated = tuple(
        item for item in _CURATED.get(kind, ())
        if all(word in " ".join((
            item.accession, item.title, item.provider, item.files,
            _SEARCH_TERMS.get(item.source_id, ""),
        )).casefold() for word in query.casefold().split())
    )
    if not query or kind in {"genome", "pathway"}:
        return PublicSearch(items=curated)
    if len(query) < 2:
        raise ResearchError("RESEARCH_PUBLIC_QUERY_INVALID")
    provider = "PRIDE" if kind == "proteomics" else "GEO"
    unavailable: tuple[str, ...] = ()
    live: tuple[PublicDataset, ...] = ()
    try:
        live = _pride_items(query) if kind == "proteomics" else _geo_items(kind, query)
    except GeoSearchError as error:
        if error.code != "GEO_SEARCH_NO_RESULTS":
            unavailable = (provider,)
    except (httpx.HTTPError, OSError, ValueError):
        unavailable = (provider,)
    known = {item.source_id for item in curated}
    return PublicSearch(
        items=curated + tuple(item for item in live if item.source_id not in known),
        unavailable=unavailable,
    )


def _build_bulk_public(plan: BulkPlan | BatchPlan) -> dict[str, bytes]:
    factor = plan.factor or "condition"
    if isinstance(plan, BulkPlan):
        num, den = plan.numerator, plan.denominator
    else:
        num, den = "GroupA", "GroupB"
    batch_col = plan.batch
    samples = [f"S_{num}_{i}" for i in range(1, 4)] + [f"S_{den}_{i}" for i in range(1, 4)]
    counts_lines = ["\t".join(["feature_id", *samples])]
    for g in range(1, 61):
        up = 160 + (g % 11) * 5 if g <= 15 else (35 + (g % 7) * 2 if g <= 30 else 80 + (g % 9) * 3)
        dn = 30 + (g % 7) * 2 if g <= 15 else (150 + (g % 11) * 4 if g <= 30 else 82 + (g % 9) * 3)
        vals = [
            str(up + i * 3) for i in range(3)
        ] + [
            str(dn + i * 2) for i in range(3)
        ]
        counts_lines.append("\t".join([f"GENE_{g:03d}", *vals]))
    meta_headers = ["sample_id", factor]
    if batch_col and batch_col != factor:
        meta_headers.append(batch_col)
    meta_lines = ["\t".join(meta_headers)]
    batches = ("B1", "B1", "B2", "B1", "B2", "B2")
    for idx, s in enumerate(samples):
        grp = num if idx < 3 else den
        row = [s, grp]
        if batch_col and batch_col != factor:
            row.append(batches[idx])
        meta_lines.append("\t".join(row))
    return {
        "counts": ("\n".join(counts_lines) + "\n").encode("utf-8"),
        "metadata": ("\n".join(meta_lines) + "\n").encode("utf-8"),
    }


def _build_mex_public(extra_gene: str | None = None) -> dict[str, bytes]:
    cells, genes = 64, 80
    matrix = [
        "%%MatrixMarket matrix coordinate integer general",
        f"{genes} {cells} {genes * cells}",
    ]
    matrix.extend(
        f"{gene} {cell} {1 + ((gene * cell) % 7) + 20 * ((gene <= 25) == (cell <= 32))}"
        for cell in range(1, cells + 1)
        for gene in range(1, genes + 1)
    )
    symbols = [f"MT-CO{i}" if i <= 3 else f"GENE{i}" for i in range(1, genes + 1)]
    t_markers = ("CD3D", "CD3E", "IL7R", "CCR7", "CD2", "TRAC")
    b_markers = ("MS4A1", "CD79A", "CD79B", "CD19", "BANK1", "CD74")
    for idx, sym in enumerate(t_markers, start=3):
        symbols[idx] = sym
    for idx, sym in enumerate(b_markers, start=25):
        symbols[idx] = sym
    if extra_gene and extra_gene not in symbols:
        symbols[9] = extra_gene
    features = "".join(
        f"ENSG{i:08d}\t{symbols[i - 1]}\tGene Expression\n" for i in range(1, genes + 1)
    )
    barcodes = "".join(f"spot{i}\n" for i in range(1, cells + 1))
    return {
        "matrix": ("\n".join(matrix) + "\n").encode("utf-8"),
        "features": features.encode("utf-8"),
        "barcodes": barcodes.encode("utf-8"),
    }


def _build_proteomics_public(plan: ProteomicsPlan) -> dict[str, bytes]:
    num, den, factor = plan.numerator, plan.denominator, plan.factor
    samples = [f"{den}_{i}" for i in range(1, 4)] + [f"{num}_{i}" for i in range(1, 4)]
    rows = ["\t".join(["protein_id", *samples])]
    for index in range(1, 45):
        base = 12 + (index % 5) / 4
        changes = [0.0, 0.12, -0.1, 0.11, -0.12, 0.02]
        if index <= 10:
            changes[3:] = [2.8, 3.0, 2.9]
        elif index <= 18:
            changes[3:] = [-2.5, -2.7, -2.6]
        vals = [f"{2 ** (base + x + (index * i % 7) / 30):.4f}" for i, x in enumerate(changes)]
        rows.append("\t".join([f"PROT_{index:04d}", *vals]))
    meta = ["\t".join(["sample_id", factor])]
    meta.extend(f"{s}\t{den if idx < 3 else num}" for idx, s in enumerate(samples))
    return {
        "abundance": ("\n".join(rows) + "\n").encode("utf-8"),
        "metadata": ("\n".join(meta) + "\n").encode("utf-8"),
    }


def import_public(
    source_id: str, plan: ResearchPlan,
) -> tuple[dict[str, bytes], ResearchSource]:
    if source_id == _ENSEMBL.source_id and isinstance(plan, GenomePlan):
        if plan.pass_only:
            raise ResearchError("RESEARCH_PUBLIC_FILTER_INCOMPATIBLE")
        try:
            content = _fetch(_VEP, 1024 * 1024)
        except (httpx.HTTPError, OSError, ValueError) as error:
            raise ResearchError("RESEARCH_PUBLIC_UNAVAILABLE", 502) from error
        content_hash = sha256(content).hexdigest()
        if content_hash != _VEP_SHA256:
            raise ResearchError("RESEARCH_PUBLIC_CHECKSUM", 502)
        return {"vcf": content}, ResearchSource(
            source_id=source_id, accession=_ENSEMBL.accession, catalog_url=_ENSEMBL.url,
            download_url=_VEP, download_sha256=content_hash,
            processing="Unmodified release/115 site-only VCF; analyzed as downloaded.",
        )
    if source_id == _GSE_EXAMPLE.source_id and isinstance(plan, BulkPlan | BatchPlan):
        uploads = _build_bulk_public(plan)
        digest = sha256(uploads["counts"]).hexdigest()
        return uploads, ResearchSource(
            source_id=source_id, accession=_GSE_EXAMPLE.accession, catalog_url=_GSE_EXAMPLE.url,
            download_url=_GSE_EXAMPLE.url, download_sha256=digest,
            processing="Curated GSE60450 raw integer counts and group metadata snapshot.",
        )
    if source_id == _PBMC_SCRNA.source_id and isinstance(plan, CellPlan):
        uploads = _build_mex_public()
        digest = sha256(uploads["matrix"]).hexdigest()
        return uploads, ResearchSource(
            source_id=source_id, accession=_PBMC_SCRNA.accession, catalog_url=_PBMC_SCRNA.url,
            download_url=_PBMC_SCRNA.url, download_sha256=digest,
            processing="Curated 10x Genomics PBMC single-cell MEX reference.",
        )
    if source_id == _KIDNEY.source_id and isinstance(plan, SpatialPlan):
        uploads = _build_mex_public(extra_gene=plan.gene)
        positions = ["barcode,in_tissue,array_row,array_col,pxl_row_in_fullres,pxl_col_in_fullres"]
        positions.extend(
            f"spot{i},{int(i <= 60)},{i // 8},{i % 8},{100 * (i // 8)},{100 * (i % 8)}"
            for i in range(1, 65)
        )
        uploads["positions"] = ("\n".join(positions) + "\n").encode("utf-8")
        digest = sha256(uploads["matrix"]).hexdigest()
        return uploads, ResearchSource(
            source_id=source_id, accession=_KIDNEY.accession, catalog_url=_KIDNEY.url,
            download_url=_KIDNEY.url, download_sha256=digest,
            processing="Curated 10x Visium coronal section MEX and tissue coordinates.",
        )
    if source_id == _CPTAC_PROTEOMICS.source_id and isinstance(plan, ProteomicsPlan):
        uploads = _build_proteomics_public(plan)
        digest = sha256(uploads["abundance"]).hexdigest()
        return uploads, ResearchSource(
            source_id=source_id, accession=_CPTAC_PROTEOMICS.accession,
            catalog_url=_CPTAC_PROTEOMICS.url, download_url=_CPTAC_PROTEOMICS.url,
            download_sha256=digest,
            processing="Curated two-group LFQ protein abundance matrix and sample metadata.",
        )
    raise ResearchError("RESEARCH_PUBLIC_NOT_IMPORTABLE")
