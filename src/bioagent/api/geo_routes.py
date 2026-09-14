"""GEO discovery/import HTTP boundary; it accepts IDs, never file URLs or paths."""

from hashlib import sha256
from hmac import compare_digest, new
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.geo.client import normalize_accession
from bioagent.geo.models import SourceSelection
from bioagent.geo.search_service import GeoSearchServiceError
from bioagent.geo.service import GeoServiceError
from bioagent.retrieval.contracts import DatasetSearchQuery

router = APIRouter(prefix="/api/v1/geo")
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]
_SEARCH_OWNER_COOKIE = "bioagent_geo_search_owner"


class SourceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accession: str = Field(min_length=1, max_length=32)


class ImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidate_id: UUID
    revision: int = Field(ge=1, strict=True)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(min_length=2, max_length=256)
    provider: str = Field(default="geo", pattern="^geo$")
    organism: str | None = Field(default=None, max_length=128)
    tissue: str | None = Field(default=None, max_length=128)
    technology: str | None = Field(default=None, max_length=128)
    page_size: int = Field(default=10, ge=1, le=20)

    def query(self) -> DatasetSearchQuery:
        return DatasetSearchQuery(**self.model_dump())


class SearchPageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    page_token: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1)


class SearchSelectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    accession: str = Field(min_length=1, max_length=32)
    revision: int = Field(ge=1)


@router.post("/searches", status_code=status.HTTP_202_ACCEPTED)
def create_search(
    payload: SearchRequest, request: Request, response: Response, deps: Deps
) -> dict[str, object]:
    try:
        conversation_id, turn_id = deps.geo_api_owner()
        created = deps.geo_search_service.create(payload.query(), conversation_id, turn_id)
        response.set_cookie(
            _SEARCH_OWNER_COOKIE,
            _sign_search_owner(deps.geo_search_owner_secret, conversation_id, turn_id),
            httponly=True,
            samesite="strict",
        )
        return created
    except (GeoSearchServiceError, GeoServiceError) as error:
        raise _http_error(error) from error


@router.get("/searches/{search_id}")
def get_search(search_id: UUID, request: Request, deps: Deps) -> dict[str, object]:
    try:
        _require_search_owner(search_id, request, deps)
        return deps.geo_search_service.get(search_id)
    except (GeoSearchServiceError, GeoServiceError) as error:
        raise _http_error(error) from error


@router.post("/searches/{search_id}/pages", status_code=status.HTTP_202_ACCEPTED)
def next_search_page(
    search_id: UUID, payload: SearchPageRequest, request: Request, deps: Deps
) -> dict[str, object]:
    try:
        _require_search_owner(search_id, request, deps)
        return deps.geo_search_service.next_page(search_id, payload.page_token, payload.revision)
    except (GeoSearchServiceError, GeoServiceError) as error:
        raise _http_error(error) from error


@router.post("/searches/{search_id}/selection", status_code=status.HTTP_202_ACCEPTED)
def select_search_result(
    search_id: UUID, payload: SearchSelectionRequest, request: Request, deps: Deps
) -> dict[str, object]:
    try:
        _require_search_owner(search_id, request, deps)
        return deps.geo_search_service.select(
            search_id, normalize_accession(payload.accession), payload.revision
        )
    except (GeoSearchServiceError, GeoServiceError) as error:
        raise _http_error(error) from error
    except ValueError as error:
        raise _http_error(GeoSearchServiceError("GEO_SEARCH_ACCESSION_INVALID")) from error


@router.post("/searches/{search_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_search(search_id: UUID, request: Request, deps: Deps) -> dict[str, object]:
    try:
        _require_search_owner(search_id, request, deps)
        return deps.geo_search_service.cancel(search_id)
    except (GeoSearchServiceError, GeoServiceError) as error:
        raise _http_error(error) from error


@router.post("/sources", status_code=status.HTTP_202_ACCEPTED)
def create_source(payload: SourceRequest, deps: Deps) -> dict[str, object]:
    try:
        accession = normalize_accession(payload.accession)
        conversation_id, turn_id = deps.geo_api_owner()
        return _public_source(
            deps.geo_service.create_source(
                accession, conversation_id=conversation_id, turn_id=turn_id
            )
        )
    except GeoServiceError as error:
        raise _http_error(error) from error
    except ValueError as error:
        raise _http_error(GeoServiceError("GEO_ACCESSION_INVALID")) from error


@router.get("/sources/{source_id}")
def get_source(source_id: UUID, deps: Deps) -> dict[str, object]:
    try:
        return _public_source(deps.geo_service.get_source(source_id))
    except GeoServiceError as error:
        raise _http_error(error) from error


@router.post("/sources/{source_id}/imports", status_code=status.HTTP_202_ACCEPTED)
def create_import(source_id: UUID, payload: ImportRequest, deps: Deps) -> dict[str, object]:
    try:
        imported = deps.geo_service.request_import(
            source_id, payload.candidate_id, payload.revision
        )
        return _public_import(imported)
    except GeoServiceError as error:
        raise _http_error(error) from error


@router.get("/imports/{import_id}")
def get_import(import_id: UUID, deps: Deps) -> dict[str, object]:
    try:
        return _public_import(deps.geo_service.get_import(import_id))
    except GeoServiceError as error:
        raise _http_error(error) from error


@router.post("/imports/{import_id}/selection", status_code=status.HTTP_202_ACCEPTED)
def select_mapping(import_id: UUID, payload: SourceSelection, deps: Deps) -> dict[str, object]:
    try:
        return _public_import(deps.geo_service.submit_selection(import_id, payload))
    except GeoServiceError as error:
        raise _http_error(error) from error


@router.post("/imports/{import_id}/cancel", status_code=status.HTTP_202_ACCEPTED)
def cancel_import(import_id: UUID, deps: Deps) -> dict[str, object]:
    try:
        return _public_import(deps.geo_service.cancel(import_id))
    except GeoServiceError as error:
        raise _http_error(error) from error


def _public_source(value: dict[str, object]) -> dict[str, object]:
    return dict(value)


def _public_import(value: dict[str, object]) -> dict[str, object]:
    # Temporary paths belong to the service only and must not become an API capability.
    return {key: item for key, item in value.items() if key not in {"raw_path", "selection"}}


def _require_search_owner(search_id: UUID, request: Request, deps: DependencyContainer) -> None:
    owner = _search_owner(request, deps.geo_search_owner_secret)
    if owner is None or not deps.geo_search_service.owns(search_id, *owner):
        raise GeoSearchServiceError("GEO_SEARCH_NOT_FOUND")


def _sign_search_owner(secret: str, conversation_id: str, turn_id: str) -> str:
    payload = f"{conversation_id}.{turn_id}"
    signature = new(secret.encode("utf-8"), payload.encode("ascii"), sha256).hexdigest()
    return f"{payload}.{signature}"


def _search_owner(request: Request, secret: str) -> tuple[str, str] | None:
    encoded = request.cookies.get(_SEARCH_OWNER_COOKIE)
    if not isinstance(encoded, str):
        return None
    try:
        conversation_id, turn_id, signature = encoded.split(".")
        expected = _sign_search_owner(secret, conversation_id, turn_id).rsplit(".", maxsplit=1)[1]
        UUID(conversation_id)
        UUID(turn_id)
    except (AttributeError, TypeError, ValueError):
        return None
    if not compare_digest(signature, expected):
        return None
    return conversation_id, turn_id


def _http_error(error: GeoServiceError | GeoSearchServiceError) -> Exception:
    from fastapi import HTTPException

    codes = {
        "GEO_SOURCE_NOT_FOUND": 404,
        "GEO_IMPORT_NOT_FOUND": 404,
        "GEO_CANDIDATE_NOT_FOUND": 404,
        "SOURCE_SELECTION_CONFLICT": 409,
        "SOURCE_CHANGED": 409,
        "GEO_SOURCE_NOT_READY": 409,
        "GEO_QUEUE_FULL": 429,
        "GEO_SEARCH_NOT_FOUND": 404,
        "GEO_SEARCH_ACCESSION_NOT_FOUND": 404,
        "GEO_SEARCH_REVISION_CONFLICT": 409,
        "GEO_SEARCH_NOT_SELECTABLE": 409,
        "GEO_SEARCH_QUEUE_FULL": 429,
        "GEO_SEARCH_SERVICE_CLOSED": 503,
    }
    return HTTPException(status_code=codes.get(error.code, 422), detail={"code": error.code})
