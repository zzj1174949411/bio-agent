"""Atomic, schema-checked persistence for GEO keyword searches."""

from __future__ import annotations

import json
import os
from enum import StrEnum
from pathlib import Path
from threading import RLock
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from bioagent.retrieval.contracts import DatasetSearchHit, DatasetSearchQuery


class GeoSearchRepositoryError(ValueError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class GeoSearchStatus(StrEnum):
    QUEUED = "QUEUED"
    SEARCHING = "SEARCHING"
    AWAITING_SELECTION = "AWAITING_SELECTION"
    SELECTED = "SELECTED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class GeoSearchRecord(BaseModel):
    """The complete internal snapshot; tokens/context never leave this boundary."""

    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")

    schema_version: Literal[1] = 1
    id: UUID
    status: GeoSearchStatus
    revision: int = Field(ge=1, strict=True)
    query: DatasetSearchQuery
    query_hash: str = Field(pattern=r"^[0-9a-f]{64}$", strict=True)
    items: tuple[DatasetSearchHit, ...] = ()
    total: int = Field(default=0, ge=0, le=100, strict=True)
    next_page_token: str | None = Field(default=None, max_length=128, strict=True)
    issued_tokens: dict[str, int] = Field(default_factory=dict)
    conversation_id: UUID
    turn_id: UUID
    owner_token_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$", strict=True
    )
    source_id: str | None = Field(default=None, max_length=64, strict=True)
    error_code: str | None = Field(default=None, max_length=128, strict=True)

    @model_validator(mode="after")
    def verifies_internal_invariants(self) -> GeoSearchRecord:
        if self.query_hash != self.query.query_hash:
            raise ValueError("query hash mismatch")
        if len(self.items) > 100 or len({item.source_id for item in self.items}) != len(self.items):
            raise ValueError("invalid search snapshot")
        if self.status is GeoSearchStatus.SELECTED and self.source_id is None:
            raise ValueError("selected search must have a source ID")
        if self.status is not GeoSearchStatus.SELECTED and self.source_id is not None:
            raise ValueError("only selected search may have a source ID")
        for token, offset in self.issued_tokens.items():
            if not token or len(token) > 128 or offset < 0 or offset >= 100:
                raise ValueError("invalid issued page token")
        return self


class GeoSearchRepository:
    """Each search owns `data/searches/<uuid>/search.json` and no shared mutable file."""

    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()

    def write(self, record: GeoSearchRecord) -> None:
        path = self._path(record.id)
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".json.part")
            temporary.write_text(
                record.model_dump_json(by_alias=False, exclude_none=True), encoding="utf-8"
            )
            os.replace(temporary, path)

    def read(self, identity: UUID | str) -> GeoSearchRecord:
        parsed = _uuid(identity)
        path = self._path(parsed)
        with self._lock:
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                record = GeoSearchRecord.model_validate(payload)
            except FileNotFoundError:
                raise
            except (OSError, TypeError, ValueError, json.JSONDecodeError, ValidationError) as error:
                raise GeoSearchRepositoryError("GEO_SEARCH_STATE_INVALID") from error
        if record.id != parsed:
            raise GeoSearchRepositoryError("GEO_SEARCH_STATE_INVALID")
        return record

    def list(self) -> tuple[GeoSearchRecord, ...]:
        with self._lock:
            paths = tuple(
                sorted(self._root.glob("*/search.json"), key=lambda item: item.parent.name)
            )
        return tuple(self.read(path.parent.name) for path in paths)

    def _path(self, identity: UUID) -> Path:
        path = (self._root / str(identity) / "search.json").resolve()
        if self._root not in path.parents:
            raise GeoSearchRepositoryError("GEO_SEARCH_STATE_INVALID")
        return path


def _uuid(value: UUID | str) -> UUID:
    try:
        parsed = value if isinstance(value, UUID) else UUID(value)
    except (AttributeError, TypeError, ValueError) as error:
        raise GeoSearchRepositoryError("GEO_SEARCH_NOT_FOUND") from error
    if parsed.version != 4:
        raise GeoSearchRepositoryError("GEO_SEARCH_NOT_FOUND")
    return parsed


__all__ = [
    "GeoSearchRecord",
    "GeoSearchRepository",
    "GeoSearchRepositoryError",
    "GeoSearchStatus",
]
