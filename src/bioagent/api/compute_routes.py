"""Server-mode async compute job submission, RBAC isolation, cancellation, recovery & downloads."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from bioagent.api.auth_routes import require_authenticated_session, require_roles
from bioagent.api.dependencies import get_dependencies
from bioagent.auth.store import UserRole
from bioagent.compute.queue import ComputeQueueError
from bioagent.compute.store import ComputeStoreError
from bioagent.compute.worker import SUPPORTED_JOB_TYPES

router = APIRouter(prefix="/api/v1/compute", tags=["compute"])

_SAFE_ARTIFACT_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_MAX_UPLOAD_BYTES = 32 * 1024 * 1024


class ShareJobRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)


class RecoverJobsRequest(BaseModel):
    stale_after_seconds: int = Field(default=300, ge=1, le=86400)


def _http_err(code: str, status_code: int) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code})


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


async def _stage_upload(upload: UploadFile | None, dest: Path) -> bool:
    if upload is None:
        return False
    raw = await upload.read(_MAX_UPLOAD_BYTES + 1)
    if len(raw) > _MAX_UPLOAD_BYTES:
        raise _http_err("UPLOAD_TOO_LARGE", 413)
    if not raw:
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    return True


def _list_artifacts(output_dir: Path) -> list[str]:
    if not output_dir.is_dir():
        return []
    return sorted(entry.name for entry in output_dir.iterdir() if entry.is_file())


@router.post("/jobs", status_code=202)
async def submit_compute_job(
    request: Request,
    job_type: Annotated[str, Form(...)],
    use_demo: Annotated[bool, Form()] = False,
    in_domain_threshold: Annotated[float, Form()] = 0.40,
    borderline_threshold: Annotated[float, Form()] = 0.30,
    max_redock_rmsd: Annotated[float, Form()] = 2.0,
    max_arch_disagreement: Annotated[float, Form()] = 0.40,
    candidates_file: Annotated[UploadFile | None, File()] = None,
    training_file: Annotated[UploadFile | None, File()] = None,
    oof_file: Annotated[UploadFile | None, File()] = None,
    md_file: Annotated[UploadFile | None, File()] = None,
    pdb_file: Annotated[UploadFile | None, File()] = None,
) -> dict[str, Any]:
    session = require_roles(
        request,
        {UserRole.ADMIN, UserRole.RESEARCHER},
        require_csrf=True,
    )
    if job_type not in SUPPORTED_JOB_TYPES:
        raise _http_err("UNSUPPORTED_JOB_TYPE", 422)

    deps = get_dependencies(request)
    # Fail-fast broker check BEFORE creating durable queued job or staging files.
    # In server mode, never silently downgrade to SQLite or in-process execution.
    try:
        deps.compute_queue.ping()
    except ComputeQueueError as exc:
        raise _http_err(str(exc), 503) from exc

    job_id = str(uuid4())
    params: dict[str, Any] = {
        "use_demo": use_demo,
        "in_domain_threshold": in_domain_threshold,
        "borderline_threshold": borderline_threshold,
        "max_redock_rmsd": max_redock_rmsd,
        "max_arch_disagreement": max_arch_disagreement,
    }
    record = deps.compute_store.create_job(
        job_id=job_id,
        job_type=job_type,
        owner_user_id=session.user.user_id,
        owner_username=session.user.username,
        params=params,
    )
    input_dir = Path(record.input_dir)
    await _stage_upload(candidates_file, input_dir / "candidates.csv")
    await _stage_upload(training_file, input_dir / "training.csv")
    await _stage_upload(oof_file, input_dir / "oof_predictions.csv")
    await _stage_upload(md_file, input_dir / "md_summary.csv")
    await _stage_upload(pdb_file, input_dir / "complex.pdb")

    try:
        deps.compute_queue.enqueue(job_id)
    except ComputeQueueError as exc:
        deps.compute_store.mark_failed(job_id, str(exc), "Queue enqueue failed")
        raise _http_err(str(exc), 503) from exc

    deps.auth_store.record_audit(
        actor_user_id=session.user.user_id,
        actor_username=session.user.username,
        actor_role=session.user.role.value,
        action="job_submit",
        resource_type="compute_job",
        resource_id=job_id,
        status="ok",
        detail={"job_type": job_type, "use_demo": use_demo},
    )
    return record.to_public_dict(artifacts=[])


@router.get("/jobs")
def list_compute_jobs(request: Request) -> dict[str, Any]:
    session = require_authenticated_session(request, require_csrf=False)
    deps = get_dependencies(request)
    jobs = deps.compute_store.list_jobs_for_user(session.user)
    return {
        "jobs": [
            job.to_public_dict(artifacts=_list_artifacts(Path(job.output_dir))) for job in jobs
        ]
    }


@router.get("/jobs/{job_id}")
def get_compute_job(job_id: str, request: Request) -> dict[str, Any]:
    session = require_authenticated_session(request, require_csrf=False)
    deps = get_dependencies(request)
    job = deps.compute_store.get_job(job_id)
    if job is None:
        raise _http_err("JOB_NOT_FOUND", 404)
    if not deps.compute_store.can_read_job(job, session.user):
        deps.auth_store.record_audit(
            actor_user_id=session.user.user_id,
            actor_username=session.user.username,
            actor_role=session.user.role.value,
            action="auth_denied",
            resource_type="compute_job",
            resource_id=job_id,
            status="denied",
            detail={"reason": "isolation_violation"},
        )
        raise _http_err("FORBIDDEN", 403)
    return job.to_public_dict(artifacts=_list_artifacts(Path(job.output_dir)))


@router.post("/jobs/{job_id}/cancel")
def cancel_compute_job(job_id: str, request: Request) -> dict[str, Any]:
    session = require_authenticated_session(request, require_csrf=True)
    deps = get_dependencies(request)
    job = deps.compute_store.get_job(job_id)
    if job is None:
        raise _http_err("JOB_NOT_FOUND", 404)
    if not deps.compute_store.can_manage_job(job, session.user):
        deps.auth_store.record_audit(
            actor_user_id=session.user.user_id,
            actor_username=session.user.username,
            actor_role=session.user.role.value,
            action="auth_denied",
            resource_type="compute_job",
            resource_id=job_id,
            status="denied",
            detail={"reason": "cancel_forbidden"},
        )
        raise _http_err("FORBIDDEN", 403)
    try:
        updated = deps.compute_store.request_cancel(job_id)
    except ComputeStoreError as exc:
        raise _http_err(str(exc), 404) from exc
    deps.auth_store.record_audit(
        actor_user_id=session.user.user_id,
        actor_username=session.user.username,
        actor_role=session.user.role.value,
        action="job_cancel",
        resource_type="compute_job",
        resource_id=job_id,
        status="ok",
        detail={"status": updated.status.value},
    )
    return updated.to_public_dict(artifacts=_list_artifacts(Path(updated.output_dir)))


@router.post("/jobs/{job_id}/share")
def share_compute_job(
    job_id: str,
    payload: ShareJobRequest,
    request: Request,
) -> dict[str, Any]:
    session = require_authenticated_session(request, require_csrf=True)
    deps = get_dependencies(request)
    job = deps.compute_store.get_job(job_id)
    if job is None:
        raise _http_err("JOB_NOT_FOUND", 404)
    if not deps.compute_store.can_manage_job(job, session.user):
        raise _http_err("FORBIDDEN", 403)
    target = deps.auth_store.get_user_by_username(payload.username)
    if target is None:
        raise _http_err("USER_NOT_FOUND", 404)
    deps.compute_store.grant_viewer(job_id, target.user_id, session.user.user_id)
    deps.auth_store.record_audit(
        actor_user_id=session.user.user_id,
        actor_username=session.user.username,
        actor_role=session.user.role.value,
        action="job_share",
        resource_type="compute_job",
        resource_id=job_id,
        status="ok",
        detail={"shared_with": target.username},
    )
    return {"job_id": job_id, "shared_with": target.username}


@router.post("/jobs/recover")
def recover_stale_compute_jobs(
    payload: RecoverJobsRequest,
    request: Request,
) -> dict[str, Any]:
    session = require_roles(request, {UserRole.ADMIN}, require_csrf=True)
    deps = get_dependencies(request)
    recovered = deps.compute_store.recover_stale_jobs(
        stale_after_seconds=payload.stale_after_seconds
    )
    deps.auth_store.record_audit(
        actor_user_id=session.user.user_id,
        actor_username=session.user.username,
        actor_role=session.user.role.value,
        action="job_recover",
        resource_type="compute_job",
        resource_id=None,
        status="ok",
        detail={"recovered_count": len(recovered)},
    )
    return {"recovered_job_ids": recovered}


@router.get("/jobs/{job_id}/artifacts/{filename}")
def download_compute_artifact(
    job_id: str,
    filename: str,
    request: Request,
) -> FileResponse:
    session = require_authenticated_session(request, require_csrf=False)
    deps = get_dependencies(request)
    job = deps.compute_store.get_job(job_id)
    if job is None:
        raise _http_err("JOB_NOT_FOUND", 404)
    if not deps.compute_store.can_read_job(job, session.user):
        raise _http_err("FORBIDDEN", 403)
    if not _SAFE_ARTIFACT_RE.match(filename) or ".." in filename:
        raise _http_err("INVALID_ARTIFACT_NAME", 400)

    output_dir = Path(job.output_dir).resolve()
    target = (output_dir / filename).resolve()
    if target.parent != output_dir or not target.is_file():
        raise _http_err("ARTIFACT_NOT_FOUND", 404)

    actual_sha = _sha256_file(target)
    manifest_path = output_dir / "manifest.json"
    if filename != "manifest.json" and manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected_sha = (manifest.get("artifacts") or {}).get(filename)
        if isinstance(expected_sha, str) and expected_sha != actual_sha:
            raise _http_err("ARTIFACT_INTEGRITY_MISMATCH", 500)

    deps.auth_store.record_audit(
        actor_user_id=session.user.user_id,
        actor_username=session.user.username,
        actor_role=session.user.role.value,
        action="artifact_download",
        resource_type="compute_artifact",
        resource_id=f"{job_id}/{filename}",
        status="ok",
        detail={"sha256": actual_sha},
    )
    return FileResponse(
        path=target,
        filename=filename,
        headers={"X-BioAgent-SHA256": actual_sha},
    )
