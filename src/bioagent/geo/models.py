"""Immutable, source-attributed GEO discovery records."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GeoRecord(BaseModel):
    """Strict records keep untrusted GEO text as data, not instructions."""

    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class DataKind(StrEnum):
    RAW_COUNTS = "RAW_COUNTS"
    NORMALIZED = "NORMALIZED"
    UNKNOWN = "UNKNOWN"
    UNSUPPORTED = "UNSUPPORTED"


class Compression(StrEnum):
    NONE = "NONE"
    GZIP = "GZIP"


class GeoField(GeoRecord):
    name: str = Field(min_length=1)
    value: str
    origin: str = Field(min_length=1)


class GeoSample(GeoRecord):
    accession: str = Field(pattern=r"^GSM[1-9][0-9]*$")
    title: str | None = None
    organism: str | None = None
    platform: str | None = None
    characteristics: tuple[GeoField, ...] = ()
    fields: tuple[GeoField, ...] = ()


class GeoCandidate(GeoRecord):
    id: UUID
    source_id: UUID
    accession: str = Field(pattern=r"^GSE[1-9][0-9]*$")
    url: str = Field(min_length=1, max_length=4096)
    file_name: str = Field(min_length=1, max_length=1024)
    size_bytes: int | None = Field(default=None, ge=0)
    data_kind: DataKind
    evidence: tuple[str, ...] = Field(min_length=1)
    compression: Compression


class GeoSource(GeoRecord):
    id: UUID
    accession: str = Field(pattern=r"^GSE[1-9][0-9]*$")
    title: str | None = None
    organisms: tuple[str, ...] = ()
    platforms: tuple[str, ...] = ()
    samples: tuple[GeoSample, ...] = ()
    candidates: tuple[GeoCandidate, ...] = ()
    retrieved_at: datetime
    fields: tuple[GeoField, ...] = ()
    warnings: tuple[str, ...] = ()
    error_code: str | None = None
    reasons: tuple[str, ...] = ()

    @property
    def importable_candidates(self) -> tuple[GeoCandidate, ...]:
        return tuple(
            candidate
            for candidate in self.candidates
            if candidate.data_kind in {DataKind.RAW_COUNTS, DataKind.UNKNOWN}
        )
