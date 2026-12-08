"""Article fields are user text, independent of immutable source revisions."""

from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

ShortAuthor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
ReadingStatus = Literal["unread", "reading", "read"]


class ArticleFields(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None
    authors: tuple[ShortAuthor, ...] = Field(default=(), max_length=100)
    doi: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    year: Annotated[StrictInt, Field(ge=1000, le=9999)] | None = None
    tags: tuple[Tag, ...] = Field(default=(), max_length=32)
    reading_status: ReadingStatus = "unread"
    favorite: StrictBool = False

    @field_validator("title", "doi")
    @classmethod
    def normalize_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        if not value:
            return None
        if info.field_name == "doi":
            value = value.lower()
            for prefix in (
                "https://doi.org/",
                "http://doi.org/",
                "https://dx.doi.org/",
                "http://dx.doi.org/",
                "doi:",
            ):
                if value.startswith(prefix):
                    value = value[len(prefix) :].strip()
                    break
        return value or None

    @field_validator("tags")
    @classmethod
    def unique_tags(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        seen: set[str] = set()
        result = []
        for value in values:
            if value.casefold() not in seen:
                seen.add(value.casefold())
                result.append(value)
        return tuple(result)


class MetadataUpdate(ArticleFields):
    expected_revision: Annotated[StrictInt, Field(ge=0)]


class ArticleMetadata(ArticleFields):
    revision: int = 0
    updated_at: str | None = None


class ArticleRecord(BaseModel):
    id: str
    base_id: str
    filename: str
    created_at: str
    metadata: ArticleMetadata
    duplicate_doi: bool


class ArticlePage(BaseModel):
    items: list[ArticleRecord]
    total: int
    limit: int
    offset: int


class NoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["personal"] = "personal"
    body: str = Field(max_length=16000)


class NoteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    body: str = Field(max_length=16000)
    expected_revision: Annotated[StrictInt, Field(ge=1)]


class NoteRecord(BaseModel):
    kind: Literal["personal", "source_comment", "research"]
    body: str
    source_status: Literal["none", "valid", "stale"] = "none"
    source_content: dict[str, Any] | None = None
    source_reference: dict[str, Any] | None = None
    id: str
    base_id: str
    document_id: str
    revision: int
    created_at: str
    updated_at: str


class NotePage(BaseModel):
    items: list[NoteRecord]
    total: int
    limit: int
    offset: int
