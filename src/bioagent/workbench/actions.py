"""Strict, non-executable actions emitted by the conversation model."""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from bioagent.services.research import ResearchPlan
from bioagent.workbench.workflow_actions import PlanWorkflowAction
from bioagent.workflows.constraints import ToolConstraint


class _Action(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AnswerAction(_Action):
    kind: Literal["answer"]
    text: str = Field(min_length=1, max_length=16 * 1024)


class KnowledgeAskAction(_Action):
    """The server chooses the frozen scope; the model can only supply a question."""

    kind: Literal["knowledge_ask"]
    question: str = Field(min_length=1, max_length=4096)


class ClarifyAction(_Action):
    kind: Literal["clarify"]
    question: str = Field(min_length=1, max_length=4096)


class PlanAnalysisAction(_Action):
    kind: Literal["plan_analysis"]
    dataset_id: UUID
    goal: str = Field(min_length=1, max_length=4000)
    tool_constraint: ToolConstraint | None = None


class GeoLookupAction(_Action):
    """A model may name one accession, never a URL or download destination."""

    kind: Literal["geo_lookup"]
    accession: str = Field(pattern=r"^GSE[1-9][0-9]*$", max_length=32)


class DatasetSearchAction(_Action):
    """Search GEO using business filters only; discovery remains user-selected."""

    kind: Literal["dataset_search"]
    text: str = Field(min_length=2, max_length=256, strict=True)
    organism: str | None = Field(default=None, max_length=128, strict=True)
    tissue: str | None = Field(default=None, max_length=128, strict=True)
    technology: str | None = Field(default=None, max_length=128, strict=True)


class GeoImportAction(_Action):
    """Request one discovered candidate under the current user's data selection."""

    kind: Literal["geo_import"]
    source_id: UUID
    candidate_id: UUID
    revision: int = Field(ge=1, strict=True)


class PlanResearchAction(_Action):
    kind: Literal["plan_research"]
    plan: ResearchPlan
    goal: str = Field(min_length=1, max_length=4000)
    rationale: str = Field(min_length=1, max_length=4000)
    files: dict[str, UUID] = Field(max_length=8)
    mapped_import_id: UUID | None = None
    sample_groups: dict[str, str] = Field(default_factory=dict, max_length=200)


class McpCallAction(_Action):
    """A namespaced MCP call; arguments remain untrusted JSON data."""

    kind: Literal["mcp_call"]
    tool_name: str = Field(min_length=1, max_length=512)
    arguments: dict[str, object] = Field(default_factory=dict)


class LoadSkillAction(_Action):
    """Load one explicitly enabled Skill snapshot into the current turn."""

    kind: Literal["load_skill"]
    skill_id: UUID


class ReadContextAction(_Action):
    kind: Literal["read_context_record"]
    message_id: UUID | None = None
    evidence_id: UUID | None = None
    field: Literal["content", "tool_calls", "observations"] = "content"
    continuation: str | None = Field(default=None, max_length=1024)

    @model_validator(mode="after")
    def one_reference(self) -> Self:
        if (self.message_id is None) == (self.evidence_id is None):
            raise ValueError("CONTEXT_REFERENCE_REQUIRED")
        return self


AssistantAction = Annotated[
    AnswerAction
    | KnowledgeAskAction
    | ClarifyAction
    | PlanAnalysisAction
    | PlanWorkflowAction
    | GeoLookupAction
    | DatasetSearchAction
    | GeoImportAction
    | PlanResearchAction
    | McpCallAction
    | LoadSkillAction
    | ReadContextAction,
    Field(discriminator="kind"),
]
_ACTION_ADAPTER: TypeAdapter[AssistantAction] = TypeAdapter(AssistantAction)


def parse_action(
    value: object,
) -> (
    AnswerAction
    | KnowledgeAskAction
    | ClarifyAction
    | PlanAnalysisAction
    | PlanWorkflowAction
    | GeoLookupAction
    | DatasetSearchAction
    | GeoImportAction
    | PlanResearchAction
    | McpCallAction
    | LoadSkillAction
    | ReadContextAction
):
    return _ACTION_ADAPTER.validate_python(value)
