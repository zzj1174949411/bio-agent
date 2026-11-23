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
from pathlib import Path
from threading import RLock
from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, model_validator

from bioagent.domain.progress import TaskProgress
from bioagent.execution.job_runner import LocalJobRunner
from bioagent.execution.r_runner import RExecutionCancelledError, RRunner, RRunnerError
from bioagent.services.research_paper_report import (
    DATA_ARTIFACTS,
    VIEW_SCRIPT,
    paper_report,
    publish_paper,
)
from bioagent.services.research_papers import PaperInputError, prepare_paper_inputs, read_paper
from bioagent.services.research_progress import load_progress, record_progress, research_steps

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


class ResearchError(ValueError):
    def __init__(self, code: str, status: int = 422) -> None:
        self.code = code
        self.status = status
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
State = Literal["AWAITING_APPROVAL", "QUEUED", "RUNNING", "COMPLETED", "FAILED", "INTERRUPTED"]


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


class ResearchRun(_Model):
    id: UUID
    chat: UUID
    plan: ResearchPlan
    input_hashes: dict[str, Digest]
    script_sha256: Digest
    digest: Digest
    source: ResearchSource | None = None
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


def expected_uploads(plan: ResearchPlan) -> tuple[set[str], set[str]]:
    if isinstance(plan, BulkPlan):
        return {"counts", "metadata"}, {"gene_sets"}
    if isinstance(plan, BatchPlan):
        return {"counts", "metadata"}, set()
    if isinstance(plan, CellPlan):
        return {"matrix", "features", "barcodes"}, {"gene_sets"}
    if isinstance(plan, SpatialPlan):
        return {"matrix", "features", "barcodes", "positions"}, set()
    if isinstance(plan, ProteomicsPlan):
        return {"abundance", "metadata"}, set()
    if isinstance(plan, GenomePlan):
        return {"vcf"}, set()
    if isinstance(plan, PaperPlan):
        return {
            "counts", "metadata", "paper_annotations", "paper_reference", "paper_gene_sets",
        }, set()
    return {"statistics", "gene_sets"}, set()


def _digest(
    plan: ResearchPlan, hashes: Mapping[str, str], script_sha256: str,
    source: ResearchSource | None = None,
) -> str:
    payload = {"plan": plan.model_dump(mode="json"), "inputs": hashes, "script": script_sha256}
    if source is not None:
        payload["source"] = source.model_dump(mode="json")
    return sha256(json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    ).encode()).hexdigest()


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
    return (
        '<!DOCTYPE html><html lang="en"><meta charset="utf-8">'
        f"<title>{method}</title><body><h1>{method}</h1>"
        f"{paragraphs}<table>{rows}</table>{''.join(images)}</body></html>"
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
        self._recover()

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
        *, source: ResearchSource | None = None,
    ) -> ResearchRun:
        required, optional = expected_uploads(plan)
        if not required <= uploads.keys() or not uploads.keys() <= required | optional:
            raise ResearchError("RESEARCH_UPLOADS_INVALID")
        if not all(uploads.values()) or sum(map(len, uploads.values())) > UPLOAD_BYTES:
            raise ResearchError("RESEARCH_UPLOAD_SIZE", 413)
        script_sha256 = self._fingerprint(plan)
        identity = uuid4()
        directory = self._directory(chat, identity)
        directory.mkdir(parents=True)
        hashes = {}
        for name, content in uploads.items():
            (directory / FILES[name]).write_bytes(content)
            hashes[name] = sha256(content).hexdigest()
        run = ResearchRun(
            id=identity, chat=chat, plan=plan, input_hashes=hashes,
            script_sha256=script_sha256, digest=_digest(plan, hashes, script_sha256, source),
            source=source,
            created_at=datetime.now(UTC),
        )
        self._write(run)
        return run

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
            or run.digest != _digest(run.plan, run.input_hashes, run.script_sha256, run.source)
        ):
            raise ResearchError("RESEARCH_INPUT_CHANGED", 409)
        for name, expected in run.input_hashes.items():
            path = directory / FILES[name]
            if not path.is_file() or path.is_symlink() or _file_hash(path) != expected:
                raise ResearchError("RESEARCH_INPUT_CHANGED", 409)

    def approve(self, chat: UUID, identity: UUID, digest: str) -> ResearchRun:
        with self._lock:
            run = self.read(chat, identity)
            if digest != run.digest or run.status != "AWAITING_APPROVAL":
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
