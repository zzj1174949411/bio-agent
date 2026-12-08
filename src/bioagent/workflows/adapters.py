"""Execute workflows through the existing approval-gated AnalysisService."""

from contextlib import AbstractContextManager
from pathlib import PurePosixPath
from typing import TYPE_CHECKING
from uuid import UUID

from fastapi import HTTPException, Response

from bioagent.domain.plans import AnalysisPlan
from bioagent.execution.controller import calculate_plan_hash
from bioagent.workflows.models import (
    ArtifactReference,
    DatasetInput,
    PreparedStep,
    WorkflowConflict,
)
from bioagent.workflows.service import ChildObservation, Publication

if TYPE_CHECKING:
    from bioagent.api.dependencies import DependencyContainer


class DESeq2Adapter:
    def __init__(self, dependencies: "DependencyContainer") -> None:
        self._dependencies = dependencies

    def input_hashes(self, dataset_id: UUID) -> tuple[str, str]:
        hashes = self._dependencies.dataset_repository.hashes(str(dataset_id))
        return hashes.counts_sha256, hashes.metadata_sha256

    @staticmethod
    def _analysis_plan(prepared: PreparedStep) -> AnalysisPlan:
        step = prepared.step
        if prepared.tool_id != "deseq2" or not isinstance(step.input, DatasetInput):
            raise WorkflowConflict("WORKFLOW_EXECUTOR_UNAVAILABLE")
        return AnalysisPlan(
            dataset_id=str(step.input.dataset_id), comparison=step.comparison, options=step.options,
        )

    def prepare(self, step: PreparedStep, bind: Publication) -> UUID:
        from bioagent.workflows.constraints import ToolConstraint

        plan = self._analysis_plan(step)

        def publication(identity: str) -> AbstractContextManager[bool]:
            return bind(UUID(identity))

        try:
            return UUID(self._dependencies.analysis_service.create_run(
                dataset_id=plan.dataset_id,
                goal=step.step.title,
                planner=lambda **_: plan,
                tool_constraint=ToolConstraint(
                    tool_id=step.tool_id, revision=step.tool_revision, version=step.tool_version,
                ),
                publication_guard=publication,
            ))
        except HTTPException as error:
            raise WorkflowConflict("CHILD_PREPARATION_FAILED") from error

    def approve(self, identity: UUID, step: PreparedStep) -> None:
        from bioagent.api.routes import ApprovalRequest

        with self._dependencies.run_lock(str(identity)):
            validated = self.observe(identity, step)
            if validated.status != "AWAITING_APPROVAL":
                return
            try:
                self._dependencies.analysis_service.approve_run(
                    str(identity), ApprovalRequest(action="approve", plan_revision=1), Response(),
                )
            except HTTPException as error:
                raise WorkflowConflict("CHILD_APPROVAL_FAILED") from error

    def cancel(self, identity: UUID) -> None:
        try:
            self._dependencies.analysis_service.cancel_run(str(identity), Response())
        except HTTPException as error:
            raise WorkflowConflict("CHILD_CANCELLATION_UNAVAILABLE") from error

    def observe(self, identity: UUID, step: PreparedStep) -> ChildObservation:
        from bioagent.api.routes import _artifact_id, _file_sha256, _manifest

        expected = self._analysis_plan(step)
        run_id = str(identity)
        try:
            state = self._dependencies.analysis_service.read_run(run_id)
            if (
                state.get("plan_revision") != 1
                or AnalysisPlan.model_validate(state.get("plan")) != expected
            ):
                raise WorkflowConflict("CHILD_PLAN_MISMATCH")
            status = str(state["status"])
            if status != "COMPLETED":
                return ChildObservation(status)
            manifest = _manifest(run_id, self._dependencies)
        except HTTPException as error:
            raise WorkflowConflict("CHILD_RESULT_UNAVAILABLE") from error
        if (
            manifest.status != "COMPLETED"
            or manifest.qc.status == "FAIL"
            or manifest.plan_revision != 1
            or manifest.plan_hash != calculate_plan_hash(expected)
            or str(manifest.dataset_id) != expected.dataset_id
            or str(manifest.attempt_id) != state.get("attempt_id")
            or tuple(manifest.input_hashes.get(k) for k in ("counts", "metadata"))
            != step.input_hashes
        ):
            raise WorkflowConflict("CHILD_RESULT_MISMATCH")
        artifacts = []
        for output in step.step.outputs:
            candidates = [
                item for item in manifest.artifacts
                if PurePosixPath(item.relative_path).name == output.name
            ]
            if len(candidates) != 1:
                raise WorkflowConflict("CHILD_OUTPUT_MISMATCH")
            record = candidates[0]
            path = self._dependencies.artifact_manager.resolve(run_id, record.relative_path)
            if _file_sha256(path) != record.sha256:
                raise WorkflowConflict("CHILD_OUTPUT_MISMATCH")
            artifacts.append(ArtifactReference(
                output_id=output.id, run_id=identity,
                artifact_id=_artifact_id(record.relative_path, record.sha256), sha256=record.sha256,
            ))
        return ChildObservation(status, tuple(artifacts), manifest.qc.status.value)
