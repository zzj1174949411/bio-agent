from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from bioagent.workflows.models import ArtifactReference, WorkflowConflict, WorkflowDraft
from bioagent.workflows.service import ChildObservation, WorkflowService
from bioagent.workflows.store import WorkflowStore


class ChildRuns:
    def __init__(self):
        self.ids = []
        self.states = {}
        self.approvals = []
        self.hashes = ("a" * 64, "b" * 64)

    def input_hashes(self, dataset_id):
        return self.hashes

    def prepare(self, step, bind):
        identity = uuid4()
        with bind(identity) as accepted:
            assert accepted
        self.ids.append(identity)
        self.states[identity] = "AWAITING_APPROVAL"
        return identity

    def approve(self, identity, step):
        self.approvals.append(identity)
        self.states[identity] = "RUNNING"

    def cancel(self, identity):
        self.states[identity] = "CANCELLED"

    def observe(self, identity, step):
        state = self.states[identity]
        return ChildObservation(state, (
            ArtifactReference(
                output_id="table", run_id=identity,
                artifact_id="c" * 64, sha256="d" * 64,
            ),
        ) if state == "COMPLETED" else ())


def test_approval_restart_and_concurrent_advance(tmp_path, catalog, draft_data):
    path = tmp_path / "workflows.sqlite"
    child = ChildRuns()
    service = WorkflowService(WorkflowStore(path), catalog, child)
    run = service.create(WorkflowDraft.model_validate(draft_data))
    with pytest.raises(WorkflowConflict, match="WORKFLOW_APPROVAL_REQUIRED"):
        service.advance(run.id, 1)
    with pytest.raises(WorkflowConflict, match="WORKFLOW_REVISION_CONFLICT"):
        service.approve(run.id, 2, run.plan.sha256)
    assert not child.ids
    service.approve(run.id, 1, run.plan.sha256)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: service.advance(run.id, 1), range(2)))
    assert len(child.ids) == 1
    assert child.approvals == child.ids
    assert service.store.read(run.id).steps[0].child_run_id == child.ids[0]
    child.states[child.ids[0]] = "COMPLETED"

    recovered = WorkflowService(WorkflowStore(path), catalog, child)
    progressed = recovered.advance(run.id, 1)
    assert progressed.steps[0].state == "COMPLETED"
    assert progressed.steps[0].artifacts[0].run_id == child.ids[0]
    assert len(child.ids) == 2
    child.states[child.ids[1]] = "COMPLETED"
    assert recovered.advance(run.id, 1).status == "COMPLETED"
    assert recovered.advance(run.id, 1).status == "COMPLETED"
    assert len(child.ids) == 2


def test_required_tool_and_wrong_input_are_rejected(tmp_path, catalog, draft_data):
    service = WorkflowService(WorkflowStore(tmp_path / "state.sqlite"), catalog, ChildRuns())
    draft_data["steps"][0]["tool"] = {"tool_id": "edgeR"}
    with pytest.raises(WorkflowConflict, match="TOOL_UNAVAILABLE"):
        service.create(WorkflowDraft.model_validate(draft_data))
    draft_data["steps"][0]["tool"] = {"tool_id": "deseq2"}
    draft_data["steps"][1]["input"] = {"kind": "table", "step_id": "fit", "output_id": "table"}
    with pytest.raises(WorkflowConflict, match="TOOL_INPUT_UNSUPPORTED"):
        service.create(WorkflowDraft.model_validate(draft_data))


def test_revisions_reuse_only_unchanged_verified_dependencies(tmp_path, catalog, draft_data):
    child = ChildRuns()
    service = WorkflowService(WorkflowStore(tmp_path / "workflow.sqlite"), catalog, child)
    run = service.create(WorkflowDraft.model_validate(draft_data))
    service.approve(run.id, 1, run.plan.sha256)
    service.advance(run.id, 1)
    child.states[child.ids[0]] = "COMPLETED"
    service.advance(run.id, 1)
    child.states[child.ids[1]] = "COMPLETED"
    service.advance(run.id, 1)
    draft_data["steps"][1]["options"] = {"alpha": 0.1}
    revised = service.revise(run.id, 1, WorkflowDraft.model_validate(draft_data))
    assert [step.state for step in revised.steps] == ["COMPLETED", "PENDING"]
    assert not revised.approved
    assert service.store.read(run.id, revision=1).status == "COMPLETED"
    with pytest.raises(WorkflowConflict, match="WORKFLOW_REVISION_CONFLICT"):
        service.advance(run.id, 1)


def test_cancel_stops_active_child_and_downstream_dispatch(tmp_path, catalog, draft_data):
    child = ChildRuns()
    service = WorkflowService(WorkflowStore(tmp_path / "state.sqlite"), catalog, child)
    run = service.create(WorkflowDraft.model_validate(draft_data))
    service.approve(run.id, 1, run.plan.sha256)
    service.advance(run.id, 1)
    cancelled = service.cancel(run.id, 1)
    assert cancelled.status == "CANCELLED"
    assert service.advance(run.id, 1).status == "CANCELLED"
    assert len(child.ids) == 1


def test_restart_before_child_binding_allows_new_approved_revision(tmp_path, catalog, draft_data):
    child = ChildRuns()
    store = WorkflowStore(tmp_path / "state.sqlite")
    service = WorkflowService(store, catalog, child)
    run = service.create(WorkflowDraft.model_validate(draft_data))
    approved = service.approve(run.id, 1, run.plan.sha256)
    started = approved.model_copy(update={
        "steps": (approved.steps[0].model_copy(update={"state": "STARTING"}), approved.steps[1]),
        "state_version": approved.state_version + 1,
    })
    store.save(started, expected_state_version=approved.state_version, event="STARTING")
    assert service.advance(run.id, 1).status == "NEEDS_REVIEW"
    retried = service.revise(run.id, 1, WorkflowDraft.model_validate(draft_data))
    assert retried.revision == 2
    assert not retried.approved
    assert not child.ids


def test_drift_and_unknown_outcome_fail_closed(tmp_path, catalog, draft_data):
    child = ChildRuns()
    store = WorkflowStore(tmp_path / "state.sqlite")
    service = WorkflowService(store, catalog, child)
    run = service.create(WorkflowDraft.model_validate(draft_data))
    with pytest.raises(WorkflowConflict, match="WORKFLOW_PLAN_MISMATCH"):
        service.approve(run.id, 1, "f" * 64)
    service.approve(run.id, 1, run.plan.sha256)
    child.hashes = ("c" * 64, "b" * 64)
    with pytest.raises(WorkflowConflict, match="WORKFLOW_INPUT_CHANGED"):
        service.advance(run.id, 1)
    assert not child.ids
    child.hashes = ("a" * 64, "b" * 64)
    service.advance(run.id, 1)
    child.states.clear()
    reopened = WorkflowService(WorkflowStore(tmp_path / "state.sqlite"), catalog, child)
    assert reopened.advance(run.id, 1).status == "NEEDS_REVIEW"
    assert reopened.advance(run.id, 1).status == "NEEDS_REVIEW"
    with pytest.raises(WorkflowConflict, match="WORKFLOW_ACTIVE_OR_UNKNOWN"):
        reopened.revise(run.id, 1, WorkflowDraft.model_validate(draft_data))
    assert len(child.ids) == 1
