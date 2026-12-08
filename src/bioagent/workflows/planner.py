"""Resolve a chat proposal against user intent and conversation-owned references."""

import re
from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from uuid import UUID

from bioagent.workbench.models import Message, Turn, WorkbenchError
from bioagent.workbench.workflow_actions import PlanWorkflowAction
from bioagent.workflows.constraints import ToolConstraint, requested_tool
from bioagent.workflows.models import DatasetInput, WorkflowConflict, WorkflowRun
from bioagent.workflows.service import WorkflowService

_WORKFLOW = re.compile(
    r"工作流|分析流程|多步骤|分步骤|全文复现|复现(?:这篇|论文|文章)|"
    r"(?:请|帮我|开始|完整)\s*复现|\bworkflow\b|\breproduce\b",
    re.IGNORECASE,
)
_AMEND = re.compile(r"修改|调整|改用|换成|重做|\brevise\b|\bchange\b", re.IGNORECASE)


def wants_workflow(text: str) -> bool:
    return _WORKFLOW.search(text) is not None


def _explicit_choice(messages: Iterable[Message]) -> ToolConstraint | None:
    for message in sorted(messages, key=lambda item: item.updated_at, reverse=True):
        choice = requested_tool(message.content)
        if choice is not None:
            return choice
    return None


class WorkflowPlanner:
    def __init__(self, service: WorkflowService) -> None:
        self.service = service

    def propose(
        self, turn: Turn, action: PlanWorkflowAction, messages: tuple[Message, ...], *,
        publication: Callable[[], AbstractContextManager[None]] | None = None,
    ) -> WorkflowRun:
        user_messages = tuple(message for message in messages if message.role == "user")
        own_turn = tuple(message for message in user_messages if message.turn_id == turn.id)
        datasets = {key for message in user_messages for key in message.dataset_ids}
        evidence = set(turn.frozen_evidence_bundle_ids)
        if publication is not None and turn.derived_method_evidence_id is not None:
            evidence.add(turn.derived_method_evidence_id)
        explicit = _explicit_choice(own_turn)
        latest = self.service.store.latest(turn.conversation_id)
        previous = {}
        if action.workflow_id is not None:
            if latest is None or latest.id != action.workflow_id:
                raise WorkbenchError("WORKFLOW_NOT_FOUND")
            if action.revision != latest.revision:
                raise WorkflowConflict("WORKFLOW_REVISION_CONFLICT")
            if not any(_AMEND.search(message.content) for message in own_turn):
                raise WorkbenchError("WORKFLOW_AMENDMENT_NOT_REQUESTED")
            previous = {entry.step.id: entry.step for entry in latest.plan.steps}
        steps = []
        for step in action.draft.steps:
            prior = previous.get(step.id)
            if (
                isinstance(step.input, DatasetInput) and step.input.dataset_id not in datasets
                and (prior is None or step.input != prior.input)
            ):
                raise WorkbenchError("DATASET_NOT_SELECTED")
            inherited = prior.tool.method_evidence if prior is not None else ()
            evidence_refs = step.tool.method_evidence or inherited
            if not set(evidence_refs).issubset(evidence.union(inherited)):
                raise WorkbenchError("METHOD_EVIDENCE_NOT_SELECTED")
            choice = explicit or (prior.tool if prior is not None else step.tool)
            steps.append(step.model_copy(update={
                "tool": choice.model_copy(update={"method_evidence": evidence_refs}),
            }))
        draft = action.draft.model_copy(update={"steps": tuple(steps)})
        if publication is not None and not any(
            evidence.intersection(step.tool.method_evidence) for step in draft.steps
        ):
            raise WorkbenchError("METHOD_EVIDENCE_NOT_SELECTED")
        if action.workflow_id is not None and action.revision is not None:
            return self.service.revise(
                action.workflow_id, action.revision, draft, publication=publication,
            )
        if latest is not None and latest.status in {"APPROVED", "RUNNING", "NEEDS_REVIEW"}:
            raise WorkflowConflict("WORKFLOW_ACTIVE_OR_UNKNOWN")
        return self.service.create(
            draft, conversation_id=turn.conversation_id, publication=publication,
        )

    def context(self, conversation: UUID) -> dict[str, object] | None:
        latest = self.service.store.latest(conversation)
        if latest is None:
            return None
        return {
            "id": str(latest.id), "revision": latest.revision, "status": latest.status,
            "title": latest.title,
            "steps": [
                {
                    "id": prepared.step.id, "tool": prepared.tool_id,
                    "state": run.state, "depends_on": prepared.step.depends_on,
                    "comparison": prepared.step.comparison.model_dump(mode="json"),
                    "artifacts": [item.model_dump(mode="json") for item in run.artifacts],
                }
                for prepared, run in zip(latest.plan.steps, latest.steps, strict=True)
            ],
        }
