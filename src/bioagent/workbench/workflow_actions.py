"""Chat can propose a workflow or a revision without approving either."""

from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from bioagent.workflows.models import WorkflowDraft


class PlanWorkflowAction(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: Literal["plan_workflow"]
    draft: WorkflowDraft
    workflow_id: UUID | None = None
    revision: int | None = Field(default=None, ge=1, strict=True)

    @model_validator(mode="after")
    def pair_revision_with_id(self) -> Self:
        if (self.workflow_id is None) != (self.revision is None):
            raise ValueError("a workflow amendment requires ID and revision")
        return self


def planning_tool() -> dict[str, object]:
    schema = PlanWorkflowAction.model_json_schema()
    schema["properties"].pop("kind")
    schema["required"].remove("kind")
    return {
        "type": "function",
        "function": {
            "name": "plan_workflow",
            "description": (
                "Propose an approval-gated multistep analysis using selected datasets. "
                "Pass workflow_id and revision only to propose an explicitly requested amendment. "
                "The installed workflow executor supports two-group raw-count DESeq2."
            ),
            "parameters": schema,
        },
    }
