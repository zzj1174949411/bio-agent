"""Deterministic Agent routing over one optional TypeSafe decision."""

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from bioagent.control_center.usage import Status, UsageStore
from bioagent.models.jev import (
    JEV_ENDPOINT,
    MAX_MESSAGE_BYTES,
    QUESTION_VERSION,
    JevClient,
    JevError,
    JevResult,
)
from bioagent.models.jev_config import FrozenJevSettings, JevSettingsStore
from bioagent.workbench.models import Message, Route, Turn, TurnRouting, TurnStatus
from bioagent.workbench.store import WorkbenchStore
from bioagent.workflows.constraints import requested_tool
from bioagent.workflows.planner import wants_workflow

POLICY_VERSION = "bioagent-routing-v1"
ROUTING_PROFILE = uuid5(NAMESPACE_URL, f"{JEV_ENDPOINT}/bioagent-route")
StreamMode = Literal["legacy", "plain", "memory", "execution", "evidence_workflow"]

_PLAN_DIRECTIVE = re.compile(
    r"(?:生成|草拟|创建|拟定|制定|准备|修改|调整|更新|开始|运行|执行|复现|做|给我)"
    r"[^。！？\n]{0,30}(?:分析计划|分析方案|分析流程|工作流|论文流程)"
    r"|\b(?:draft|create|prepare|plan|propose|revise|update|run|reproduce)\b"
    r"[^.!?\n]{0,60}\b(?:plan|workflow)\b",
    re.IGNORECASE,
)
_EDUCATIONAL = re.compile(r"^\s*(?:怎样|怎么|如何|how\b|what\b|explain\b)", re.IGNORECASE)


def explicit_plan(question: str) -> bool:
    return not _EDUCATIONAL.match(question) and bool(_PLAN_DIRECTIVE.search(question))


@dataclass(frozen=True)
class RouteInputs:
    turn: Turn
    user: Message
    prior_chat: bool
    workflows: bool
    active_geo_selection: bool = False

    @property
    def selected_evidence(self) -> bool:
        return bool(self.turn.frozen_evidence_bundle_ids)

    @property
    def selected_sources(self) -> bool:
        return self.selected_evidence or bool(self.turn.knowledge_base_ids)

    @property
    def ready_sources(self) -> bool:
        return self.selected_evidence or bool(
            self.turn.knowledge_revisions
            or any(snapshot.page_ids for snapshot in self.turn.knowledge_wiki_snapshot)
        )

    def state(self) -> dict[str, str | bool]:
        return {
            "user_message": self.user.content,
            "has_selected_library": bool(self.turn.knowledge_base_ids),
            "has_frozen_index_or_wiki": self.ready_sources,
            "has_selected_evidence": self.selected_evidence,
            "has_prior_chat_messages": self.prior_chat,
            "has_selected_datasets": bool(self.user.dataset_ids),
            "workflow_available": self.workflows,
            "has_active_geo_selection": self.active_geo_selection,
        }


def fallback_route(inputs: RouteInputs, record: TurnRouting, reason: str) -> TurnRouting:
    if inputs.selected_evidence and not (
        inputs.workflows and wants_workflow(inputs.user.content)
    ):
        route: Route = "rag"
    else:
        route = "legacy_actions"
    return record.model_copy(update={"route": route, "source": "legacy", "reason_code": reason})


def _signal(probability: float) -> bool | None:
    if probability <= .30:
        return False
    if probability >= .70:
        return True
    return None


def choose_route(inputs: RouteInputs, pending: TurnRouting, result: JevResult) -> TurnRouting:
    probabilities = result.probabilities
    literature = _signal(probabilities.needs_literature)
    memory = _signal(probabilities.needs_personal_memory)
    execution = _signal(probabilities.requests_execution)
    question = inputs.user.content
    planning = explicit_plan(question)
    explicit_tool = not _EDUCATIONAL.match(question) and requested_tool(question) is not None
    frozen_workflow = inputs.selected_evidence and inputs.workflows and wants_workflow(question)
    execution = True if planning or explicit_tool or frozen_workflow else execution

    reason = "JEV_INTENT"
    deferred: list[str] = []
    stage = None
    route: Route
    if None in (literature, memory, execution):
        route, reason = "clarify", "JEV_UNCERTAIN"
        if memory is True:
            deferred.append("personal_memory")
        if execution is True:
            deferred.append("execution")
    elif (literature or (inputs.selected_evidence and not execution)):
        if memory:
            deferred.append("personal_memory")
        if execution:
            deferred.append("execution")
        if not inputs.selected_sources:
            route, reason = "clarify", "JEV_NO_LIBRARY"
        elif not inputs.ready_sources:
            route, reason = "clarify", "JEV_NO_PUBLISHED_EVIDENCE"
        elif len(question) > 4096:
            route, reason = "clarify", "JEV_QUESTION_TOO_LONG"
        elif execution and planning and inputs.workflows:
            route, stage = "rag_then_workflow", "pending_evidence"
            deferred.remove("execution")
        else:
            route = "rag"
    elif execution:
        route = "controlled"
        if memory:
            deferred.append("personal_memory")
    elif memory:
        route = "chat_memory"
    else:
        route = "llm"
    return pending.model_copy(update={
        "source": "jev", "route": route, "reason_code": reason, "actual_model": result.model,
        "probabilities": probabilities, "deferred": tuple(deferred), "workflow_status": stage,
    })


class IntentRouter:
    def __init__(
        self, settings: JevSettingsStore, client: JevClient, usage: UsageStore,
    ) -> None:
        self._settings = settings
        self._client = client
        self._usage = usage

    async def route(self, store: WorkbenchStore, inputs: RouteInputs, project: UUID) -> Turn | None:
        def claim() -> tuple[FrozenJevSettings, TurnRouting] | None:
            frozen = self._settings.freeze()
            pending = TurnRouting(
                source="legacy", reason_code="JEV_PENDING", question_version=QUESTION_VERSION,
                policy_version=POLICY_VERSION, config_revision=frozen.revision,
                requested_model=frozen.model,
            )
            return (frozen, pending) if store.claim_routing(inputs.turn.id, pending) else None

        claimed = await asyncio.to_thread(claim)
        if claimed is None or store.get_turn(inputs.turn.id).status != TurnStatus.RUNNING:
            return None
        settings, record = claimed
        state = inputs.state()
        text = inputs.user.content
        if settings.credential is None:
            reason = {
                "disabled": "JEV_DISABLED", "missing_credential": "JEV_MISSING_CREDENTIAL",
                "secret_store_unavailable": "JEV_SECRET_STORE_UNAVAILABLE",
            }.get(settings.status, "JEV_MISSING_CREDENTIAL")
            return store.finish_routing(inputs.turn.id, fallback_route(inputs, record, reason))
        if (
            len(text.encode("utf-8")) > MAX_MESSAGE_BYTES
            or len(json.dumps(state, ensure_ascii=False).encode("utf-8")) > 5000
        ):
            route = fallback_route(inputs, record, "JEV_INPUT_TOO_LARGE")
        elif settings.credential.get_secret_value() in text:
            route = fallback_route(inputs, record, "JEV_INPUT_CONTAINS_CREDENTIAL")
        else:
            route = await self._evaluate(inputs, project, settings, record, state)
        return store.finish_routing(inputs.turn.id, route)

    async def _evaluate(
        self, inputs: RouteInputs, project: UUID, settings: FrozenJevSettings,
        record: TurnRouting, state: dict[str, str | bool],
    ) -> TurnRouting:
        assert settings.credential is not None
        identity = str(uuid5(inputs.turn.id, "typesafe-jev-routing"))
        self._usage.start(
            identity, {
                "profile_id": ROUTING_PROFILE, "provider": "typesafe", "model": settings.model,
                "base_url": JEV_ENDPOINT, "revision": settings.revision,
            },
            source="agent_route", project_id=str(project), task_id=str(inputs.turn.id),
        )
        status: Status = "FAILED"
        usage = None
        try:
            from bioagent.models.call_budget import usage_reference

            with usage_reference(identity):
                result = await self._client.evaluate(settings.model, settings.credential, state)
            usage = result.usage
            task = asyncio.current_task()
            if task is not None and task.cancelling():
                raise asyncio.CancelledError
            status = "SUCCEEDED"
            return choose_route(inputs, record, result)
        except asyncio.CancelledError:
            status = "CANCELLED"
            raise
        except JevError as error:
            usage = error.usage
            return fallback_route(inputs, record, error.code)
        finally:
            self._usage.finish(identity, status=status, usage=usage)
