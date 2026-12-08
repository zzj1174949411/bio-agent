"""Bounded metadata discovery. Never send generation/probe requests."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from bioagent.models.profiles import ModelError
from bioagent.models.store import ModelProfileStore


class ModelCandidate(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)
    id: str = Field(min_length=1, max_length=256)
    display_name: str = Field(min_length=1, max_length=256)
    context_window: int | None = Field(default=None, ge=1, le=2147483647, strict=True)
    max_output_tokens: int | None = Field(default=None, ge=1, le=2147483647, strict=True)
    tools_supported: bool | None = None
    reasoning_supported: bool | None = None
    json_schema_supported: bool | None = None

    @field_validator("id", "display_name")
    @classmethod
    def safe_identifier(cls, value: str) -> str:
        if not value.strip() or any(ord(c) < 32 for c in value):
            raise ValueError("MODEL_CATALOG_INVALID")
        return value.strip()


def normalize(body: Any, provider: str) -> list[dict[str, Any]]:
    if not isinstance(body, dict) or body.get("has_more") is True:
        raise ModelError("MODEL_CATALOG_INVALID")
    entries = body.get("models" if provider == "ollama" else "data")
    if not isinstance(entries, list):
        raise ModelError("MODEL_CATALOG_INVALID")
    if len(entries) > 1000:
        raise ModelError("MODEL_CATALOG_TOO_LARGE")
    items: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ModelError("MODEL_CATALOG_INVALID")
        identity = (
            entry.get("name") or entry.get("model") if provider == "ollama" else entry.get("id")
        )
        # Only explicitly declared, normalized capability fields are retained.
        candidate = ModelCandidate.model_validate(
            {
                "id": identity,
                "display_name": entry.get("name") or identity,
                **{
                    k: entry[k]
                    for k in (
                        "context_window",
                        "max_output_tokens",
                        "tools_supported",
                        "reasoning_supported",
                        "json_schema_supported",
                    )
                    if k in entry
                },
            }
        )
        items.setdefault(candidate.id, candidate.model_dump(mode="json"))
    return list(items.values())


async def refresh_catalog(
    store: ModelProfileStore,
    identity: UUID,
    revision: int,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    try:
        async with asyncio.timeout(10):
            connection, credential = await asyncio.to_thread(
                store.connections.request_config, identity, revision
            )
            headers = {"accept": "application/json"}
            if credential is not None:
                headers["authorization"] = "Bearer " + credential.get_secret_value()
            base = connection.base_url.rstrip("/")
            url = (
                (base[:-4] if base.endswith("/api") else base) + "/api/tags"
                if connection.provider == "ollama"
                else base + "/models"
            )
            async with (
                httpx.AsyncClient(
                    timeout=10, follow_redirects=False, trust_env=False, transport=transport
                ) as client,
                client.stream("GET", url, headers=headers) as response,
            ):
                if 300 <= response.status_code < 400:
                    raise ModelError("MODEL_CATALOG_REDIRECT")
                if response.status_code in {401, 403}:
                    raise ModelError("MODEL_AUTH_FAILED")
                if response.status_code in {404, 405}:
                    raise ModelError("MODEL_CATALOG_UNSUPPORTED")
                if response.status_code != 200:
                    raise ModelError("MODEL_CATALOG_UNAVAILABLE")
                raw = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    if len(raw) + len(chunk) > 1048576:
                        raise ModelError("MODEL_CATALOG_TOO_LARGE")
                    raw.extend(chunk)
                if len(raw) > 1048576:
                    raise ModelError("MODEL_CATALOG_TOO_LARGE")
                items = normalize(json.loads(raw), connection.provider)
    except ModelError:
        raise
    except (TimeoutError, httpx.TimeoutException):
        raise ModelError("MODEL_CATALOG_TIMEOUT") from None
    except httpx.HTTPError:
        raise ModelError("MODEL_CATALOG_UNAVAILABLE") from None
    except (ValueError, TypeError, ValidationError):
        raise ModelError("MODEL_CATALOG_INVALID") from None
    result = {
        "items": items,
        "connection_revision": revision,
        "observed_at": datetime.now(UTC).isoformat(),
    }
    store.connections.save_catalog(identity, revision, result)
    return result
