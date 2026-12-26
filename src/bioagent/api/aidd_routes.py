"""FastAPI routes for deterministic AIDD molecular QC, Tanimoto AD, and PAINS auditing."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from bioagent.tools.aidd_eval import (
    audit_md_mmpbsa_demo,
    run_aidd_split_eval_demo,
)
from bioagent.tools.aidd_qc import (
    DEMO_ABL1_CANDIDATES_CSV,
    DEMO_ABL1_TRAINING_CSV,
    MAX_FILE_BYTES,
    AiddAuditError,
    run_aidd_audit,
)

router = APIRouter(prefix="/api/v1/control-center/aidd", tags=["aidd"])

_RUN_ID_RE = re.compile(r"^[0-9a-f-]{8,64}$")
_ALLOWED_ARTIFACTS = frozenset({
    "aidd_audit_results.csv",
    "aidd_audit_summary.json",
    "aidd_audit_report.md",
    "manifest.json",
})


def _aidd_root(request: Request) -> Path:
    root = (Path(request.app.state.dependencies.settings.data_dir) / "aidd_audit").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _run_dir(root: Path, run_id: str) -> Path:
    if not _RUN_ID_RE.fullmatch(run_id):
        raise HTTPException(status_code=404, detail={"code": "AIDD_RUN_NOT_FOUND"})
    target = (root / run_id).resolve()
    if not target.is_relative_to(root) or not target.is_dir():
        raise HTTPException(status_code=404, detail={"code": "AIDD_RUN_NOT_FOUND"})
    return target


def _load_run_payload(directory: Path) -> dict[str, Any]:
    summary_path = directory / "aidd_audit_summary.json"
    if not summary_path.is_file():
        raise HTTPException(status_code=404, detail={"code": "AIDD_RUN_NOT_FOUND"})
    summary = dict(json.loads(summary_path.read_text(encoding="utf-8")))
    meta_path = directory / "run_meta.json"
    meta: dict[str, Any] = (
        dict(json.loads(meta_path.read_text(encoding="utf-8"))) if meta_path.is_file() else {}
    )
    summary["run_id"] = str(meta.get("run_id") or directory.name)
    summary["label"] = str(meta.get("label") or directory.name)
    return summary


@router.get("/runs")
def list_aidd_runs(request: Request) -> dict[str, Any]:
    root = _aidd_root(request)
    items: list[dict[str, Any]] = []
    for summary_path in root.glob("*/aidd_audit_summary.json"):
        directory = summary_path.parent
        if not _RUN_ID_RE.fullmatch(directory.name):
            continue
        try:
            payload = _load_run_payload(directory)
        except (OSError, ValueError, HTTPException):
            continue
        items.append({
            "run_id": payload["run_id"],
            "label": payload["label"],
            "generated_at": payload.get("generated_at"),
            "chemistry_backend": payload.get("chemistry_backend"),
            "counts": payload.get("counts"),
        })
    items.sort(key=lambda item: str(item.get("generated_at") or ""), reverse=True)
    return {"items": items[:50]}


@router.get("/runs/{run_id}")
def get_aidd_run(request: Request, run_id: str) -> dict[str, Any]:
    directory = _run_dir(_aidd_root(request), run_id)
    return _load_run_payload(directory)


@router.get("/runs/{run_id}/artifacts/{name}")
def download_aidd_artifact(request: Request, run_id: str, name: str) -> FileResponse:
    if name not in _ALLOWED_ARTIFACTS:
        raise HTTPException(status_code=404, detail={"code": "AIDD_ARTIFACT_NOT_FOUND"})
    directory = _run_dir(_aidd_root(request), run_id)
    artifact = (directory / name).resolve()
    if not artifact.is_relative_to(directory) or not artifact.is_file() or artifact.is_symlink():
        raise HTTPException(status_code=404, detail={"code": "AIDD_ARTIFACT_NOT_FOUND"})
    media_type = (
        "application/json"
        if name.endswith(".json")
        else "text/csv; charset=utf-8"
        if name.endswith(".csv")
        else "text/markdown; charset=utf-8"
    )
    return FileResponse(artifact, media_type=media_type, filename=name)


@router.post("/demo", status_code=201)
def run_aidd_demo(request: Request) -> dict[str, Any]:
    root = _aidd_root(request)
    run_id = str(uuid4())
    directory = root / run_id
    inputs_dir = directory / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    candidates_path = inputs_dir / "abl1_demo_candidates.csv"
    training_path = inputs_dir / "abl1_demo_training.csv"
    candidates_path.write_text(DEMO_ABL1_CANDIDATES_CSV, encoding="utf-8")
    training_path.write_text(DEMO_ABL1_TRAINING_CSV, encoding="utf-8")

    summary = run_aidd_audit(
        candidates_path,
        training_path=training_path,
        output_dir=directory,
    )
    label = "ABL1 激酶候选库示例审计（10 分子含泄漏/域外/PAINS 陷阱）"
    (directory / "run_meta.json").write_text(
        json.dumps({"run_id": run_id, "label": label}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {**summary, "run_id": run_id, "label": label}


@router.post("/audit", status_code=201)
async def run_aidd_upload(
    request: Request,
    candidates: Annotated[UploadFile, File()],
    training: Annotated[UploadFile | None, File()] = None,
    label: Annotated[str, Form()] = "自定义分子库审计",
    in_domain: Annotated[float, Form()] = 0.40,
    borderline: Annotated[float, Form()] = 0.30,
    max_redock_rmsd: Annotated[float, Form()] = 2.0,
) -> dict[str, Any]:
    if not (0.0 < borderline <= in_domain <= 1.0) or max_redock_rmsd <= 0:
        raise HTTPException(status_code=422, detail={"code": "AIDD_THRESHOLDS_INVALID"})
    cand_bytes = await candidates.read(MAX_FILE_BYTES + 1)
    if not cand_bytes or len(cand_bytes) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail={"code": "AIDD_INPUT_TOO_LARGE"})

    train_bytes: bytes | None = None
    if training is not None:
        raw_train = await training.read(MAX_FILE_BYTES + 1)
        if len(raw_train) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail={"code": "AIDD_INPUT_TOO_LARGE"})
        if raw_train:
            train_bytes = raw_train

    root = _aidd_root(request)
    run_id = str(uuid4())
    directory = root / run_id
    inputs_dir = directory / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    cand_path = inputs_dir / "candidates.csv"
    cand_path.write_bytes(cand_bytes)
    train_path: Path | None = None
    if train_bytes is not None:
        train_path = inputs_dir / "training.csv"
        train_path.write_bytes(train_bytes)

    try:
        summary = run_aidd_audit(
            cand_path,
            training_path=train_path,
            output_dir=directory,
            in_domain_threshold=in_domain,
            borderline_threshold=borderline,
            max_redock_rmsd=max_redock_rmsd,
        )
    except AiddAuditError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc

    clean_label = (label.strip() or "自定义分子库审计")[:120]
    (directory / "run_meta.json").write_text(
        json.dumps({"run_id": run_id, "label": clean_label}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {**summary, "run_id": run_id, "label": clean_label}


@router.post("/eval-demo")
def run_aidd_eval_demo_route() -> dict[str, Any]:
    """Return verified ABL1_OpenCADD Layer 1 split evaluation & Source-Split attribution."""
    return run_aidd_split_eval_demo()


@router.post("/md-demo")
def run_aidd_md_demo_route() -> dict[str, Any]:
    """Return verified ABL1_OpenCADD Layer 3 3.2 ns Amber 18 MD & MM-GBSA physical audit."""
    return audit_md_mmpbsa_demo()
