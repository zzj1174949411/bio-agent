"""Read-only catalog operations, within the existing local request boundary."""

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import UUID4

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.control_center.knowledge import KnowledgeOperations
from bioagent.control_center.knowledge_models import DocumentStatus, KnowledgeSnapshot
from bioagent.knowledge.store import KnowledgeError

router = APIRouter()
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]


@router.get("/knowledge", response_model=KnowledgeSnapshot)
def knowledge_snapshot(
    deps: Deps,
    response: Response,
    base_id: UUID4 | None = None,
    status: DocumentStatus | None = None,
    text: Annotated[str, Query(max_length=200)] = "",
    failed_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
) -> KnowledgeSnapshot:
    response.headers["Cache-Control"] = "no-store"
    try:
        return KnowledgeOperations(deps.knowledge_service.store).snapshot(
            base_id=str(base_id) if base_id else None,
            status=status,
            text=text,
            failed_only=failed_only,
            limit=limit,
            offset=offset,
        )
    except KnowledgeError as error:
        if error.code == "BASE_NOT_FOUND":
            raise HTTPException(404, detail={"code": "BASE_NOT_FOUND"}) from None
        raise HTTPException(503, detail={"code": "KNOWLEDGE_MONITOR_UNAVAILABLE"}) from None
    except (OSError, ValueError, sqlite3.Error):
        raise HTTPException(503, detail={"code": "KNOWLEDGE_MONITOR_UNAVAILABLE"}) from None
