from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier, BrokenBarrierError, Event
from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.artifacts.manager import ArtifactManager
from bioagent.artifacts.manifest import ApprovalRecord, AttemptRecord, RunManifest
from bioagent.config import Settings
from bioagent.domain.plans import AnalysisPlan
from bioagent.domain.qc import QCReport, QCStatus
from bioagent.domain.runs import RunStatus
from bioagent.execution.controller import ExecutionResult
from bioagent.execution.job_runner import JobStatus, LocalJobRunner
from bioagent.storage.runs import RunRepository


class _Planner:
    def plan(self, *, user_goal: str, summary: Any) -> AnalysisPlan:
        return AnalysisPlan(
            dataset_id=summary.dataset_id,
            comparison={
                "factor": "condition",
                "numerator": "AD",
                "denominator": "Control",
            },
        )


class _Executor:
    def execute(self, state: dict[str, object]) -> ExecutionResult:
        return ExecutionResult(
            attempt_id="cccccccc-cccc-4ccc-8ccc-cccccccccccc",
            execution_key="e" * 64,
            status=RunStatus.COMPLETED,
            qc=QCReport(status=QCStatus.PASS, issues=()),
            reused=False,
        )


def _app(
    tmp_path: Path,
    *,
    ready: bool = True,
    executor: object | None = None,
    extra_overrides: dict[str, object] | None = None,
) -> Any:
    from bioagent.api.app import create_app

    overrides: dict[str, object] = {
        "planner": _Planner(),
        "executor": executor or _Executor(),
        "readiness": lambda: ready,
    }
    overrides.update(extra_overrides or {})
    return create_app(
        Settings(
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            checkpoint_db=tmp_path / "checkpoints.sqlite",
        ),
        overrides=overrides,
    )


def _upload(client: TestClient) -> str:
    fixtures = Path("tests/fixtures")
    with (
        (fixtures / "counts_valid.csv").open("rb") as counts,
        (fixtures / "metadata_valid.csv").open("rb") as metadata,
    ):
        response = client.post(
            "/api/v1/datasets",
            files={
                "counts": ("counts.csv", counts, "text/csv"),
                "metadata": ("metadata.csv", metadata, "text/csv"),
            },
        )
    assert response.status_code == 201
    return response.json()["dataset_id"]


def test_run_requires_approval_before_execution(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path)) as client:
        dataset_id = _upload(client)
        response = client.post(
            "/api/v1/runs",
            json={"dataset_id": dataset_id, "goal": "compare AD with Control"},
        )

        assert response.status_code == 201
        run = response.json()
        assert run["status"] == "AWAITING_APPROVAL"

        fetched = client.get(f"/api/v1/runs/{run['run_id']}")
        plan = client.get(f"/api/v1/runs/{run['run_id']}/plan")
        artifacts = client.get(f"/api/v1/runs/{run['run_id']}/artifacts")

    assert fetched.status_code == 200
    assert fetched.json()["run_id"] == run["run_id"]
    assert plan.status_code == 200
    assert plan.json()["plan_revision"] == 1
    assert plan.json()["plan"]["comparison"]["numerator"] == "AD"
    assert artifacts.status_code == 409
    assert artifacts.json()["detail"]["code"] == "RUN_NOT_COMPLETED"


def test_approval_returns_202_and_background_job_completes(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        dataset_id = _upload(client)
        created = client.post(
            "/api/v1/runs",
            json={"dataset_id": dataset_id, "goal": "AD vs Control"},
        ).json()

        response = client.post(
            f"/api/v1/runs/{created['run_id']}/approval",
            json={"action": "approve", "plan_revision": 1},
        )

        assert response.status_code == 202
        assert response.json()["status"] == "QUEUED"
        job_id = response.json()["job_id"]
        app.state.dependencies.job_runner.wait(job_id, timeout=2)
        completed = client.get(f"/api/v1/runs/{created['run_id']}")

    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"


def test_cancel_awaiting_run_never_executes(tmp_path: Path) -> None:
    app = _app(tmp_path)
    with TestClient(app) as client:
        dataset_id = _upload(client)
        created = client.post(
            "/api/v1/runs",
            json={"dataset_id": dataset_id, "goal": "AD vs Control"},
        ).json()

        response = client.post(f"/api/v1/runs/{created['run_id']}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "CANCELLED"


def test_health_and_ready_report_distinct_states(tmp_path: Path) -> None:
    with TestClient(_app(tmp_path, ready=False)) as client:
        health = client.get("/health")
        ready = client.get("/ready")

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert ready.status_code == 503
    assert ready.json()["detail"]["code"] == "DEPENDENCIES_NOT_READY"


def test_openapi_contains_every_mvp_route(tmp_path: Path) -> None:
    paths = _app(tmp_path).openapi()["paths"]

    assert {
        "/api/v1/datasets",
        "/api/v1/datasets/{dataset_id}/validation",
        "/api/v1/runs",
        "/api/v1/runs/{run_id}",
        "/api/v1/runs/{run_id}/plan",
        "/api/v1/runs/{run_id}/approval",
        "/api/v1/runs/{run_id}/cancel",
        "/api/v1/runs/{run_id}/artifacts",
        "/api/v1/runs/{run_id}/artifacts/{artifact_id}",
        "/health",
        "/ready",
    }.issubset(paths)


class _BlockingExecutor:
    def __init__(self) -> None:
        self.started = Event()
        self.release = Event()

    def execute(self, state: dict[str, object]) -> ExecutionResult:
        self.started.set()
        self.release.wait(timeout=5)
        return _Executor().execute(state)


def test_background_worker_persists_running_state(tmp_path: Path) -> None:
    executor = _BlockingExecutor()
    app = _app(tmp_path, executor=executor)
    with TestClient(app) as client:
        dataset_id = _upload(client)
        created = client.post(
            "/api/v1/runs",
            json={"dataset_id": dataset_id, "goal": "AD vs Control"},
        ).json()
        approved = client.post(
            f"/api/v1/runs/{created['run_id']}/approval",
            json={"action": "approve", "plan_revision": 1},
        )
        assert approved.status_code == 202
        assert executor.started.wait(timeout=2)

        running = client.get(f"/api/v1/runs/{created['run_id']}")
        executor.release.set()
        app.state.dependencies.job_runner.wait(approved.json()["job_id"], timeout=2)

    assert running.status_code == 200
    assert running.json()["status"] == "RUNNING"


def test_startup_recovers_orphaned_running_api_state(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    repository = RunRepository(runs_dir)
    run_id = str(uuid4())
    repository.write(run_id, {"run_id": run_id, "status": "RUNNING"})
    app = _app(
        tmp_path,
        extra_overrides={"run_repository": repository},
    )

    with TestClient(app) as client:
        recovered = client.get(f"/api/v1/runs/{run_id}")

    assert recovered.status_code == 200
    assert recovered.json()["status"] == "FAILED"
    assert recovered.json()["error"] == {"code": "API_PROCESS_RESTARTED"}


def test_startup_prefers_verified_completed_manifest_over_stale_run_index(
    tmp_path: Path,
) -> None:
    runs_dir = tmp_path / "runs"
    manager = ArtifactManager(runs_dir)
    repository = RunRepository(runs_dir)
    run_id = manager.create_run()
    artifact = manager.write_bytes(run_id, "attempts/recovered/result.txt", b"done")
    now = datetime.now(UTC)
    attempt_id = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    qc = QCReport(status=QCStatus.PASS, issues=())
    manager.write_manifest(
        run_id,
        RunManifest(
            run_id=run_id,
            dataset_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            attempt_id=attempt_id,
            plan_revision=1,
            plan_hash="a" * 64,
            input_hashes={"counts": "b" * 64, "metadata": "c" * 64},
            tool="deseq2",
            software_versions={"r": "4.5.2", "deseq2": "1.50.2"},
            git_commit="d" * 40,
            comparison={
                "factor": "condition",
                "numerator": "AD",
                "denominator": "Control",
            },
            alpha=0.05,
            lfc_shrink=True,
            random_seed=42,
            started_at=now,
            ended_at=now,
            status=RunStatus.COMPLETED,
            qc=qc,
            approvals=(
                ApprovalRecord(
                    decision="APPROVED",
                    actor="user",
                    decided_at=now,
                    plan_revision=1,
                    plan_hash="a" * 64,
                ),
            ),
            attempts=(
                AttemptRecord(
                    attempt_id=attempt_id,
                    started_at=now,
                    ended_at=now,
                    status=RunStatus.COMPLETED,
                    qc=qc,
                ),
            ),
            artifacts=(artifact,),
        ),
    )
    repository.write(run_id, {"run_id": run_id, "status": "RUNNING"})
    app = _app(
        tmp_path,
        extra_overrides={
            "run_repository": repository,
            "artifact_manager": manager,
        },
    )

    with TestClient(app) as client:
        recovered = client.get(f"/api/v1/runs/{run_id}")
        artifacts = client.get(f"/api/v1/runs/{run_id}/artifacts")

    assert recovered.status_code == 200
    assert recovered.json()["status"] == "COMPLETED"
    assert recovered.json()["attempt_id"] == attempt_id
    assert artifacts.status_code == 200


class _BarrierRunRepository(RunRepository):
    def __init__(self, runs_dir: Path) -> None:
        super().__init__(runs_dir)
        self.barrier = Barrier(2)
        self.synchronize_approval_reads = False

    def read(self, run_id: str) -> dict[str, Any]:
        state = super().read(run_id)
        if self.synchronize_approval_reads and state.get("status") == "AWAITING_APPROVAL":
            with suppress(BrokenBarrierError):
                self.barrier.wait(timeout=0.1)
        return state


def test_concurrent_approval_has_single_atomic_winner(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    repository = _BarrierRunRepository(runs_dir)
    executor = _BlockingExecutor()
    app = _app(
        tmp_path,
        executor=executor,
        extra_overrides={"run_repository": repository},
    )
    with TestClient(app) as client:
        dataset_id = _upload(client)
        created = client.post(
            "/api/v1/runs",
            json={"dataset_id": dataset_id, "goal": "AD vs Control"},
        ).json()
        repository.synchronize_approval_reads = True

        def approve() -> int:
            return client.post(
                f"/api/v1/runs/{created['run_id']}/approval",
                json={"action": "approve", "plan_revision": 1},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(approve)
            second = pool.submit(approve)
            statuses = sorted([first.result(), second.result()])
        repository.synchronize_approval_reads = False
        executor.release.set()

    assert statuses == [202, 409]


class _PausedSubmitRunner(LocalJobRunner):
    def __init__(self) -> None:
        super().__init__()
        self.submitting = Event()
        self.release_submit = Event()

    def submit(self, execution_key: str, task: Any) -> str:
        self.submitting.set()
        self.release_submit.wait(timeout=5)
        return super().submit(execution_key, task)


def test_immediate_cancel_waits_for_job_registration(tmp_path: Path) -> None:
    runner = _PausedSubmitRunner()
    executor = _BlockingExecutor()
    app = _app(
        tmp_path,
        executor=executor,
        extra_overrides={"job_runner": runner},
    )
    with TestClient(app) as client:
        dataset_id = _upload(client)
        created = client.post(
            "/api/v1/runs",
            json={"dataset_id": dataset_id, "goal": "AD vs Control"},
        ).json()

        with ThreadPoolExecutor(max_workers=2) as pool:
            approval = pool.submit(
                client.post,
                f"/api/v1/runs/{created['run_id']}/approval",
                json={"action": "approve", "plan_revision": 1},
            )
            assert runner.submitting.wait(timeout=2)
            cancellation = pool.submit(
                client.post,
                f"/api/v1/runs/{created['run_id']}/cancel",
            )
            runner.release_submit.set()
            approved = approval.result(timeout=2)
            cancelled = cancellation.result(timeout=2)
        executor.release.set()

    runner.close()
    assert approved.status_code == 202
    assert cancelled.status_code in {200, 202}
    assert cancelled.json().get("detail", {}).get("code") != "JOB_NOT_FOUND"
    assert runner.status(approved.json()["job_id"]) in {
        JobStatus.CANCELLED,
        JobStatus.COMPLETED,
    }
