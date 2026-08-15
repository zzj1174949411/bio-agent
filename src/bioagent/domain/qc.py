from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue


class QCStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


class QCIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    status: QCStatus
    message: str = Field(min_length=1)
    evidence: dict[str, JsonValue] = Field(default_factory=dict)


class QCReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: QCStatus
    issues: list[QCIssue] = Field(default_factory=list)
