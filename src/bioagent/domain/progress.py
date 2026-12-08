"""Read-only operation progress with actual execution timestamps."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


class ProgressStep(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    title: str = Field(min_length=1, max_length=300)
    state: Literal[
        "PENDING", "STARTING", "RUNNING", "COMPLETED", "FAILED", "CANCELLED",
        "INTERRUPTED", "NEEDS_REVIEW",
    ] = "PENDING"
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @field_validator("started_at", "finished_at")
    @classmethod
    def timezone_required(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value


class TaskProgress(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    steps: tuple[ProgressStep, ...] = Field(min_length=1, max_length=32)
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def completed_steps(self) -> int:
        return sum(step.state == "COMPLETED" for step in self.steps)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_steps(self) -> int:
        return len(self.steps)
