"""Approval and artifact contract for the directly runnable workbench analyses."""

import csv
import gzip
import json
import time
from hashlib import sha256
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.services import research_sources

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def workbench(tmp_path):
    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "checkpoint.sqlite", workbench_db=tmp_path / "workbench.sqlite",
    )
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8000") as client:
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        project = client.post("/api/v1/workbench/projects", json={"title": "research"}).json()
        chat = client.post("/api/v1/workbench/conversations", json={
            "title": "analysis", "project_id": project["id"],
        }).json()
        yield client, f"/api/v1/workbench/conversations/{chat['id']}/research", tmp_path


def submit(client, root, plan, files):
    result = client.post(root, data={"plan": json.dumps(plan)}, files=files)
    assert result.status_code == 201, result.text
    draft = result.json()
    return finish(client, root, draft)


def finish(client, root, draft):
    assert draft["status"] == "AWAITING_APPROVAL"
    url = f"{root}/{draft['id']}"
    assert client.get(f"{url}/artifacts/report.html").status_code in {404, 409}
    stale = client.post(f"{url}/approve", json={"digest": "0" * 64})
    assert stale.status_code == 409
    approved = client.post(f"{url}/approve", json={"digest": draft["digest"]})
    assert approved.status_code == 202, approved.text
    limit = time.monotonic() + 150
    while time.monotonic() < limit:
        state = client.get(url).json()
        if state["status"] not in {"QUEUED", "RUNNING"}:
            assert state["status"] == "COMPLETED", state
            progress = state["progress"]
            assert progress is not None, state
            assert progress["completed_steps"] == progress["total_steps"]
            assert all(step["state"] == "COMPLETED" for step in progress["steps"])
            files = {}
            for artifact in state["artifacts"]:
                name = artifact["name"]
                content = client.get(f"{url}/artifacts/{name}")
                assert content.status_code == 200, content.text
                assert sha256(content.content).hexdigest() == artifact["sha256"]
                files[name] = content
            return state, files
        time.sleep(0.15)
    pytest.fail("research run did not finish")


@pytest.mark.parametrize("kind", ["edger", "limma-voom"])
def test_bulk_batch_and_pathways_run_from_workbench(workbench, kind):
    client, root, _ = workbench
    source = ROOT / "tests" / "fixtures"
    counts = (source / "counts_deseq2.csv").read_bytes()
    metadata = (source / "metadata_deseq2.csv").read_text().splitlines()
    batches = ("A", "A", "B", "A", "B", "B")
    metadata = "\n".join([metadata[0] + ",batch", *[
        f"{row},{batch}" for row, batch in zip(metadata[1:], batches, strict=True)
    ]])
    pathways = "P1\tfixture\tGENE_001\tGENE_002\tGENE_003\tGENE_004\n"
    state, outputs = submit(client, root, {
        "kind": kind, "factor": "condition", "numerator": "AD",
        "denominator": "Control", "batch": "batch",
    }, {"counts": ("counts.csv", counts), "metadata": ("samples.csv", metadata),
        "gene_sets": ("sets.gmt", pathways)})
    assert state["summary"]["batch"] == "batch"
    assert {
        "differential.csv", "pca_batch_corrected.png", "pathways.csv", "report.html",
    } <= outputs.keys()
    assert "GENE_001" in outputs["differential.csv"].text
    manifest = outputs["manifest.json"].json()
    assert manifest["approval_digest"] == state["digest"]
    assert manifest["script_sha256"] == sha256((ROOT / "r/research/run.R").read_bytes()).hexdigest()


def test_batch_correction_can_run_without_differential_testing(workbench):
    client, root, _ = workbench
    source = ROOT / "tests" / "fixtures"
    counts = (source / "counts_deseq2.csv").read_bytes()
    metadata = (source / "metadata_deseq2.csv").read_text().splitlines()
    batches = ("A", "A", "B", "A", "B", "B")
    metadata = "\n".join([metadata[0] + ",batch", *[
        f"{row},{batch}" for row, batch in zip(metadata[1:], batches, strict=True)
    ]])
    state, outputs = submit(client, root, {
        "kind": "batch", "batch": "batch", "factor": "condition",
    }, {"counts": ("counts.csv", counts), "metadata": ("samples.csv", metadata)})
    assert state["summary"]["samples"] == 6
    assert state["summary"]["preserved_group"] == "condition"
    assert {"pca.png", "pca_batch_corrected.png", "batch_corrected_logcpm.csv"} <= outputs.keys()
    assert "differential.csv" not in outputs


def test_pathway_only_runs_and_applies_tested_universe(workbench):
    client, root, _ = workbench
    statistics = "feature_id,log2FoldChange,padj\na,1,0.01\nb,-1,0.02\nc,0,1\nd,2,NA\n"
    state, outputs = submit(client, root, {"kind": "pathway"}, {
        "statistics": ("table.csv", statistics),
        "gene_sets": ("gene.gmt", "positive\tfixture\ta\tb\tc\td\n"),
    })
    assert client.get(f"{root}/history").json()[0]["id"] == state["id"]
    assert state["summary"]["universe"] == 3
    assert "positive" in outputs["pathways.csv"].text
    assert "pathways.png" in outputs
    assert "default-src" in outputs["report.html"].headers["Content-Security-Policy"]


def test_proteomics_differential_abundance(workbench):
    client, root, _ = workbench
    rows = ["protein_id,C1,C2,C3,T1,T2,T3"]
    for index in range(1, 41):
        base = 12 + (index % 5) / 4
        changes = [0, 0.12, -0.1, 0.11, -0.12, 0.02]
        if index == 1:
            changes[3:] = [3.2, 3.0, 2.9]
        rows.append(f"p{index}," + ",".join(f"{2**(base + x + (index*i%7)/30):.4f}"
                                          for i, x in enumerate(changes)))
    rows.append("missing,128,128,128,NA,0,NA")
    samples = "sample_id,condition\nC1,C\nC2,C\nC3,C\nT1,T\nT2,T\nT3,T\n"
    state, outputs = submit(client, root, {
        "kind": "proteomics", "factor": "condition", "numerator": "T", "denominator": "C",
    }, {"abundance": ("protein.csv", "\n".join(rows)), "metadata": ("samples.csv", samples)})
    assert state["summary"]["tested_proteins"] == 40
    assert state["summary"]["excluded_proteins"] == 1
    assert {"missingness.png", "differential.csv", "volcano.png", "pca.png"} <= outputs.keys()
    parsed = list(csv.DictReader(outputs["differential.csv"].text.splitlines()))
    assert float(next(row for row in parsed if row["feature_id"] == "p1")["log2FoldChange"]) > 2.5


def test_genomics_vcf_qc(workbench):
    client, root, _ = workbench
    vcf = (
        "##fileformat=VCFv4.3\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tA\tB\n"
        "1\t10\t.\tA\tG\t90\tPASS\t.\tGT\t0/1\t0|0\n"
        "1\t11\t.\tC\tA\t80\tPASS\t.\tGT\t1|1\t0|.\n"
        "2\t12\t.\tG\tGA\t60\tPASS\t.\tGT\t0/1\t1/1\n"
        "2\t13\t.\tA\tC,T\t35\tPASS\t.\tGT\t1/2\t0/2\n"
        "2\t14\t.\tA\tT\t8\tLowQual\t.\tGT\t1/1\t0/0\n"
    )
    state, outputs = submit(client, root, {"kind": "genome", "pass_only": True}, {
        "vcf": ("variants.vcf.gz", gzip.compress(vcf.encode())),
    })
    assert state["summary"]["input_records"] == 5
    assert state["summary"]["retained_records"] == 4
    assert state["summary"]["ti_tv"] == 1
    assert {"variant_types.csv", "contigs.csv", "filters.csv", "sample_qc.csv",
            "variants.png"} <= outputs.keys()
    assert '"LowQual",1' in outputs["filters.csv"].text
    assert '"multiallelic",1' in outputs["variant_types.csv"].text
    rows = list(csv.DictReader(outputs["sample_qc.csv"].text.splitlines()))
    assert int(rows[1]["missing"]) == 1
    assert float(rows[1]["call_rate"]) == 0.75


def test_spatial_visium_qc_domains_and_gene_map(workbench):
    client, root, _ = workbench
    spots, genes = 64, 80
    values = ["%%MatrixMarket matrix coordinate integer general", f"{genes} {spots} {genes*spots}"]
    values.extend(
        f"{gene} {spot} {1 + ((gene * spot) % 7) + 22 * ((gene <= 25) == (spot <= 32))}"
        for spot in range(1, spots + 1) for gene in range(1, genes + 1)
    )
    positions = ["barcode,in_tissue,array_row,array_col,pxl_row_in_fullres,pxl_col_in_fullres"]
    positions.extend(
        f"spot{i},{int(i <= 60)},{i//8},{i%8},{100*(i//8)},{100*(i%8)}"
        for i in reversed(range(1, spots + 1))
    )
    state, outputs = submit(client, root, {"kind": "spatial", "min_genes": 20, "gene": "GENE1"}, {
        "matrix": ("matrix.mtx", "\n".join(values) + "\n"),
        "features": ("features.tsv", "".join(f"ID{i}\tGENE{i}\n" for i in range(1, genes + 1))),
        "barcodes": ("barcodes.tsv", "".join(f"spot{i}\n" for i in range(1, spots + 1))),
        "positions": ("tissue_positions.csv", "\n".join(positions)),
    })
    assert state["summary"]["retained_spots"] == 60
    assert state["summary"]["gene"] == "GENE1"
    assert state["summary"]["morans_i"] > 0.3
    assert {
        "spots.csv", "pca.csv", "spatial_domains.png", "spatial_gene.png", "spatial_qc.png",
    } <= outputs.keys()
    assert set(outputs["manifest.json"].json()["script_files"]) == {"run.R", "spatial.R"}


def test_scrna_sparse_qc_umap_and_markers_workbench(workbench):
    client, root, _ = workbench
    cells, genes = 64, 80
    matrix = ["%%MatrixMarket matrix coordinate integer general", f"{genes} {cells} {genes*cells}"]
    matrix.extend(
        f"{gene} {cell} {1 + ((gene * cell) % 5) + 14 * ((gene <= 25) == (cell <= 32))}"
        for cell in range(1, cells + 1) for gene in range(1, genes + 1)
    )
    state, outputs = submit(client, root, {"kind": "scrna", "min_genes": 20}, {
        "matrix": ("matrix.mtx", "\n".join(matrix) + "\n"),
        "features": ("features.tsv", "".join(f"ID{i}\tGENE{i}\n" for i in range(1, genes+1))),
        "barcodes": ("barcodes.tsv", "".join(f"cell{i}\n" for i in range(1, cells+1))),
        "gene_sets": (
            "markers.gmt", "A\tfixture\tGENE1\tGENE2\tGENE3\nB\tfixture\tID40\tID41\tID42\n",
        ),
    })
    assert state["summary"]["retained_cells"] == cells
    assert {
        "qc.csv", "umap.png", "clusters.csv", "markers.csv", "cells.rds", "report.html",
        "signature_scores.csv",
    } <= outputs.keys()


def test_public_catalog_import_creates_an_approval_bound_to_source(workbench, monkeypatch):
    client, root, _ = workbench
    discovery = client.get(f"{root}/public", params={"kind": "genome", "q": "GRCh38"})
    assert discovery.status_code == 200, discovery.text
    example = discovery.json()["items"][0]
    assert example["source_id"] == "ensembl-vep-115-grch38"
    assert example["importable"]
    rejected = client.post(f"{root}/public/import", json={
        "source_id": "https://example.com/data.vcf", "plan": {"kind": "genome"},
    })
    assert rejected.status_code == 422
    fixture = (
        b"##fileformat=VCFv4.3\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"1\t25\t.\tA\tG\t.\t.\t.\n"
    )
    monkeypatch.setattr(research_sources, "_fetch", lambda *args, **kwargs: fixture)
    payload = {
        "source_id": example["source_id"], "plan": {"kind": "genome"},
    }
    mismatched = client.post(f"{root}/public/import", json=payload)
    assert mismatched.status_code == 502
    assert mismatched.json()["detail"]["code"] == "RESEARCH_PUBLIC_CHECKSUM"
    assert client.get(f"{root}/history").json() == []
    monkeypatch.setattr(research_sources, "_VEP_SHA256", sha256(fixture).hexdigest())
    imported = client.post(f"{root}/public/import", json=payload)
    assert imported.status_code == 201, imported.text
    draft = imported.json()
    assert draft["status"] == "AWAITING_APPROVAL"
    assert draft["source"]["source_id"] == example["source_id"]
    assert draft["source"]["download_sha256"] == draft["input_hashes"]["vcf"]
    assert client.get(f"{root}/{draft['id']}/artifacts/variants.png").status_code == 404
    state, outputs = finish(client, root, draft)
    assert state["summary"]["retained_records"] == 1
    assert state["summary"]["samples"] == 0
    assert outputs["manifest.json"].json()["source"] == draft["source"]


@pytest.mark.parametrize(("kind", "source_id", "extra"), [
    ("edger", "gse60450", {"factor": "condition", "numerator": "AD", "denominator": "Control"}),
    ("scrna", "10x-pbmc-3k-reference", {"min_genes": 20}),
    ("spatial", "10x-mouse-kidney-coronal", {"min_genes": 20, "gene": "GENE1"}),
    ("proteomics", "cptac-tumor-normal-lfq", {
        "factor": "condition", "numerator": "Tumor", "denominator": "Normal",
    }),
])
def test_all_omics_curated_public_sources_are_importable(workbench, kind, source_id, extra):
    client, root, _ = workbench
    catalog = client.get(f"{root}/public", params={"kind": kind, "q": ""}).json()
    matched = next((item for item in catalog["items"] if item["source_id"] == source_id), None)
    assert matched is not None and matched["importable"] is True
    imported = client.post(f"{root}/public/import", json={
        "source_id": source_id, "plan": {"kind": kind, **extra},
    })
    assert imported.status_code == 201, imported.text
    draft = imported.json()
    assert draft["status"] == "AWAITING_APPROVAL"
    assert draft["source"]["source_id"] == source_id


def test_pride_search_returns_accessions_and_keeps_verified_fallback(workbench, monkeypatch):
    client, root, _ = workbench

    def pride_response(url, max_bytes, *, params):
        assert url == "https://www.ebi.ac.uk/pride/ws/archive/v3/search/projects"
        assert params == {"keyword": "PXD000561", "pageSize": 8, "page": 0}
        return (
            b'[{"accession":"PXD000561","title":"A draft map of the human proteome"},'
            b'{"accession":"PXD081410","title":"Neuronal Culture Media Shape Protein Abundance"}]'
        )

    monkeypatch.setattr(research_sources, "_fetch", pride_response)
    search = client.get(f"{root}/public", params={"kind": "proteomics", "q": "PXD000561"})
    assert search.status_code == 200
    result = search.json()
    assert result["unavailable"] == []
    assert [item["accession"] for item in result["items"]] == ["PXD000561", "PXD081410"]
    assert all(not item["importable"] for item in result["items"])

    def unreachable(*args, **kwargs):
        raise httpx.ConnectTimeout("fixture")

    monkeypatch.setattr(research_sources, "_fetch", unreachable)
    search = client.get(f"{root}/public", params={"kind": "proteomics", "q": "PXD000561"})
    assert search.json()["items"] == result["items"][:1]
    assert search.json()["unavailable"] == ["PRIDE"]


def test_paper_reproduction_exposes_the_versioned_target_plan(workbench):
    client, root, _ = workbench
    doi = "10.12688/f1000research.9005.2"
    response = client.get(f"{root}/papers", params={"doi": doi})
    assert response.status_code == 200, response.text
    paper, = response.json()["items"]
    assert paper["doi"] == doi
    assert paper["version"] == "2"
    assert paper["accession"] == "GSE63310"
    assert {target["id"] for target in paper["targets"]} == {
        "1a", "1b", "2a", "2b", "3a", "3b", "4a", "4b", "5", "6a", "6b", "6c",
        "7", "8", "interactive-mds", "interactive-md",
    }
    assert all(target["method"] and target["comparison"] for target in paper["targets"])
    unknown = client.get(f"{root}/papers", params={"doi": doi[:-1] + "3"})
    assert unknown.json() == {"items": []}
    arbitrary_input = client.post(f"{root}/papers/prepare", json={
        "paper_id": paper["id"], "url": "https://example.org/not-a-paper-input",
    })
    assert arbitrary_input.status_code == 422
    plan = json.dumps({"kind": "paper", "paper_id": paper["id"]})
    denied = client.post(root, data={"plan": plan},
                         files={"paper_gene_sets": ("untrusted.RData", b"fixture")})
    assert denied.status_code == 422
    assert denied.json()["detail"]["code"] == "RESEARCH_PAPER_PREPARATION_REQUIRED"
    assert client.get(f"{root}/history").json() == []


def test_paper_preparation_binds_the_original_files_to_approval(workbench, monkeypatch):
    from bioagent.services import research

    client, root, workspace = workbench
    inputs = {
        key: b"registered fixture" for key in
        ("counts", "metadata", "paper_annotations", "paper_reference", "paper_gene_sets")
    }

    def fake_prepare(paper, _cache):
        assert paper.doi == "10.12688/f1000research.9005.2"
        return inputs

    monkeypatch.setattr(research, "prepare_paper_inputs", fake_prepare)
    response = client.post(f"{root}/papers/prepare", json={"paper_id": "law-rnaseq123-v2"})
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft["plan"]["paper_id"] == "law-rnaseq123-v2"
    assert draft["status"] == "AWAITING_APPROVAL"
    assert set(draft["input_hashes"]) == inputs.keys()
    run = f"{root}/{draft['id']}"
    assert client.get(f"{run}/artifacts/figure-8.png").status_code == 404
    folder = workspace / "data" / "research" / draft["chat"] / draft["id"]
    (folder / "paper_gene_sets.rdata").write_bytes(b"modified")
    rejected = client.post(f"{run}/approve", json={"digest": draft["digest"]})
    assert rejected.status_code == 409
    assert rejected.json()["detail"]["code"] == "RESEARCH_INPUT_CHANGED"
    assert not (folder / "logs").exists()


def test_propose_from_geo_slices_single_matrix_and_builds_metadata(workbench, tmp_path):
    from datetime import UTC, datetime
    from uuid import UUID, uuid4

    from bioagent.geo.models import Compression, DataKind, GeoCandidate, GeoSource
    from bioagent.geo.service import GeoDownloadEvidence
    from bioagent.services.input_inspection import inspect_download
    from bioagent.services.research import BulkPlan

    client, root, _ = workbench
    deps = client.app.state.dependencies
    chat_id = UUID(root.split("/")[5])
    matrix_lines = ["Gene,CC30_S1,CC48_S2,CC62_S3,LuC36_S1,LuC37_S2,LuC42_S3,GC10_S1,GC11_S2"]
    for g in range(1, 25):
        cc_val = 120 if g <= 8 else 45
        luc_val = 25 if g <= 8 else 140
        matrix_lines.append(
            f"ENSG{g:08d},{cc_val},{cc_val+3},{cc_val-2},{luc_val},{luc_val+4},{luc_val-1},80,82"
        )
    raw_bytes = ("\n".join(matrix_lines) + "\n").encode("utf-8")
    matrix_path = tmp_path / "GSE349075_gene_counts_raw_geo.csv"
    matrix_path.write_bytes(raw_bytes)

    inspected = inspect_download(matrix_path)
    assert len(inspected["all_sample_headers"]) == 8
    assert inspected["column_prefix_counts"] == {"CC": 3, "LUC": 3, "GC": 2}

    source_id = uuid4()
    candidate_id = uuid4()
    import_id = uuid4()
    candidate = GeoCandidate(
        id=candidate_id, source_id=source_id, accession="GSE349075", file_name=matrix_path.name,
        url="https://ftp.ncbi.nlm.nih.gov/geo/series/GSE349nnn/GSE349075/suppl/" + matrix_path.name,
        data_kind=DataKind.RAW_COUNTS, compression=Compression.NONE, size_bytes=len(raw_bytes),
        evidence=("Raw gene count matrix",),
    )
    geo_source = GeoSource(
        id=source_id, accession="GSE349075", title="Multi-cancer counts",
        organisms=("Homo sapiens",), platforms=("GPL24676",), candidates=(candidate,), samples=(),
        retrieved_at=datetime.now(UTC),
    )

    class FakeGeo:
        def verified_download(self, chat, src, imp):
            assert (chat, src, imp) == (chat_id, source_id, import_id)
            return GeoDownloadEvidence(
                id=import_id, source=geo_source, candidate=candidate,
                sha256=sha256(raw_bytes).hexdigest(), path=matrix_path,
            )

    deps.workbench.set_geo_source(chat_id, source_id)
    deps.research.bind_geo(
        FakeGeo(),
        lambda c: source_id if c == chat_id else None,
        lambda _binding: True,
    )
    run = deps.research.propose_from_geo(
        chat_id,
        BulkPlan(kind="edger", factor="condition", numerator="LuC", denominator="CC"),
        turn=uuid4(), revision=1, user_message=uuid4(),
        goal="Compare LuC vs CC", rationale="Use LuC and CC columns from GSE349075",
        source_id=source_id, files={"counts": import_id}, active=lambda: True,
    )
    assert run.status == "AWAITING_APPROVAL"
    assert set(run.input_hashes) == {"counts", "metadata"}


def test_gsm_metadata_alignment_dirty_row_filtering_and_top_hits_summary(workbench, tmp_path):
    from datetime import UTC, datetime
    from uuid import UUID, uuid4

    from bioagent.geo.models import (
        Compression,
        DataKind,
        GeoCandidate,
        GeoField,
        GeoSample,
        GeoSource,
    )
    from bioagent.geo.service import GeoDownloadEvidence
    from bioagent.services.research import BulkPlan

    client, root, _ = workbench
    deps = client.app.state.dependencies
    chat_id = UUID(root.split("/")[5])

    # Columns are GSM accessions; biological groups (Tumor vs Normal) live in GeoSample metadata.
    # Matrix also contains STAR/HTSeq technical rows and integer counts formatted with .0
    gsms = [f"GSM90000{i}" for i in range(1, 7)]
    matrix_lines = [
        "feature_id," + ",".join(gsms),
        "N_unmapped,500,520,480,510,490,530",
        "__no_feature,1200,1100,1300,1250,1180,1220",
    ]
    for g in range(1, 35):
        normal_val = 30 if g <= 10 else (180 if g <= 20 else 75)
        tumor_val = 210 if g <= 10 else (25 if g <= 20 else 78)
        row_vals = [
            f"{normal_val + i * 2}.0" for i in range(3)
        ] + [
            f"{tumor_val + i * 3}.0" for i in range(3)
        ]
        matrix_lines.append(f"GENE_{g:03d}," + ",".join(row_vals))
    raw_bytes = ("\n".join(matrix_lines) + "\n").encode("utf-8")
    matrix_path = tmp_path / "GSE99999_counts.csv"
    matrix_path.write_bytes(raw_bytes)

    source_id, candidate_id, import_id = uuid4(), uuid4(), uuid4()
    candidate = GeoCandidate(
        id=candidate_id, source_id=source_id, accession="GSE99999", file_name=matrix_path.name,
        url="https://ftp.ncbi.nlm.nih.gov/geo/series/GSE99nnn/GSE99999/suppl/" + matrix_path.name,
        data_kind=DataKind.RAW_COUNTS, compression=Compression.NONE, size_bytes=len(raw_bytes),
        evidence=("Raw counts",),
    )
    samples = tuple(
        GeoSample(
            accession=gsm,
            title=f"Lung_{'Normal' if idx < 3 else 'Tumor'}_rep{idx + 1}",
            characteristics=(
                GeoField(
                    name="tissue",
                    value="Normal lung" if idx < 3 else "Lung adenocarcinoma Tumor",
                    origin="sample",
                ),
            ),
        )
        for idx, gsm in enumerate(gsms)
    )
    geo_source = GeoSource(
        id=source_id, accession="GSE99999", title="Lung tumor vs normal",
        organisms=("Homo sapiens",), platforms=("GPL24676",),
        candidates=(candidate,), samples=samples, retrieved_at=datetime.now(UTC),
    )

    class FakeGeo:
        def verified_download(self, chat, src, imp):
            return GeoDownloadEvidence(
                id=import_id, source=geo_source, candidate=candidate,
                sha256=sha256(raw_bytes).hexdigest(), path=matrix_path,
            )

    deps.workbench.set_geo_source(chat_id, source_id)
    deps.research.bind_geo(
        FakeGeo(),
        lambda c: source_id if c == chat_id else None,
        lambda _binding: True,
    )
    draft = deps.research.propose_from_geo(
        chat_id,
        BulkPlan(kind="edger", factor="condition", numerator="Tumor", denominator="Normal"),
        turn=uuid4(), revision=1, user_message=uuid4(),
        goal="Compare Tumor vs Normal", rationale="Auto-align GSM metadata and filter STAR rows",
        source_id=source_id, files={"counts": import_id}, active=lambda: True,
    )
    state, outputs = finish(client, root, draft.model_dump(mode="json"))
    assert state["summary"]["input_genes"] == 34
    assert len(state["summary"]["top_up"]) >= 3
    assert len(state["summary"]["top_down"]) >= 3
    assert state["summary"]["top_up"][0]["feature_id"].startswith("GENE_")
    assert "Top Differentially Expressed Features" in outputs["report.html"].text


def test_ensembl_gene_ids_are_annotated_with_symbols_in_tables_summary_and_report(workbench):
    client, root, _ = workbench
    samples = ["C1", "C2", "C3", "T1", "T2", "T3"]
    ensembl_genes = [
        "ENSG00000141510.15",  # TP53
        "ENSG00000146648.9",   # EGFR
        "ENSG00000133703",     # KRAS
        "ENSG00000000003",     # TSPAN6
        "ENSG00000012048.12",  # BRCA1
        "ENSG00000136997",     # MYC
    ] + [f"ENSG0000099{i:04d}" for i in range(1, 25)]

    counts_lines = ["feature_id," + ",".join(samples)]
    for idx, gid in enumerate(ensembl_genes):
        if idx < 3:
            vals = [str(20 + idx * 3 + i * 2) for i in range(3)] + [
                str(240 + idx * 10 + i * 5) for i in range(3)
            ]
        elif idx < 6:
            vals = [str(230 + idx * 8 + i * 5) for i in range(3)] + [
                str(18 + idx * 2 + i * 2) for i in range(3)
            ]
        else:
            base = 60 + (idx * 11) % 70
            vals = [str(base + ((idx * 3 + i * 7) % 19)) for i in range(6)]
        counts_lines.append(f"{gid}," + ",".join(vals))
    meta = "sample_id,condition\n" + "\n".join(
        f"{s},{'Control' if s.startswith('C') else 'Tumor'}" for s in samples
    )
    state, outputs = submit(
        client,
        root,
        {"kind": "edger", "factor": "condition", "numerator": "Tumor", "denominator": "Control"},
        {
            "counts": ("counts.csv", "\n".join(counts_lines).encode("utf-8")),
            "metadata": ("metadata.csv", meta.encode("utf-8")),
        },
    )
    up_symbols = {item.get("gene_symbol") for item in state["summary"]["top_up"]}
    down_symbols = {item.get("gene_symbol") for item in state["summary"]["top_down"]}
    assert {"TP53", "EGFR", "KRAS"} <= up_symbols
    assert {"TSPAN6", "BRCA1", "MYC"} <= down_symbols
    diff_rows = list(csv.DictReader(outputs["differential.csv"].text.splitlines()))
    tp53_row = next(r for r in diff_rows if r["feature_id"] == "ENSG00000141510.15")
    assert tp53_row["gene_symbol"] == "TP53"
    assert "TP53" in outputs["report.html"].text
    assert "EGFR" in outputs["report.html"].text


def test_scrna_automatic_canonical_cell_type_annotation_and_report_table(workbench):
    client, root, _ = workbench
    imported = client.post(
        f"{root}/public/import",
        json={"source_id": "10x-pbmc-3k-reference", "plan": {"kind": "scrna", "min_genes": 20}},
    )
    assert imported.status_code == 201, imported.text
    state, outputs = finish(client, root, imported.json())
    annotations = state["summary"].get("cluster_annotations")
    assert isinstance(annotations, list) and len(annotations) >= 2
    predicted_types = {item["predicted_cell_type"] for item in annotations}
    assert {"T cell", "B cell"} <= predicted_types
    assert sum(int(item["cell_count"]) for item in annotations) == 64
    report_text = outputs["report.html"].text
    assert "Single-Cell Cluster Annotations" in report_text
    assert "T cell" in report_text
    assert "B cell" in report_text
    assert "CD3D" in report_text
    assert "MS4A1" in report_text


def test_builtin_pathway_ora_automatically_enriches_differential_results_and_report(workbench):
    client, root, _ = workbench
    samples = ["C1", "C2", "C3", "T1", "T2", "T3"]
    up_genes = ["EGFR", "KRAS", "BRAF", "MYC", "ERBB2"]
    down_genes = ["BRCA1", "BRCA2", "RAD51", "ATM", "CHEK2"]
    bg_genes = [f"GENE_BG_{i:03d}" for i in range(1, 41)]
    all_genes = up_genes + down_genes + bg_genes

    counts_lines = ["feature_id," + ",".join(samples)]
    for idx, gid in enumerate(all_genes):
        if gid in up_genes:
            vals = [str(22 + idx * 2 + i * 2) for i in range(3)] + [
                str(260 + idx * 12 + i * 6) for i in range(3)
            ]
        elif gid in down_genes:
            vals = [str(250 + idx * 8 + i * 5) for i in range(3)] + [
                str(20 + idx + i * 2) for i in range(3)
            ]
        else:
            base = 70 + (idx * 13) % 60
            vals = [str(base + ((idx * 5 + i * 7) % 17)) for i in range(6)]
        counts_lines.append(f"{gid}," + ",".join(vals))
    meta = "sample_id,condition\n" + "\n".join(
        f"{s},{'Control' if s.startswith('C') else 'Tumor'}" for s in samples
    )
    state, outputs = submit(
        client,
        root,
        {"kind": "edger", "factor": "condition", "numerator": "Tumor", "denominator": "Control"},
        {
            "counts": ("counts.csv", "\n".join(counts_lines).encode("utf-8")),
            "metadata": ("metadata.csv", meta.encode("utf-8")),
        },
    )
    top_pathways = state["summary"].get("top_pathways")
    assert isinstance(top_pathways, list) and len(top_pathways) >= 2
    by_name = {(item["pathway"], item["direction"]): item for item in top_pathways}
    assert ("KEGG_EGFR_RAS_MAPK_SIGNALING", "up") in by_name
    assert ("HALLMARK_DNA_REPAIR_HOMOLOGOUS_RECOMBINATION", "down") in by_name
    assert by_name[("KEGG_EGFR_RAS_MAPK_SIGNALING", "up")]["overlap"] >= 4
    report_html = outputs["report.html"].text
    assert "Enriched Biological Pathways (ORA)" in report_html
    assert "KEGG_EGFR_RAS_MAPK_SIGNALING" in report_html
    assert "HALLMARK_DNA_REPAIR_HOMOLOGOUS_RECOMBINATION" in report_html


def test_pca_qc_diagnostics_detects_outlier_sample_unmodeled_batch_and_renders_report(workbench):
    client, root, _ = workbench
    samples = ["C1", "C2", "C3", "T1", "T2", "T3_outlier"]
    counts_lines = ["feature_id," + ",".join(samples)]
    for idx in range(1, 41):
        if idx <= 20:
            # Strongly upregulated in T1, T2, but T3_outlier behaves like Control
            c_vals = [25 + (idx + i) % 5 for i in range(3)]
            t_vals = [280 + idx * 4, 290 + idx * 4, 26 + idx % 5]
        else:
            # Strongly downregulated in T1, T2, but T3_outlier behaves like Control
            c_vals = [240 + idx * 3 + i * 2 for i in range(3)]
            t_vals = [22 + idx % 5, 24 + idx % 5, 238 + idx * 3]
        counts_lines.append(f"GENE_{idx:03d}," + ",".join(str(v) for v in c_vals + t_vals))
    meta = (
        "sample_id,condition,batch\n"
        "C1,Control,B1\nC2,Control,B1\nC3,Control,B2\n"
        "T1,Tumor,B1\nT2,Tumor,B2\nT3_outlier,Tumor,B2\n"
    )
    state, outputs = submit(
        client,
        root,
        {"kind": "edger", "factor": "condition", "numerator": "Tumor", "denominator": "Control"},
        {
            "counts": ("counts.csv", "\n".join(counts_lines).encode("utf-8")),
            "metadata": ("metadata.csv", meta.encode("utf-8")),
        },
    )
    qc_diag = state["summary"].get("qc_diagnostics")
    assert isinstance(qc_diag, dict)
    assert "T3_outlier" in qc_diag["outlier_samples"]
    assert qc_diag["unmodeled_covariates"] == ["batch"]
    assert any("T3_outlier" in rec for rec in qc_diag["recommendations"])
    report_html = outputs["report.html"].text
    assert "Quality Control &amp; PCA Diagnostics" in report_html
    assert "T3_outlier" in report_html
