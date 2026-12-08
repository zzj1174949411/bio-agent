"""Project/chat HTTP API; streamed events are durable, not workflow commands."""

import asyncio
from html import escape
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from starlette.responses import FileResponse, HTMLResponse, StreamingResponse

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.api.knowledge_retrieval_routes import ask_events
from bioagent.api.workbench_owner import ensure_workbench_owner, require_local_conversation
from bioagent.knowledge.preview import render_page
from bioagent.knowledge.retrieval_models import AskTask
from bioagent.models.jev import JevModel
from bioagent.models.jev_config import JevConfigError, JevSettings
from bioagent.workbench.events import event_cursor, stream_events
from bioagent.workbench.knowledge import WorkbenchKnowledge
from bioagent.workbench.models import Conversation, Message, Page, Project, Turn, WorkbenchError

router = APIRouter(prefix="/api/v1/workbench")
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]
Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[str | None, Query(max_length=1024)]


class CreateProject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)


class JevRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1, strict=True)


class JevSettingsUpdate(JevRevision):
    enabled: bool = Field(strict=True)
    model: JevModel


class JevCredentialUpdate(JevRevision):
    key: SecretStr = Field(min_length=1, max_length=8192)


def _jev_error(error: JevConfigError) -> HTTPException:
    status = {"JEV_REVISION_CONFLICT": 409, "JEV_CREDENTIAL_INVALID": 422}.get(error.code, 503)
    return HTTPException(status, detail={"code": error.code}, headers={"Cache-Control": "no-store"})


@router.get("/jev-routing")
def jev_settings(response: Response, deps: Deps) -> JevSettings:
    response.headers["Cache-Control"] = "no-store"
    return deps.jev_settings.status()


@router.patch("/jev-routing")
def configure_jev(payload: JevSettingsUpdate, response: Response, deps: Deps) -> JevSettings:
    response.headers["Cache-Control"] = "no-store"
    try:
        return deps.jev_settings.update(
            payload.expected_revision, enabled=payload.enabled, model=payload.model,
        )
    except JevConfigError as error:
        raise _jev_error(error) from None


@router.put("/jev-routing/credential")
def put_jev_credential(payload: JevCredentialUpdate, response: Response, deps: Deps) -> JevSettings:
    response.headers["Cache-Control"] = "no-store"
    try:
        return deps.jev_settings.set_credential(payload.expected_revision, payload.key)
    except JevConfigError as error:
        raise _jev_error(error) from None


@router.delete("/jev-routing/credential")
def delete_jev_credential(
    response: Response, deps: Deps, expected_revision: int = Query(ge=1),
) -> JevSettings:
    response.headers["Cache-Control"] = "no-store"
    try:
        return deps.jev_settings.set_credential(expected_revision, None)
    except JevConfigError as error:
        raise _jev_error(error) from None


@router.get("/owner-session", status_code=204)
def owner_session(request: Request) -> Response:
    response = Response(status_code=204, headers={"Cache-Control": "no-store"})
    ensure_workbench_owner(request, response)
    return response


@router.get("/owner-help", response_class=HTMLResponse)
def owner_help() -> HTMLResponse:
    guide = Path(__file__).resolve().parents[3] / "docs" / "workbench-owner-recovery.md"
    content = (
        guide.read_text(encoding="utf-8")
        if guide.is_file()
        else "本机工作区：换浏览器或清除 Cookie 后刷新即可继续旧聊天，无需恢复授权。"
    )
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>本机工作区访问</title>"
        "<pre style='white-space:pre-wrap;overflow-wrap:anywhere;max-width:70em;margin:2em auto'>"
        + escape(content)
        + "</pre>",
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        },
    )


def _prepare_local_access(
    identity: UUID, request: Request, response: Response, deps: DependencyContainer
) -> None:
    require_local_conversation(deps.workbench, identity)
    ensure_workbench_owner(request, response)


class CreateConversation(CreateProject):
    project_id: UUID


class UpdateProject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    archived: bool | None = None


class UpdateConversation(UpdateProject):
    agent_instructions: str | None = Field(default=None, max_length=8192)
    expected_instructions_revision: int | None = Field(default=None, ge=0, strict=True)
    selected_evidence_bundle_ids: tuple[UUID, ...] | None = Field(default=None, max_length=4)
    selected_profile_id: UUID | None = None
    selected_knowledge_base_ids: tuple[UUID, ...] | None = Field(default=None, max_length=16)
    knowledge_mode: Literal["rag", "hybrid"] | None = None

    @field_validator("agent_instructions")
    @classmethod
    def instruction_bytes(cls, value: str | None) -> str | None:
        if value is not None and len(value.encode("utf-8")) > 8192:
            raise ValueError("INSTRUCTIONS_TOO_LARGE")
        return value


class SubmitTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_request_id: UUID
    text: str = Field(min_length=1, max_length=16384)
    dataset_ids: tuple[UUID, ...] = Field(default=(), max_length=20)
    profile_id: UUID | None = None


class InputResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    revision: int = Field(ge=1, strict=True)
    action: Literal["clarify"]
    value: str = Field(min_length=1, max_length=16384)
    dataset_ids: tuple[UUID, ...] = Field(default=(), max_length=20)


class ResumeTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0, strict=True)
    client_request_id: UUID


class ContextPreview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=16384)
    dataset_ids: tuple[UUID, ...] = Field(default=(), max_length=20)
    profile_id: UUID | None = None


class CompactContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: UUID | None = None


@router.post("/projects", status_code=201)
def create_project(payload: CreateProject, deps: Deps) -> Project:
    return deps.workbench.create_project(payload.title)


@router.get("/projects")
def list_projects(deps: Deps, limit: Limit = 50, cursor: Cursor = None) -> Page[Project]:
    return deps.workbench.list_projects(limit=limit, cursor=cursor)


@router.patch("/projects/{identity}")
def update_project(identity: UUID, payload: UpdateProject, deps: Deps) -> Project:
    return deps.workbench.update_project(identity, title=payload.title, archived=payload.archived)


@router.post("/conversations", status_code=201)
def create_conversation(
    payload: CreateConversation, request: Request, response: Response, deps: Deps
) -> Conversation:
    conversation = deps.workbench.create_conversation(payload.project_id, payload.title)
    ensure_workbench_owner(request, response)
    return conversation


@router.delete("/projects/{identity}")
def delete_project(identity: UUID, deps: Deps) -> Project:
    return deps.workbench.set_deleted(identity, conversation=False, deleted=True)


@router.post("/projects/{identity}/restore")
def restore_project(identity: UUID, deps: Deps) -> Project:
    return deps.workbench.set_deleted(identity, conversation=False, deleted=False)


@router.delete("/conversations/{identity}")
def delete_conversation(identity: UUID, deps: Deps) -> Conversation:
    result = deps.workbench.set_deleted(identity, conversation=True, deleted=True)
    assert isinstance(result, Conversation)
    return result


@router.post("/conversations/{identity}/restore")
def restore_conversation(identity: UUID, deps: Deps) -> Conversation:
    result = deps.workbench.set_deleted(identity, conversation=True, deleted=False)
    assert isinstance(result, Conversation)
    return result


class ConfirmPurge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmation: Literal["permanent_delete"]


def _purge(identity: UUID, conversation: bool, deps: DependencyContainer) -> Response:
    try:
        deps.workbench.purge(identity, conversation=conversation)
    except WorkbenchError as error:
        if error.code == "PURGE_REQUIRES_TRASH":
            raise HTTPException(409, detail={"code": error.code}) from None
        raise
    return Response(status_code=204)


@router.post("/projects/{identity}/purge", status_code=204)
def purge_project(identity: UUID, payload: ConfirmPurge, deps: Deps) -> Response:
    return _purge(identity, False, deps)


@router.post("/conversations/{identity}/purge", status_code=204)
def purge_conversation(identity: UUID, payload: ConfirmPurge, deps: Deps) -> Response:
    return _purge(identity, True, deps)


@router.get("/conversations")
def list_conversations(
    project_id: UUID, deps: Deps, limit: Limit = 50, cursor: Cursor = None
) -> Page[Conversation]:
    return deps.workbench.list_conversations(project_id, limit=limit, cursor=cursor)


@router.patch("/conversations/{identity}")
def update_conversation(
    identity: UUID, payload: UpdateConversation, request: Request, response: Response, deps: Deps
) -> Conversation:
    if payload.selected_profile_id is not None:
        deps.model_profiles.get(payload.selected_profile_id)
    if payload.selected_evidence_bundle_ids is not None:
        from bioagent.knowledge.evidence import EvidenceService

        EvidenceService(_knowledge(identity, request, deps)).resolve(
            identity, payload.selected_evidence_bundle_ids
        )
        deps.workbench.set_evidence_selection(identity, payload.selected_evidence_bundle_ids)
    if "selected_knowledge_base_ids" in payload.model_fields_set or payload.knowledge_mode:
        _prepare_local_access(identity, request, response, deps)
        for base in payload.selected_knowledge_base_ids or ():
            deps.knowledge_service.store.base(str(base))
    result = deps.workbench.update_conversation(
        identity,
        title=payload.title,
        archived=payload.archived,
        selected_profile_id=payload.selected_profile_id,
        select_profile="selected_profile_id" in payload.model_fields_set,
        agent_instructions=payload.agent_instructions,
        expected_instructions_revision=payload.expected_instructions_revision,
    )
    if "selected_knowledge_base_ids" in payload.model_fields_set or payload.knowledge_mode:
        return deps.workbench.set_knowledge_selection(
            identity,
            payload.selected_knowledge_base_ids or ()
            if "selected_knowledge_base_ids" in payload.model_fields_set
            else result.selected_knowledge_base_ids,
            mode=payload.knowledge_mode,
        )
    return result


def _knowledge(
    conversation_id: UUID, request: Request, deps: DependencyContainer
) -> WorkbenchKnowledge:
    require_local_conversation(deps.workbench, conversation_id)
    return WorkbenchKnowledge(deps.workbench, deps.answer_service)


@router.get("/knowledge-guide", response_class=HTMLResponse)
def knowledge_guide() -> HTMLResponse:
    guide = Path(__file__).resolve().parents[3] / "docs" / "knowledge-workbench.md"
    content = (
        guide.read_text(encoding="utf-8")
        if guide.is_file()
        else "uv sync --extra rag --dev\n"
        "See docs/knowledge-ingestion.md and docs/knowledge-retrieval.md"
    )
    return HTMLResponse(
        "<!doctype html><meta charset='utf-8'><title>知识库安装与使用</title>"
        "<pre style='white-space:pre-wrap;max-width:70em;margin:2em auto'>"
        + escape(content)
        + "</pre>",
        headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"},
    )


@router.get("/conversations/{conversation_id}/turns/{turn_id}/knowledge")
def knowledge_task(conversation_id: UUID, turn_id: UUID, request: Request, deps: Deps) -> AskTask:
    return _knowledge(conversation_id, request, deps).task(conversation_id, turn_id)


@router.get("/conversations/{conversation_id}/turns/{turn_id}/knowledge/events")
async def knowledge_events(
    conversation_id: UUID,
    turn_id: UUID,
    request: Request,
    deps: Deps,
    after: Annotated[int, Query(ge=0)] = 0,
) -> StreamingResponse:
    task = _knowledge(conversation_id, request, deps).task(conversation_id, turn_id)
    return await ask_events(task.id, deps, request, after)


@router.get("/conversations/{conversation_id}/turns/{turn_id}/evidence/{chunk_id}")
def evidence_preview(
    conversation_id: UUID, turn_id: UUID, chunk_id: UUID, request: Request, deps: Deps
) -> dict[str, object]:
    hit = _knowledge(conversation_id, request, deps).hit(conversation_id, turn_id, chunk_id)
    ref = hit.reference
    parsed = deps.knowledge_service.store.parsed(str(ref.document_id), str(ref.parse_revision))
    element = next(item for item in parsed["elements"] if item["id"] == ref.element_id)
    return {
        "element": element,
        "warnings": parsed["warnings"],
        "page": ref.page,
        "navigation_anchor_only": bool(hit.chunk.sources),
        "source_spans": [s.model_dump(mode="json") for s in hit.chunk.sources],
        "elements": [
            item
            for item in parsed["elements"]
            if item["id"] in {s.element_id for s in hit.chunk.sources}
        ],
    }


@router.get("/conversations/{conversation_id}/turns/{turn_id}/evidence/{chunk_id}/{resource}")
def evidence_resource(
    conversation_id: UUID,
    turn_id: UUID,
    chunk_id: UUID,
    resource: Literal["pdf", "image", "page"],
    request: Request,
    deps: Deps,
) -> Response:
    hit = _knowledge(conversation_id, request, deps).hit(conversation_id, turn_id, chunk_id)
    ref = hit.reference
    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'",
    }
    if resource == "page":
        data = render_page(deps.knowledge_service.store.original(str(ref.document_id)), ref.page)
        _knowledge(conversation_id, request, deps).hit(conversation_id, turn_id, chunk_id)
        return Response(data, media_type="image/png", headers=headers)
    if resource == "pdf":
        return FileResponse(
            deps.knowledge_service.store.original(str(ref.document_id)),
            media_type="application/pdf",
            filename="document.pdf",
            content_disposition_type="attachment",
            headers=headers,
        )
    if hit.chunk.asset_id is None:
        raise WorkbenchError("EVIDENCE_ASSET_UNAVAILABLE")
    return FileResponse(
        deps.knowledge_service.store.asset(
            str(ref.document_id), str(ref.parse_revision), str(hit.chunk.asset_id)
        ),
        media_type="image/png",
        headers=headers,
    )


@router.get("/conversations/{identity}/messages")
def list_messages(
    identity: UUID, deps: Deps, limit: Limit = 50, cursor: Cursor = None
) -> Page[Message]:
    return deps.workbench.list_messages(identity, limit=limit, cursor=cursor)


@router.post("/conversations/{identity}/turns", status_code=202)
async def submit_turn(
    identity: UUID, payload: SubmitTurn, request: Request, response: Response, deps: Deps
) -> Turn:
    _prepare_local_access(identity, request, response, deps)
    chat = deps.workbench.get_conversation(identity)
    parent = deps.workbench.get_project(chat.project_id)
    if chat.deleted or parent.deleted:
        raise WorkbenchError("WORKBENCH_DELETED")
    for dataset_id in payload.dataset_ids:
        try:
            deps.dataset_repository.paths(str(dataset_id))
        except (ValueError, OSError):
            raise WorkbenchError("DATASET_NOT_FOUND") from None
    return await deps.turn_service.submit(
        identity, payload.client_request_id, payload.text, payload.profile_id, payload.dataset_ids
    )


@router.post("/conversations/{identity}/context")
def preview_context(
    identity: UUID, payload: ContextPreview, request: Request, response: Response, deps: Deps
) -> dict[str, object]:
    _prepare_local_access(identity, request, response, deps)
    response.headers["Cache-Control"] = "no-store"
    return deps.turn_service.preview_context(
        identity, payload.text, payload.dataset_ids, payload.profile_id
    )


@router.post("/conversations/{identity}/compact")
async def compact_context(
    identity: UUID, payload: CompactContext, request: Request, response: Response, deps: Deps
) -> dict[str, object]:
    _prepare_local_access(identity, request, response, deps)
    response.headers["Cache-Control"] = "no-store"
    task = asyncio.create_task(deps.turn_service.compact_context(identity, payload.profile_id))

    async def watch_disconnect() -> None:
        while not task.done():
            if await request.is_disconnected():
                task.cancel()
                return
            await asyncio.sleep(.2)

    watcher = asyncio.create_task(watch_disconnect())
    try:
        return await task
    finally:
        task.cancel()
        watcher.cancel()
        await asyncio.gather(task, watcher, return_exceptions=True)


@router.get("/turns/{identity}")
def get_turn(identity: UUID, deps: Deps) -> Turn:
    return deps.workbench.get_turn(identity)


@router.post("/turns/{identity}/cancel", status_code=202)
async def cancel_turn(identity: UUID, deps: Deps) -> Turn:
    return await deps.turn_service.cancel(identity)


@router.post("/turns/{identity}/resume", status_code=202)
async def resume_turn(identity: UUID, payload: ResumeTurn, request: Request,
                      response: Response, deps: Deps) -> Turn:
    turn = deps.workbench.get_turn(identity)
    _prepare_local_access(turn.conversation_id, request, response, deps)
    return await deps.turn_service.resume(
        identity, payload.expected_revision, payload.client_request_id
    )


@router.post("/turns/{identity}/responses", status_code=202)
async def respond(identity: UUID, payload: InputResponse, deps: Deps) -> Turn:
    return await deps.turn_service.respond(
        identity, payload.request_id, payload.revision, payload.action, payload.value,
        dataset_ids=payload.dataset_ids,
    )


@router.get("/conversations/{identity}/events")
async def events(
    identity: UUID, deps: Deps, after: str | None = None, last_event_id: str | None = Header(None)
) -> StreamingResponse:
    cursor = event_cursor(after, last_event_id)
    deps.workbench.get_conversation(identity)
    return StreamingResponse(
        stream_events(deps.workbench, identity, cursor),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
