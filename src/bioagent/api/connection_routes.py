"""Shared service connections and their enabled model variants."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from bioagent.api.dependencies import DependencyContainer, get_dependencies
from bioagent.models.discovery import refresh_catalog

router = APIRouter(prefix="/api/v1/model-connections")
Deps = Annotated[DependencyContainer, Depends(get_dependencies)]
Provider = Literal["auto", "openai_compatible", "deepseek", "ollama"]


class CreateConnection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=80)
    provider: Provider = "auto"
    base_url: str = Field(min_length=1, max_length=2048)


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1, strict=True)


class UpdateConnection(Revision):
    label: str | None = Field(default=None, min_length=1, max_length=80)
    provider: Provider | None = None
    base_url: str | None = Field(default=None, min_length=1, max_length=2048)


class Credential(Revision):
    key: SecretStr = Field(min_length=1, max_length=8192)


class EnableModel(Revision):
    model: str = Field(min_length=1, max_length=256)
    label: str | None = Field(default=None, min_length=1, max_length=80)
    structured_method: Literal["function_calling", "json_schema"] = "function_calling"
    thinking: Literal["default", "disabled"] = "default"


@router.get("")
def connections(deps: Deps) -> dict[str, object]:
    store = deps.model_profiles.connections
    return {"items": [store.public(c) for c in store.list()]}


@router.post("", status_code=201)
def create(payload: CreateConnection, deps: Deps) -> dict[str, object]:
    store = deps.model_profiles.connections
    return store.public(store.create(**payload.model_dump()))


@router.patch("/{identity}")
def update(identity: UUID, payload: UpdateConnection, deps: Deps) -> dict[str, object]:
    store = deps.model_profiles.connections
    changes = payload.model_dump(exclude={"expected_revision"}, exclude_unset=True)
    return store.public(
        store.update(identity, expected_revision=payload.expected_revision, **changes)
    )


@router.delete("/{identity}", status_code=204)
def delete(identity: UUID, deps: Deps, expected_revision: int = Query(ge=1)) -> Response:
    deps.model_profiles.connections.delete(identity, expected_revision=expected_revision)
    return Response(status_code=204)


@router.put("/{identity}/credential")
def credential(identity: UUID, payload: Credential, deps: Deps) -> dict[str, object]:
    store = deps.model_profiles.connections
    return store.public(
        store.set_credential(identity, payload.key, expected_revision=payload.expected_revision)
    )


@router.delete("/{identity}/credential")
def clear_credential(
    identity: UUID, deps: Deps, expected_revision: int = Query(ge=1)
) -> dict[str, object]:
    store = deps.model_profiles.connections
    return store.public(store.set_credential(identity, None, expected_revision=expected_revision))


@router.post("/{identity}/discover")
async def discover(identity: UUID, payload: Revision, deps: Deps) -> dict[str, object]:
    return await refresh_catalog(deps.model_profiles, identity, payload.expected_revision)


@router.get("/{identity}/catalog")
def catalog(identity: UUID, deps: Deps) -> dict[str, object]:
    store = deps.model_profiles.connections
    return store.catalog(identity) or {
        "items": [],
        "observed_at": None,
        "connection_revision": store.get(identity).revision,
    }


@router.post("/{identity}/models", status_code=201)
def enable_model(identity: UUID, payload: EnableModel, deps: Deps) -> dict[str, object]:
    store = deps.model_profiles
    return store.public(store.add_model(identity, **payload.model_dump()))
