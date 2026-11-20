"""Approval and artifact contract for the directly runnable workbench analyses."""

import json
import time
from hashlib import sha256
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings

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
