"""Local article catalog endpoints; reuse host, origin and CSRF middleware."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from bioagent.api.knowledge_routes import Deps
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
from bioagent.knowledge.models import ErrorResponse
from bioagent.knowledge.store import KnowledgeError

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


def articles(deps: Deps) -> ArticleStore:
    return ArticleStore(deps.knowledge_service.store)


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
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotePage:
    return articles(deps).list_notes(str(document_id), limit=limit, offset=offset)


@router.post("/documents/{document_id}/notes", response_model=NoteRecord, status_code=201)
def create_note(document_id: UUID, payload: NoteRequest, deps: Deps) -> NoteRecord:
    if payload.kind != "personal":
        raise KnowledgeError("NOTE_KIND_UNSUPPORTED")
    return articles(deps).create_note(str(document_id), NoteCreate(body=payload.body))


@router.patch("/documents/{document_id}/notes/{note_id}", response_model=NoteRecord)
def update_note(document_id: UUID, note_id: UUID, payload: NoteUpdate, deps: Deps) -> NoteRecord:
    return articles(deps).update_note(str(document_id), str(note_id), payload)


@router.delete("/documents/{document_id}/notes/{note_id}", status_code=204)
def delete_note(
    document_id: UUID, note_id: UUID, deps: Deps, expected_revision: Annotated[int, Query(ge=1)]
) -> Response:
    articles(deps).delete_note(str(document_id), str(note_id), expected_revision)
    return Response(status_code=204)
