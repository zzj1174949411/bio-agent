"""Drive signed workflow steps while preserving the delegated run's authority."""

import logging
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath
from threading import Event, RLock, Thread
from typing import Literal, Protocol
from uuid import UUID, uuid4

from bioagent.workflows.capabilities import CapabilityCatalog
from bioagent.workflows.constraints import ToolConstraint, check_tool
from bioagent.workflows.models import (
    ArtifactReference,
    DatasetInput,
    OutputExpectation,
    PreparedPlan,
    PreparedStep,
    StepRun,
    WorkflowConflict,
    WorkflowDraft,
    WorkflowRun,
    plan_digest,
)
from bioagent.workflows.store import WorkflowStore

Publication = Callable[[UUID], AbstractContextManager[bool]]
DraftPublication = Callable[[], AbstractContextManager[None]]
EvidenceGuard = Callable[[UUID, tuple[UUID, ...]], AbstractContextManager[None]]
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChildObservation:
    status: str
    artifacts: tuple[ArtifactReference, ...] = ()
    qc_status: Literal["PASS", "WARN", "FAIL"] | None = None


class StepAdapter(Protocol):
    def input_hashes(self, dataset_id: UUID) -> tuple[str, str]: ...
    def prepare(self, step: PreparedStep, bind: Publication) -> UUID: ...
    def approve(self, identity: UUID, step: PreparedStep) -> None: ...
    def cancel(self, identity: UUID) -> None: ...
    def observe(self, identity: UUID, step: PreparedStep) -> ChildObservation: ...


def _matches_kind(port: OutputExpectation) -> bool:
    return {
        "table": port.name.endswith(".csv"),
        "figure": port.name.endswith((".png", ".pdf")),
        "report": port.name == "report.html",
        "qc": port.name == "qc.json",
    }[port.kind]


def prepare_plan(
    draft: WorkflowDraft,
    catalog: CapabilityCatalog,
    input_hashes: Callable[[UUID], tuple[str, str]],
) -> PreparedPlan:
    by_id = {step.id: step for step in draft.steps}
    prepared = []
    snapshots: dict[UUID, tuple[str, str]] = {}
    for identity in draft.topological_order():
        step = by_id[identity]
        if not isinstance(step.input, DatasetInput):
            raise WorkflowConflict("TOOL_INPUT_UNSUPPORTED")
        checked = check_tool(catalog, step.tool, "raw_counts", workflow_only=True)
        capability = checked.selected
        if capability is None or capability.revision is None:
            raise WorkflowConflict(checked.reason or "WORKFLOW_EXECUTOR_UNAVAILABLE")
        allowed = {PurePosixPath(item).name for item in capability.outputs}
        if any(port.name not in allowed or not _matches_kind(port) for port in step.outputs):
            raise WorkflowConflict("WORKFLOW_OUTPUT_UNSUPPORTED")
        dataset = step.input.dataset_id
        if dataset not in snapshots:
            try:
                snapshots[dataset] = input_hashes(dataset)
            except (ValueError, OSError) as error:
                raise WorkflowConflict("WORKFLOW_INPUT_UNAVAILABLE") from error
        prepared.append(PreparedStep(
            step=step, tool_id=capability.id, tool_revision=capability.revision,
            tool_version=capability.version, input_hashes=snapshots[dataset],
        ))
    steps = tuple(prepared)
    return PreparedPlan(
        title=draft.title, steps=steps, sha256=plan_digest(draft.title, steps),
    )


class WorkflowService:
    def __init__(
        self, store: WorkflowStore, catalog: CapabilityCatalog, adapter: StepAdapter, *,
        method_evidence_guard: EvidenceGuard | None = None,
    ) -> None:
        self.store = store
        self._catalog = catalog
        self._adapter = adapter
        self._method_evidence_guard = method_evidence_guard
        self._lock = RLock()

    def create(
        self, draft: WorkflowDraft, *, conversation_id: UUID | None = None,
        publication: DraftPublication | None = None,
    ) -> WorkflowRun:
        plan = prepare_plan(draft, self._catalog, self._adapter.input_hashes)
        run = WorkflowRun.new(
            uuid4(), plan, datetime.now(UTC), conversation_id=conversation_id,
            verify_method_evidence=publication is not None,
        )
        with publication() if publication is not None else nullcontext():
            self.store.create(run)
        return run

    def _current(self, identity: UUID, revision: int) -> WorkflowRun:
        run = self.store.read(identity)
        if run.revision != revision:
            raise WorkflowConflict("WORKFLOW_REVISION_CONFLICT")
        return run

    def _save(self, before: WorkflowRun, event: str, **updates: object) -> WorkflowRun:
        after = before.model_copy(update={
            **updates, "state_version": before.state_version + 1, "updated_at": datetime.now(UTC),
        })
        self.store.save(after, expected_state_version=before.state_version, event=event)
        return after

    def _step(self, run: WorkflowRun, item: StepRun, **updates: object) -> WorkflowRun:
        after = item.model_copy(update=updates)
        stored = run.model_copy(update={
            "steps": tuple(after if step.step_id == item.step_id else step for step in run.steps),
            "state_version": run.state_version + 1, "updated_at": datetime.now(UTC),
        })
        self.store.save(
            stored, expected_state_version=run.state_version,
            event=after.state, step_id=after.step_id,
        )
        return stored

    def _validate_snapshot(self, prepared: PreparedStep) -> None:
        result = check_tool(
            self._catalog,
            ToolConstraint(
                tool_id=prepared.tool_id,
                revision=prepared.tool_revision,
                version=prepared.tool_version,
            ),
            "raw_counts",
            workflow_only=True,
        )
        if result.selected is None:
            raise WorkflowConflict(result.reason or "WORKFLOW_EXECUTOR_UNAVAILABLE")
        step = prepared.step
        if not isinstance(step.input, DatasetInput):
            raise WorkflowConflict("TOOL_INPUT_UNSUPPORTED")
        try:
            current_hashes = self._adapter.input_hashes(step.input.dataset_id)
        except (ValueError, OSError) as error:
            raise WorkflowConflict("WORKFLOW_INPUT_UNAVAILABLE") from error
        if current_hashes != prepared.input_hashes:
            raise WorkflowConflict("WORKFLOW_INPUT_CHANGED")

    def approve(self, identity: UUID, revision: int, digest: str) -> WorkflowRun:
        with self._lock:
            run = self._current(identity, revision)
            if digest != run.plan.sha256 or run.cancel_requested:
                raise WorkflowConflict("WORKFLOW_PLAN_MISMATCH")
            if run.approved:
                return run
            evidence = tuple(dict.fromkeys(
                identity for step in run.plan.steps for identity in step.step.tool.method_evidence
            ))
            guard: AbstractContextManager[None] = nullcontext()
            if run.verify_method_evidence and evidence:
                if run.conversation_id is None or self._method_evidence_guard is None:
                    raise WorkflowConflict("WORKFLOW_EVIDENCE_UNAVAILABLE")
                guard = self._method_evidence_guard(run.conversation_id, evidence)
            with guard:
                for step in run.plan.steps:
                    self._validate_snapshot(step)
                return self._save(run, "APPROVED", approved_at=datetime.now(UTC))

    def _observe(
        self, run: WorkflowRun, item: StepRun, step: PreparedStep
    ) -> WorkflowRun:
        if item.child_run_id is None:
            return self._step(run, item, state="NEEDS_REVIEW", error_code="CHILD_RUN_UNKNOWN")
        try:
            result = self._adapter.observe(item.child_run_id, step)
            if result.status == "AWAITING_APPROVAL" and not run.cancel_requested:
                self._validate_snapshot(step)
                self._adapter.approve(item.child_run_id, step)
                if item.state != "RUNNING":
                    return self._step(run, item, state="RUNNING", error_code=None)
                return run
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            code = error.code if isinstance(error, WorkflowConflict) else "CHILD_RESULT_UNAVAILABLE"
            if item.state == "NEEDS_REVIEW" and item.error_code == code:
                return run
            return self._step(run, item, state="NEEDS_REVIEW", error_code=code)
        if result.status in {"QUEUED", "RUNNING", "AWAITING_APPROVAL"}:
            if item.state == "RUNNING":
                return run
            return self._step(run, item, state="RUNNING", error_code=None)
        if result.status == "COMPLETED":
            required = {output.id for output in step.step.outputs}
            if (
                required == {ref.output_id for ref in result.artifacts}
                and len(required) == len(result.artifacts)
                and all(ref.run_id == item.child_run_id for ref in result.artifacts)
            ):
                return self._step(
                    run, item, state="COMPLETED", artifacts=result.artifacts,
                    qc_status=result.qc_status, error_code=None,
                )
            return self._step(run, item, state="NEEDS_REVIEW", error_code="CHILD_OUTPUT_MISMATCH")
        if result.status == "CANCELLED":
            return self._step(run, item, state="CANCELLED", error_code=None)
        if result.status in {"FAILED", "VALIDATION_FAILED"}:
            return self._step(run, item, state="FAILED", error_code="CHILD_ANALYSIS_FAILED")
        return self._step(run, item, state="NEEDS_REVIEW", error_code="CHILD_RESULT_UNAVAILABLE")

    def _start(self, run: WorkflowRun, item: StepRun, prepared: PreparedStep) -> WorkflowRun:
        self._validate_snapshot(prepared)
        current = self._step(run, item, state="STARTING")
        pending_index = next(
            i for i, step in enumerate(current.steps) if step.step_id == item.step_id
        )

        @contextmanager
        def bind(child_id: UUID) -> Iterator[bool]:
            nonlocal current
            latest = self.store.read(run.id)
            if latest != current or latest.cancel_requested:
                yield False
                return
            current = self._step(
                current, current.steps[pending_index], state="RUNNING", child_run_id=child_id,
            )
            yield True

        try:
            child_id = self._adapter.prepare(prepared, bind)
            if current.steps[pending_index].child_run_id != child_id:
                raise WorkflowConflict("CHILD_RUN_UNKNOWN")
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            last = self.store.read(run.id)
            if last != current:
                return last
            code = error.code if isinstance(error, WorkflowConflict) else "CHILD_PREPARATION_FAILED"
            return self._step(
                current, current.steps[pending_index], state="NEEDS_REVIEW", error_code=code,
            )
        return self._observe(current, current.steps[pending_index], prepared)

    def advance(self, identity: UUID, revision: int) -> WorkflowRun:
        with self._lock:
            run = self._current(identity, revision)
            if not run.approved and not run.cancel_requested:
                raise WorkflowConflict("WORKFLOW_APPROVAL_REQUIRED")
            by_id = {entry.step.id: entry for entry in run.plan.steps}
            for item in run.steps:
                if item.state in {"STARTING", "RUNNING"} or (
                    item.state == "NEEDS_REVIEW" and item.child_run_id is not None
                ):
                    run = self._observe(run, item, by_id[item.step_id])
            if run.status != "APPROVED":
                return run
            completed = {step.step_id for step in run.steps if step.state == "COMPLETED"}
            for item in run.steps:
                prepared = by_id[item.step_id]
                if item.state == "PENDING" and set(prepared.step.depends_on).issubset(completed):
                    return self._start(run, item, prepared)
            return run

    def cancel(self, identity: UUID, revision: int) -> WorkflowRun:
        with self._lock:
            run = self._current(identity, revision)
            if run.status in {"COMPLETED", "CANCELLED"}:
                return run
            if not run.cancel_requested:
                run = self._save(run, "CANCELLATION_REQUESTED", cancel_requested=True)
            for item, prepared in zip(run.steps, run.plan.steps, strict=True):
                if item.state == "PENDING":
                    run = self._step(run, item, state="CANCELLED")
                elif item.state in {"STARTING", "RUNNING", "NEEDS_REVIEW"} and item.child_run_id:
                    # A completed or already cancelled child can race this request.
                    with suppress(OSError, ValueError, RuntimeError, KeyError):
                        self._adapter.cancel(item.child_run_id)
                    run = self._observe(run, item, prepared)
            return run

    def revise(
        self, identity: UUID, revision: int, draft: WorkflowDraft, *,
        publication: DraftPublication | None = None,
    ) -> WorkflowRun:
        with self._lock:
            prev = self._current(identity, revision)
            # Approval is impossible before a child run ID is durably published.
            unresolved_child = any(
                item.state == "NEEDS_REVIEW" and item.child_run_id is not None
                for item in prev.steps
            )
            if prev.status == "RUNNING" or unresolved_child:
                raise WorkflowConflict("WORKFLOW_ACTIVE_OR_UNKNOWN")
            plan = prepare_plan(draft, self._catalog, self._adapter.input_hashes)
            new = WorkflowRun.new(
                identity, plan, datetime.now(UTC), revision=revision + 1,
                conversation_id=prev.conversation_id,
                verify_method_evidence=prev.verify_method_evidence or publication is not None,
            )
            original_steps = {item.step_id: item for item in prev.steps}
            old_plan = {entry.step.id: entry for entry in prev.plan.steps}
            reused: dict[str, StepRun] = {}
            for entry in plan.steps:
                key = entry.step.id
                item = original_steps.get(key)
                if (
                    item is None or item.state != "COMPLETED" or item.child_run_id is None
                    or entry != old_plan.get(key) or not set(entry.step.depends_on).issubset(reused)
                ):
                    continue
                try:
                    result = self._adapter.observe(item.child_run_id, entry)
                except (OSError, ValueError, RuntimeError, KeyError):
                    continue
                if result.status == "COMPLETED" and result.artifacts == item.artifacts:
                    reused[key] = item.model_copy(update={"reused_from_revision": revision})
            new = new.model_copy(update={
                "steps": tuple(reused.get(item.step_id, item) for item in new.steps),
            })
            with publication() if publication is not None else nullcontext():
                self.store.create(new, previous=prev)
            return new

    @contextmanager
    def scheduler(self) -> Iterator[None]:
        """Advance approved conversations even while their browsers are closed."""
        stopped = Event()

        def drive() -> None:
            while not stopped.wait(0.5):
                try:
                    for record in self.store.scheduled():
                        if stopped.is_set():
                            return
                        try:
                            self.advance(record.id, record.revision)
                        except WorkflowConflict as error:
                            if error.code in {
                                "WORKFLOW_REVISION_CONFLICT", "WORKFLOW_STATE_CONFLICT",
                            }:
                                continue
                            with self._lock:
                                current = self.store.read(record.id)
                                if (
                                    current.revision != record.revision
                                    or current.status != "APPROVED"
                                ):
                                    continue
                                pending = next(
                                    item for item in current.steps if item.state == "PENDING"
                                )
                                self._step(current, pending, state="FAILED", error_code=error.code)
                except (OSError, ValueError, RuntimeError):
                    logger.warning("Could not advance scheduled workflows")

        thread = Thread(target=drive, name="bioagent-workflows")
        thread.start()
        try:
            yield
        finally:
            stopped.set()
            thread.join()
