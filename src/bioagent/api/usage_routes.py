"""Local usage reporting and explicit, immutable price versions."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.control_center.usage import PriceInput, Source, Status

router = APIRouter()
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]
Rate = Annotated[Decimal, Field(ge=0, le=1000000, max_digits=18, decimal_places=8)]


class PriceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: UUID
    expected_revision: int = Field(ge=1, strict=True)
    currency: Literal["CNY", "USD"]
    input_per_million: Rate
    output_per_million: Rate
    cached_per_million: Rate | None = None


@router.get("/usage")
def usage(
    deps: Deps,
    source: Source | None = None,
    profile_id: UUID | None = None,
    status: Status | None = None,
    project_id: UUID | None = None,
    task_id: UUID | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    if any(d is not None and d.tzinfo is None for d in (since, until)) or (
        since is not None and until is not None and since > until
    ):
        raise HTTPException(422, detail={"code": "USAGE_TIME_RANGE_INVALID"})
    return deps.usage.query(
        source=source,
        profile_id=str(profile_id) if profile_id else None,
        status=status,
        project_id=str(project_id) if project_id else None,
        task_id=str(task_id) if task_id else None,
        since=since,
        until=until,
        limit=limit,
        offset=offset,
    )


@router.get("/prices")
def prices(deps: Deps) -> dict[str, Any]:
    return {"items": deps.usage.prices()}


@router.post("/prices", status_code=201)
def create_price(payload: PriceRequest, deps: Deps) -> dict[str, Any]:
    profile = deps.model_profiles.get(payload.profile_id)
    if profile.revision != payload.expected_revision:
        raise HTTPException(409, detail={"code": "MODEL_REVISION_CONFLICT"})
    values = payload.model_dump(exclude={"expected_revision"})
    return deps.usage.add_price(
        PriceInput(
            **values,
            provider=profile.provider,
            model=profile.model,
            base_url=profile.base_url,
            revision=profile.revision,
        )
    )
