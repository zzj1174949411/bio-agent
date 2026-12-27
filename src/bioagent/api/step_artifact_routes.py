"""Unified conversation step-artifact aggregation and deterministic Agent audit context."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from bioagent.api.dependencies import get_dependencies

router = APIRouter(prefix="/api/v1/workbench/conversations", tags=["step-artifacts"])

_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_RUN_ID_RE = re.compile(r"^[0-9a-f-]{8,64}$")

_LABELS: dict[str, str] = {
    "aidd_audit_results.csv": "分子筛选结果表 (2D 结构)",
    "aidd_audit_summary.json": "分子审计结构化摘要",
    "aidd_audit_report.md": "分子审计 Markdown 报告",
    "aidd_split_eval_summary.json": "划分评测与偏移归因摘要",
    "aidd_split_eval_report.md": "划分评测报告",
    "aidd_md_audit_summary.json": "MD / MM-GBSA 物理审计摘要",
    "aidd_md_audit_report.md": "MD 物理审计报告",
    "pocket_3d.json": "3D 蛋白-配体结合口袋结构",
    "manifest.json": "SHA-256 溯源清单",
    "report.html": "多组学分析报告 (HTML)",
    "differential.csv": "差异表达统计表",
    "volcano.png": "火山图",
    "umap.png": "单细胞 UMAP 聚类图",
    "markers.csv": "亚群 Marker 基因表",
    "pathways.png": "通路富集图",
}


class ArtifactRef(BaseModel):
    source_kind: Literal["aidd", "research"]
    run_id: str = Field(..., min_length=8, max_length=64)
    filename: str = Field(..., min_length=1, max_length=128)


class AuditContextRequest(BaseModel):
    items: list[ArtifactRef] = Field(..., min_length=1, max_length=5)


def _preview_kind(name: str) -> str:
    if name == "aidd_audit_results.csv":
        return "aidd_molecules_2d"
    if name == "pocket_3d.json":
        return "pocket_3d"
    if name == "aidd_split_eval_summary.json":
        return "aidd_split_chart"
    if name == "aidd_md_audit_summary.json":
        return "aidd_md_chart"
    if name.endswith((".csv", ".tsv")):
        return "table"
    if name.endswith((".png", ".jpg", ".jpeg", ".svg")):
        return "image"
    if name.endswith(".html"):
        return "html"
    if name.endswith(".md"):
        return "markdown"
    if name.endswith(".json"):
        return "json"
    return "file"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_manifest_hashes(directory: Path) -> dict[str, str]:
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        arts = data.get("artifacts")
        if isinstance(arts, dict):
            return {str(k): str(v) for k, v in arts.items()}
    except (OSError, ValueError):
        pass
    return {}


def _aidd_steps_for_conversation(data_dir: Path, chat_id: str) -> list[dict[str, Any]]:
    root = (data_dir / "aidd_audit").resolve()
    if not root.is_dir():
        return []
    steps: list[dict[str, Any]] = []
    for meta_path in root.glob("*/run_meta.json"):
        directory = meta_path.parent
        if not _RUN_ID_RE.fullmatch(directory.name):
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if str(meta.get("conversation_id") or "") != chat_id:
            continue
        run_id = str(meta.get("run_id") or directory.name)
        hashes = _load_manifest_hashes(directory)
        artifacts: list[dict[str, Any]] = []
        for entry in sorted(directory.iterdir()):
            if not entry.is_file() or entry.name == "run_meta.json":
                continue
            digest = hashes.get(entry.name) or _sha256_file(entry)
            artifacts.append(
                {
                    "name": entry.name,
                    "label": _LABELS.get(entry.name, entry.name),
                    "sha256": digest,
                    "download_url": (
                        f"/api/v1/control-center/aidd/runs/{run_id}/artifacts/{entry.name}"
                    ),
                    "preview_kind": _preview_kind(entry.name),
                }
            )
        steps.append(
            {
                "source_kind": "aidd",
                "run_id": run_id,
                "title": str(meta.get("label") or meta.get("kind") or run_id[:8]),
                "status": "COMPLETED",
                "created_at": str(meta.get("created_at") or ""),
                "artifacts": artifacts,
            }
        )
    return steps


def _research_steps_for_conversation(
    request: Request, conversation_id: UUID
) -> list[dict[str, Any]]:
    deps = get_dependencies(request)
    chat_id = str(conversation_id)
    try:
        runs = deps.research.history(conversation_id)
    except Exception:
        return []
    steps: list[dict[str, Any]] = []
    for run in runs:
        run_id = str(run.id)
        artifacts: list[dict[str, Any]] = []
        for item in run.artifacts:
            name = item.name
            artifacts.append(
                {
                    "name": name,
                    "label": _LABELS.get(name, name),
                    "sha256": str(item.sha256),
                    "download_url": (
                        f"/api/v1/workbench/conversations/{chat_id}"
                        f"/research/{run_id}/artifacts/{name}"
                    ),
                    "preview_kind": _preview_kind(name),
                }
            )
        kind = str(run.plan.kind)
        steps.append(
            {
                "source_kind": "research",
                "run_id": run_id,
                "title": f"多组学分析 · {kind}",
                "status": str(run.status),
                "created_at": str(run.created_at),
                "artifacts": artifacts,
            }
        )
    return steps


@router.get("/{conversation_id}/step-artifacts")
def list_conversation_step_artifacts(
    conversation_id: UUID,
    request: Request,
) -> dict[str, Any]:
    deps = get_dependencies(request)
    chat_id = str(conversation_id)
    steps = [
        *_research_steps_for_conversation(request, conversation_id),
        *_aidd_steps_for_conversation(Path(deps.settings.data_dir), chat_id),
    ]
    steps.sort(key=lambda s: str(s.get("created_at") or ""))
    for idx, step in enumerate(steps, start=1):
        step["step_index"] = idx
    return {"conversation_id": chat_id, "steps": steps}


def _summarize_artifact_deterministically(path: Path, filename: str) -> str:
    if filename.endswith(".json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if filename == "pocket_3d.json":
            interactions = data.get("interactions") or []
            residues = sorted(
                {
                    f"{i.get('resname')}{i.get('resseq')}"
                    for i in interactions
                    if isinstance(i, dict)
                }
            )
            return (
                f"PDB: {data.get('pdb_id')} | 配体: {data.get('ligand_resname')} "
                f"| 极性接触数: {len(interactions)} | 关键残基: {', '.join(residues[:10])}"
            )
        compact = json.dumps(data, ensure_ascii=False)
        return compact[:1800] + ("..." if len(compact) > 1800 else "")

    if filename.endswith((".csv", ".tsv")):
        delimiter = "\t" if filename.endswith(".tsv") else ","
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=delimiter)
            rows = list(reader)
            fields = list(reader.fieldnames or [])
        lines = [f"列字段 ({len(fields)}): {', '.join(fields[:12])}", f"总行数: {len(rows)}"]
        # Highlight flagged/risky rows first for AIDD/QC auditing, then top rows
        flagged = [
            r for r in rows if r.get("audit_flags") and r.get("audit_flags") not in {"", "CLEAN"}
        ]
        sample = (flagged[:8] if flagged else rows[:8])
        for row in sample:
            summary_pairs = [
                f"{k}={row.get(k)}"
                for k in (
                    "molecule_id",
                    "decision",
                    "applicability_domain",
                    "max_tanimoto",
                    "audit_flags",
                    "gene_symbol",
                    "gene_id",
                    "log2FoldChange",
                    "padj",
                )
                if k in row and row.get(k) not in {None, ""}
            ]
            if summary_pairs:
                lines.append("  - " + " | ".join(summary_pairs))
            else:
                lines.append("  - " + ", ".join(f"{k}={v}" for k, v in list(row.items())[:6]))
        return "\n".join(lines)

    text = path.read_text(encoding="utf-8", errors="replace")
    return text[:2000] + ("..." if len(text) > 2000 else "")


@router.post("/{conversation_id}/artifact-audit-context")
def build_artifact_audit_context(
    conversation_id: UUID,
    payload: AuditContextRequest,
    request: Request,
) -> dict[str, Any]:
    deps = get_dependencies(request)
    chat_id = str(conversation_id)
    data_dir = Path(deps.settings.data_dir)
    resolved_items: list[dict[str, Any]] = []
    md_sections: list[str] = [
        "### 已选步骤产物（确定性核验摘要，严禁臆测未列出的数值）",
    ]

    for ref in payload.items:
        if not _RUN_ID_RE.fullmatch(ref.run_id) or not _SAFE_NAME_RE.fullmatch(ref.filename):
            raise HTTPException(status_code=404, detail={"code": "ARTIFACT_NOT_FOUND"})
        if ref.source_kind == "aidd":
            root = (data_dir / "aidd_audit").resolve()
            directory = (root / ref.run_id).resolve()
            meta_path = directory / "run_meta.json"
            if not directory.is_relative_to(root) or not meta_path.is_file():
                raise HTTPException(status_code=404, detail={"code": "ARTIFACT_NOT_FOUND"})
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if str(meta.get("conversation_id") or "") != chat_id:
                raise HTTPException(status_code=404, detail={"code": "ARTIFACT_NOT_FOUND"})
            target = (directory / ref.filename).resolve()
            if target.parent != directory or not target.is_file():
                raise HTTPException(status_code=404, detail={"code": "ARTIFACT_NOT_FOUND"})
            hashes = _load_manifest_hashes(directory)
            actual_sha = _sha256_file(target)
            expected_sha = hashes.get(ref.filename)
            if expected_sha and expected_sha != actual_sha:
                raise HTTPException(status_code=500, detail={"code": "ARTIFACT_INTEGRITY_MISMATCH"})
            snippet = _summarize_artifact_deterministically(target, ref.filename)
            title = str(meta.get("label") or ref.run_id[:8])
        else:
            try:
                target = deps.research.artifact(conversation_id, UUID(ref.run_id), ref.filename)
            except Exception as exc:
                raise HTTPException(status_code=404, detail={"code": "ARTIFACT_NOT_FOUND"}) from exc
            actual_sha = _sha256_file(target)
            snippet = _summarize_artifact_deterministically(target, ref.filename)
            title = f"Research run {ref.run_id[:8]}"

        resolved_items.append(
            {
                "source_kind": ref.source_kind,
                "run_id": ref.run_id,
                "filename": ref.filename,
                "sha256": actual_sha,
                "title": title,
            }
        )
        md_sections.append(
            f"#### [{ref.source_kind.upper()}] {ref.filename} "
            f"(`run_id={ref.run_id}`, `sha256={actual_sha[:16]}...`)\n"
            f"{snippet}"
        )

    return {
        "conversation_id": chat_id,
        "items": resolved_items,
        "audit_context_markdown": "\n\n".join(md_sections),
    }
