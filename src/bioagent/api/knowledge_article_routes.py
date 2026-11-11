"""Local article catalog endpoints; reuse host, origin and CSRF middleware."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from bioagent.api.dependencies import _recovery_source_backing_is_verified
from bioagent.api.knowledge_routes import Deps
from bioagent.api.workbench_routes import _knowledge
from bioagent.artifacts.manifest import RunManifest
from bioagent.domain.plans import AnalysisPlan
from bioagent.domain.runs import RunStatus
from bioagent.execution.controller import calculate_plan_hash
from bioagent.knowledge.article_models import (
    ArticleMetadata,
    ArticlePage,
    MetadataUpdate,
    NoteCreate,
    NotePage,
    NoteRecord,
    NoteUpdate,
    ReadingStatus,
)
from bioagent.knowledge.articles import ArticleStore
from bioagent.knowledge.evidence import EvidenceService
from bioagent.knowledge.evidence_models import SourceNoteCreate
from bioagent.knowledge.models import ErrorResponse
from bioagent.knowledge.store import KnowledgeError, file_hash
from bioagent.workbench.models import WorkbenchError

router = APIRouter(
    prefix="/api/v1/knowledge",
    tags=["Personal articles"],
    responses={
        403: {"model": ErrorResponse, "description": "Local Host/Origin/CSRF boundary"},
        404: {
            "model": ErrorResponse,
            "description": "BASE_NOT_FOUND / DOCUMENT_NOT_FOUND / NOTE_NOT_FOUND",
        },
        409: {"model": ErrorResponse, "description": "REVISION_CONFLICT"},
        413: {"model": ErrorResponse, "description": "REQUEST_TOO_LARGE"},
        422: {"model": ErrorResponse, "description": "REQUEST_INVALID / NOTE_KIND_UNSUPPORTED"},
    },
)


class NoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["personal", "source_comment", "research"] = "personal"
    body: str = Field(max_length=16000)
    conversation_id: UUID | None = None
    bundle_id: UUID | None = None
    chunk_id: UUID | None = None
    turn_id: UUID | None = None
    ask_id: UUID | None = None
    run_id: UUID | None = None


def articles(deps: Deps, request: Request | None = None) -> ArticleStore:
    if request is None:
        return ArticleStore(deps.knowledge_service.store)

    def authorize(conversation: UUID) -> None:
        try:
            _knowledge(conversation, request, deps)
        except WorkbenchError as error:
            raise KnowledgeError("EVIDENCE_NOT_FOUND") from error

    def verify_run(run_id: UUID) -> None:
        try:
            state = deps.analysis_service.read_run(str(run_id))
            manifest = RunManifest.model_validate_json(
                deps.artifact_manager.resolve(str(run_id), "manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            plan = AnalysisPlan.model_validate(state.get("plan"))
            if (
                state.get("status") != RunStatus.COMPLETED.value
                or manifest.status != RunStatus.COMPLETED
                or manifest.run_id != run_id
                or str(manifest.dataset_id) != state.get("dataset_id")
                or manifest.plan_revision != state.get("plan_revision")
                or manifest.plan_hash != calculate_plan_hash(plan)
                or not _recovery_source_backing_is_verified(
                    manifest,
                    str(run_id),
                    deps.artifact_manager,
                    deps.geo_repository,
                    deps.geo_search_repository,
                )
                or not any(a.relative_path == "report/report.html" for a in manifest.artifacts)
            ):
                raise KnowledgeError("EVIDENCE_STALE")
            for artifact in manifest.artifacts:
                if (
                    file_hash(deps.artifact_manager.resolve(str(run_id), artifact.relative_path))
                    != artifact.sha256
                ):
                    raise KnowledgeError("EVIDENCE_STALE")
        except (OSError, ValueError, KeyError, HTTPException) as error:
            raise KnowledgeError("EVIDENCE_STALE") from error

    from bioagent.workbench.knowledge import WorkbenchKnowledge

    return ArticleStore(
        deps.knowledge_service.store,
        EvidenceService(
            WorkbenchKnowledge(deps.workbench, deps.answer_service),
            authorize=authorize,
            verify_run=verify_run,
        ),
    )


@router.get("/documents/{document_id}/metadata", response_model=ArticleMetadata)
def metadata(document_id: UUID, deps: Deps) -> ArticleMetadata:
    return articles(deps).metadata(str(document_id))


@router.patch("/documents/{document_id}/metadata", response_model=ArticleMetadata)
def update_metadata(document_id: UUID, payload: MetadataUpdate, deps: Deps) -> ArticleMetadata:
    return articles(deps).update_metadata(str(document_id), payload)


@router.get("/bases/{base_id}/articles", response_model=ArticlePage)
def list_articles(
    base_id: UUID,
    deps: Deps,
    text: Annotated[str, Query(max_length=1000)] = "",
    tags: Annotated[list[str] | None, Query()] = None,
    reading_status: ReadingStatus | None = None,
    favorite: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ArticlePage:
    return articles(deps).list_articles(
        str(base_id),
        text=text,
        tags=tuple(tags or ()),
        reading_status=reading_status,
        favorite=favorite,
        limit=limit,
        offset=offset,
    )


@router.get("/documents/{document_id}/notes", response_model=NotePage)
def list_notes(
    document_id: UUID,
    deps: Deps,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotePage:
    return articles(deps, request).list_notes(str(document_id), limit=limit, offset=offset)


@router.post("/documents/{document_id}/notes", response_model=NoteRecord, status_code=201)
def create_note(
    document_id: UUID, payload: NoteRequest, request: Request, deps: Deps
) -> NoteRecord:
    if payload.kind == "personal":
        if payload.model_fields_set - {"body", "kind"}:
            raise KnowledgeError("REQUEST_INVALID")
        return articles(deps).create_note(str(document_id), NoteCreate(body=payload.body))
    if payload.conversation_id is None:
        raise KnowledgeError("NOTE_KIND_UNSUPPORTED")
    return articles(deps, request).create_note(
        str(document_id), SourceNoteCreate.model_validate(payload.model_dump(exclude_none=True))
    )


@router.patch("/documents/{document_id}/notes/{note_id}", response_model=NoteRecord)
def update_note(
    document_id: UUID, note_id: UUID, payload: NoteUpdate, request: Request, deps: Deps
) -> NoteRecord:
    return articles(deps, request).update_note(str(document_id), str(note_id), payload)


@router.delete("/documents/{document_id}/notes/{note_id}", status_code=204)
def delete_note(
    document_id: UUID, note_id: UUID, deps: Deps, expected_revision: Annotated[int, Query(ge=1)]
) -> Response:
    articles(deps).delete_note(str(document_id), str(note_id), expected_revision)
    return Response(status_code=204)
