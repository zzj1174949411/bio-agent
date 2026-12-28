"""FastAPI routes for deterministic AIDD molecular QC, Tanimoto AD, and PAINS auditing."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from bioagent.tools.aidd_eval import (
    MAX_EVAL_FILE_BYTES,
    AiddEvalError,
    audit_md_mmpbsa,
    audit_md_mmpbsa_demo,
    run_aidd_split_eval,
    run_aidd_split_eval_demo,
)
from bioagent.tools.aidd_qc import (
    DEMO_ABL1_CANDIDATES_CSV,
    DEMO_ABL1_TRAINING_CSV,
    MAX_FILE_BYTES,
    AiddAuditError,
    load_training_index_from_csv_text,
    render_molecule_svg,
    run_aidd_audit,
)
from bioagent.tools.structure_3d import (
    MAX_PDB_BYTES,
    Structure3DError,
    load_demo_1iep_pocket,
    parse_pdb_pocket,
)

router = APIRouter(prefix="/api/v1/control-center/aidd", tags=["aidd"])

_RUN_ID_RE = re.compile(r"^[0-9a-f-]{8,64}$")
_MAX_INLINE_SMILES_LINES = 1000
_ALLOWED_ARTIFACTS = frozenset({
    "aidd_audit_results.csv",
    "aidd_audit_summary.json",
    "aidd_audit_report.md",
    "aidd_split_eval_summary.json",
    "aidd_split_eval_report.md",
    "aidd_md_audit_summary.json",
    "aidd_md_audit_report.md",
    "pocket_3d.json",
    "manifest.json",
})


class InlineSmilesRequest(BaseModel):
    smiles_text: str = Field(..., min_length=1, max_length=250_000)
    use_demo_training: bool = True
    label: str = "在线 SMILES 审计"
    in_domain: float = 0.40
    borderline: float = 0.30
    max_redock_rmsd: float = 2.0
    max_arch_disagreement: float = 0.40
    conversation_id: str | None = None


def _clean_conversation_id(raw: str | None) -> str | None:
    if not raw or not raw.strip():
        return None
    try:
        return str(UUID(raw.strip()))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_CONVERSATION_ID"}) from exc


def _write_run_meta(
    directory: Path,
    *,
    run_id: str,
    label: str,
    kind: str,
    conversation_id: str | None = None,
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    meta: dict[str, Any] = {
        "run_id": run_id,
        "label": label,
        "kind": kind,
        "created_at": datetime.now(UTC).isoformat(),
    }
    if conversation_id:
        meta["conversation_id"] = conversation_id
    (directory / "run_meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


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
def run_aidd_demo(
    request: Request,
    conversation_id: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    clean_chat = _clean_conversation_id(conversation_id)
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
    _write_run_meta(
        directory,
        run_id=run_id,
        label=label,
        kind="aidd_molecule_audit",
        conversation_id=clean_chat,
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
    conversation_id: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    clean_chat = _clean_conversation_id(conversation_id)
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
    cand_ext = ".sdf" if (candidates.filename or "").lower().endswith(".sdf") else ".csv"
    cand_path = inputs_dir / f"candidates{cand_ext}"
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
    _write_run_meta(
        directory,
        run_id=run_id,
        label=clean_label,
        kind="aidd_molecule_audit",
        conversation_id=clean_chat,
    )
    return {**summary, "run_id": run_id, "label": clean_label}


@router.post("/smiles", status_code=201)
def run_aidd_inline_smiles(
    request: Request,
    payload: InlineSmilesRequest,
) -> dict[str, Any]:
    if (
        not (0.0 < payload.borderline <= payload.in_domain <= 1.0)
        or payload.max_redock_rmsd <= 0
        or payload.max_arch_disagreement <= 0
    ):
        raise HTTPException(status_code=422, detail={"code": "AIDD_THRESHOLDS_INVALID"})

    raw_lines = [line.strip() for line in payload.smiles_text.splitlines() if line.strip()]
    if not raw_lines or len(raw_lines) > _MAX_INLINE_SMILES_LINES:
        raise HTTPException(status_code=422, detail={"code": "AIDD_SMILES_BATCH_INVALID"})

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["molecule_id", "smiles"])
    for idx, line in enumerate(raw_lines, start=1):
        if "," in line:
            parts = [p.strip() for p in line.split(",", 1)]
            if (
                idx == 1
                and parts[0].lower() in {"molecule_id", "id"}
                and parts[1].lower() == "smiles"
            ):
                continue
            mid, smi = (parts[0] or f"MOL_{idx}"), parts[1]
        elif "\t" in line:
            parts = [p.strip() for p in line.split("\t", 1)]
            mid, smi = (parts[0] or f"MOL_{idx}"), parts[1]
        else:
            mid, smi = f"MOL_{idx}", line
        writer.writerow([mid, smi])

    root = _aidd_root(request)
    run_id = str(uuid4())
    directory = root / run_id
    inputs_dir = directory / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    cand_path = inputs_dir / "candidates.csv"
    cand_path.write_text(buf.getvalue(), encoding="utf-8")

    training_index = (
        load_training_index_from_csv_text(DEMO_ABL1_TRAINING_CSV)
        if payload.use_demo_training
        else None
    )
    try:
        summary = run_aidd_audit(
            cand_path,
            training_index=training_index,
            output_dir=directory,
            in_domain_threshold=payload.in_domain,
            borderline_threshold=payload.borderline,
            max_redock_rmsd=payload.max_redock_rmsd,
            max_arch_disagreement=payload.max_arch_disagreement,
        )
    except AiddAuditError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc

    clean_label = (payload.label.strip() or "在线 SMILES 审计")[:120]
    _write_run_meta(
        directory,
        run_id=run_id,
        label=clean_label,
        kind="aidd_molecule_audit",
        conversation_id=_clean_conversation_id(payload.conversation_id),
    )
    return {**summary, "run_id": run_id, "label": clean_label}


@router.post("/eval-demo")
def run_aidd_eval_demo_route(
    request: Request,
    conversation_id: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """Return verified ABL1_OpenCADD Layer 1 split evaluation & persist SHA-256 artifacts."""
    clean_chat = _clean_conversation_id(conversation_id)
    run_id = str(uuid4())
    directory = _aidd_root(request) / run_id
    report = run_aidd_split_eval_demo(output_dir=directory)
    _write_run_meta(
        directory,
        run_id=run_id,
        label="ABL1 模型划分评测与架构反转归因（示例）",
        kind="aidd_split_eval",
        conversation_id=clean_chat,
    )
    return {**report, "run_id": run_id}


@router.post("/eval-splits", status_code=201)
async def run_aidd_eval_upload_route(
    request: Request,
    oof_predictions: Annotated[UploadFile, File()],
    ad_threshold: Annotated[float, Form()] = 0.30,
    min_group_size: Annotated[int, Form()] = 10,
    conversation_id: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    clean_chat = _clean_conversation_id(conversation_id)
    raw = await oof_predictions.read(MAX_EVAL_FILE_BYTES + 1)
    if not raw or len(raw) > MAX_EVAL_FILE_BYTES:
        raise HTTPException(status_code=413, detail={"code": "AIDD_EVAL_FILE_TOO_LARGE"})
    run_id = str(uuid4())
    directory = _aidd_root(request) / run_id
    inputs_dir = directory / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    oof_path = inputs_dir / "oof_predictions.csv"
    oof_path.write_bytes(raw)
    try:
        report = run_aidd_split_eval(
            oof_path,
            output_dir=directory,
            ad_threshold=ad_threshold,
            min_group_size=min_group_size,
        )
    except AiddEvalError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc
    _write_run_meta(
        directory,
        run_id=run_id,
        label="自定义 OOF 模型划分与偏移归因",
        kind="aidd_split_eval",
        conversation_id=clean_chat,
    )
    return {**report, "run_id": run_id}


@router.post("/md-demo")
def run_aidd_md_demo_route(
    request: Request,
    conversation_id: Annotated[str | None, Query()] = None,
) -> dict[str, Any]:
    """Return verified ABL1_OpenCADD Layer 3 3.2 ns MD audit & persist SHA-256 artifacts."""
    clean_chat = _clean_conversation_id(conversation_id)
    run_id = str(uuid4())
    directory = _aidd_root(request) / run_id
    report = audit_md_mmpbsa_demo(output_dir=directory)
    _write_run_meta(
        directory,
        run_id=run_id,
        label="ABL1 3.2 ns MD 稳定性与 MM-GBSA 物理审计（示例）",
        kind="aidd_md_audit",
        conversation_id=clean_chat,
    )
    return {**report, "run_id": run_id}


@router.post("/md-audit", status_code=201)
async def run_aidd_md_upload_route(
    request: Request,
    md_summary: Annotated[UploadFile, File()],
    max_ligand_rmsd: Annotated[float, Form()] = 2.0,
    min_persistent_hbonds: Annotated[int, Form()] = 2,
    max_net_polar_kcal: Annotated[float, Form()] = 18.0,
    conversation_id: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    clean_chat = _clean_conversation_id(conversation_id)
    raw = await md_summary.read(MAX_EVAL_FILE_BYTES + 1)
    if not raw or len(raw) > MAX_EVAL_FILE_BYTES:
        raise HTTPException(status_code=413, detail={"code": "AIDD_EVAL_FILE_TOO_LARGE"})
    run_id = str(uuid4())
    directory = _aidd_root(request) / run_id
    inputs_dir = directory / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    md_path = inputs_dir / "md_summary.csv"
    md_path.write_bytes(raw)
    try:
        report = audit_md_mmpbsa(
            md_path,
            output_dir=directory,
            max_ligand_rmsd=max_ligand_rmsd,
            min_persistent_hbonds=min_persistent_hbonds,
            max_net_polar_kcal=max_net_polar_kcal,
        )
    except AiddEvalError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc
    _write_run_meta(
        directory,
        run_id=run_id,
        label="自定义 MD / MM-GBSA 物理审计",
        kind="aidd_md_audit",
        conversation_id=clean_chat,
    )
    return {**report, "run_id": run_id}


@router.post("/pocket-run", status_code=201)
async def run_aidd_pocket_persisted(
    request: Request,
    conversation_id: Annotated[str | None, Query()] = None,
    pdb_file: Annotated[UploadFile | None, File()] = None,
    cutoff_angstrom: Annotated[float, Form()] = 5.0,
    hbond_cutoff: Annotated[float, Form()] = 3.5,
) -> dict[str, Any]:
    """Persist a deterministic 3D binding pocket analysis (1IEP demo or uploaded PDB)."""
    clean_chat = _clean_conversation_id(conversation_id)
    if pdb_file is not None:
        raw = await pdb_file.read(MAX_PDB_BYTES + 1)
        if not raw or len(raw) > MAX_PDB_BYTES:
            raise HTTPException(status_code=413, detail={"code": "AIDD_PDB_TOO_LARGE"})
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail={"code": "AIDD_PDB_DECODE_ERROR"}) from exc
        name = (pdb_file.filename or "CUSTOM.pdb").rsplit(".", 1)[0][:32]
        try:
            pocket = parse_pdb_pocket(
                text,
                pdb_id=name.upper(),
                title=f"Uploaded Complex · {name}",
                provenance="User-uploaded PDB coordinates parsed deterministically",
                cutoff_angstrom=cutoff_angstrom,
                hbond_cutoff=hbond_cutoff,
            )
        except Structure3DError as exc:
            raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc
        label = f"3D 蛋白-配体结合口袋解析 ({name.upper()})"
    else:
        try:
            pocket = load_demo_1iep_pocket()
        except Structure3DError as exc:
            raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc
        label = "1IEP (ABL1 + Imatinib) 3D 结合口袋与氢键解析"

    run_id = str(uuid4())
    directory = _aidd_root(request) / run_id
    directory.mkdir(parents=True, exist_ok=True)
    pocket_bytes = json.dumps(pocket, ensure_ascii=False, indent=2).encode("utf-8")
    (directory / "pocket_3d.json").write_bytes(pocket_bytes)
    pocket_sha = hashlib.sha256(pocket_bytes).hexdigest()
    manifest = {
        "run_id": run_id,
        "kind": "aidd_pocket_parse",
        "artifacts": {"pocket_3d.json": pocket_sha},
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _write_run_meta(
        directory,
        run_id=run_id,
        label=label,
        kind="aidd_pocket_parse",
        conversation_id=clean_chat,
    )
    return {**pocket, "run_id": run_id, "label": label}


@router.get("/depict")
def depict_smiles_svg(
    smiles: Annotated[str, Query(min_length=1, max_length=1024)],
    width: Annotated[int, Query(ge=120, le=1200)] = 320,
    height: Annotated[int, Query(ge=100, le=1000)] = 210,
) -> Response:
    try:
        svg = render_molecule_svg(smiles, width=width, height=height)
    except AiddAuditError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc
    return Response(
        content=svg,
        media_type="image/svg+xml; charset=utf-8",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/pocket-demo")
def get_demo_1iep_pocket() -> dict[str, Any]:
    try:
        return load_demo_1iep_pocket()
    except Structure3DError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc


@router.post("/pocket-parse")
async def parse_uploaded_pdb_pocket(
    pdb_file: Annotated[UploadFile, File()],
    cutoff_angstrom: Annotated[float, Form()] = 5.0,
    hbond_cutoff: Annotated[float, Form()] = 3.5,
) -> dict[str, Any]:
    raw = await pdb_file.read(MAX_PDB_BYTES + 1)
    if not raw or len(raw) > MAX_PDB_BYTES:
        raise HTTPException(status_code=413, detail={"code": "AIDD_PDB_TOO_LARGE"})
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail={"code": "AIDD_PDB_DECODE_ERROR"}) from exc
    name = (pdb_file.filename or "CUSTOM.pdb").rsplit(".", 1)[0][:32]
    try:
        return parse_pdb_pocket(
            text,
            pdb_id=name.upper(),
            title=f"Uploaded Complex · {name}",
            provenance="User-uploaded PDB coordinates parsed deterministically",
            cutoff_angstrom=cutoff_angstrom,
            hbond_cutoff=hbond_cutoff,
        )
    except Structure3DError as exc:
        raise HTTPException(status_code=422, detail={"code": str(exc)}) from exc
