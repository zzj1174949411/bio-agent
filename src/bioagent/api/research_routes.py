"""Conversation-owned entry points for approved workbench research runs."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.responses import FileResponse

from bioagent.api.workbench_owner import require_local_conversation
from bioagent.api.workbench_routes import Deps
from bioagent.services.research import (
    FILES,
    PLAN,
    UPLOAD_BYTES,
    Digest,
    PaperPlan,
    ResearchError,
    ResearchPlan,
    ResearchRun,
)
from bioagent.services.research_paper_report import INTERACTIVE_FILES, paper_artifact_policy
from bioagent.services.research_papers import PaperCatalog, find_papers
from bioagent.services.research_sources import (
    PublicSearch,
    ResearchKind,
    find_public,
    import_public,
)

router = APIRouter(
    prefix="/api/v1/workbench/conversations/{chat}/research", tags=["Workbench research"]
)


class ResearchApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: Digest


class PublicImport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    plan: ResearchPlan


class PaperPreparation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paper_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")


@router.get("/papers")
def papers(chat: UUID, deps: Deps, doi: Annotated[str, Query(max_length=200)] = "") -> PaperCatalog:
    require_local_conversation(deps.workbench, chat)
    return find_papers(doi)


@router.post("/papers/prepare", status_code=201)
def prepare_paper(chat: UUID, payload: PaperPreparation, deps: Deps) -> ResearchRun:
    require_local_conversation(deps.workbench, chat)
    return deps.research.prepare_paper(chat, payload.paper_id)


@router.get("/public")
def public_search(
    chat: UUID, deps: Deps, kind: ResearchKind,
    q: Annotated[str, Query(max_length=200)] = "",
) -> PublicSearch:
    require_local_conversation(deps.workbench, chat)
    return find_public(kind, q)


@router.post("/public/import", status_code=201)
def public_import(chat: UUID, payload: PublicImport, deps: Deps) -> ResearchRun:
    require_local_conversation(deps.workbench, chat)
    uploads, source = import_public(payload.source_id, payload.plan)
    return deps.research.create(chat, payload.plan, uploads, source=source)


@router.post("", status_code=201)
async def create(chat: UUID, request: Request, deps: Deps) -> ResearchRun:
    await run_in_threadpool(require_local_conversation, deps.workbench, chat)
    uploads: dict[str, bytes] = {}
    remaining = UPLOAD_BYTES
    async with request.form(max_files=len(FILES), max_fields=1, max_part_size=8192) as form:
        encoded = form.get("plan")
        if not isinstance(encoded, str):
            raise ResearchError("RESEARCH_PLAN_INVALID")
        try:
            plan = PLAN.validate_json(encoded)
        except ValidationError:
            raise ResearchError("RESEARCH_PLAN_INVALID") from None
        if isinstance(plan, PaperPlan):
            raise ResearchError("RESEARCH_PAPER_PREPARATION_REQUIRED")
        for key, part in form.multi_items():
            if key == "plan":
                continue
            if key not in FILES or key in uploads or not isinstance(part, UploadFile):
                raise ResearchError("RESEARCH_INPUTS_INVALID")
            uploads[key] = await part.read(remaining + 1)
            remaining -= len(uploads[key])
            if remaining < 0:
                raise ResearchError("RESEARCH_UPLOAD_TOO_LARGE", 413)
    return await run_in_threadpool(deps.research.create, chat, plan, uploads)


@router.get("")
def latest(chat: UUID, deps: Deps) -> ResearchRun | None:
    require_local_conversation(deps.workbench, chat)
    return deps.research.latest(chat)


@router.get("/history")
def history(chat: UUID, deps: Deps) -> tuple[ResearchRun, ...]:
    require_local_conversation(deps.workbench, chat)
    return deps.research.history(chat)


@router.get("/{identity}")
def read(chat: UUID, identity: UUID, deps: Deps) -> ResearchRun:
    require_local_conversation(deps.workbench, chat)
    return deps.research.read(chat, identity)


@router.post("/{identity}/approve", status_code=202)
def approve(chat: UUID, identity: UUID, request: ResearchApproval, deps: Deps) -> ResearchRun:
    require_local_conversation(deps.workbench, chat)
    return deps.research.approve(chat, identity, request.digest)


@router.post("/{identity}/reject")
def reject(chat: UUID, identity: UUID, request: ResearchApproval, deps: Deps) -> ResearchRun:
    require_local_conversation(deps.workbench, chat)
    return deps.research.reject(chat, identity, request.digest)


@router.get("/{identity}/artifacts/{name}")
def artifact(chat: UUID, identity: UUID, name: str, deps: Deps) -> FileResponse:
    require_local_conversation(deps.workbench, chat)
    path = deps.research.artifact(chat, identity, name)
    inline = path.suffix in {".html", ".png"}
    policy = (
        paper_artifact_policy(path) if name in INTERACTIVE_FILES | {"report.html"}
        else "default-src 'none'; img-src data:; base-uri 'none'"
    )
    return FileResponse(
        path,
        filename=path.name,
        content_disposition_type="inline" if inline else "attachment",
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": policy,
        },
    )
