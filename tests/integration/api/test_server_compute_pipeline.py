"""Integration tests for server mode: RBAC, data isolation, fail-fast Redis queue, and Worker."""

from __future__ import annotations

from collections import deque
from hashlib import sha256
from pathlib import Path

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.compute.queue import ComputeQueueBackend, ComputeQueueError
from bioagent.compute.worker import ComputeWorker
from bioagent.config import Settings
from bioagent.tools.aidd_qc import DEMO_ABL1_CANDIDATES_CSV, DEMO_ABL1_TRAINING_CSV


class _FakeRedisQueue(ComputeQueueBackend):
    """In-memory stand-in for Redis LPUSH/BLPOP semantics in integration tests."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.items: deque[str] = deque()

    def ping(self) -> None:
        if not self.available:
            raise ComputeQueueError("REDIS_UNAVAILABLE")

    def enqueue(self, job_id: str) -> None:
        if not self.available:
            raise ComputeQueueError("REDIS_UNAVAILABLE")
        self.items.append(job_id)

    def dequeue(self, timeout_seconds: float = 1.0) -> str | None:
        if not self.available:
            raise ComputeQueueError("REDIS_UNAVAILABLE")
        if not self.items:
            return None
        return self.items.popleft()


def _server_settings(
    tmp_path: Path, *, redis_url: str | None = "redis://127.0.0.1:6379/0"
) -> Settings:
    return Settings(
        deploy_mode="server",
        allowed_hosts=("bio.example.internal", "testserver"),
        redis_url=redis_url,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "data" / "checkpoints.sqlite",
        workbench_db=tmp_path / "data" / "workbench.sqlite",
        bootstrap_admin_username="root_admin",
        bootstrap_admin_password="AdminStrongPassword!2026",  # type: ignore[arg-type]
    )


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
        headers={"Host": "bio.example.internal"},
    )
    assert resp.status_code == 200, resp.text
    csrf = resp.json()["csrf_token"]
    return {"Host": "bio.example.internal", "X-CSRF-Token": csrf}


def test_server_mode_fails_fast_when_redis_is_unavailable(tmp_path: Path) -> None:
    broken_queue = _FakeRedisQueue(available=False)
    app = create_app(
        settings=_server_settings(tmp_path),
        overrides={"compute_queue": broken_queue},
    )
    with TestClient(app) as client:
        headers = _login(client, "root_admin", "AdminStrongPassword!2026")
        resp = client.post(
            "/api/v1/compute/jobs",
            data={"job_type": "aidd_molecule_audit", "use_demo": "true"},
            headers=headers,
        )
        assert resp.status_code == 503
        assert resp.json()["detail"]["code"] == "REDIS_UNAVAILABLE"


def test_server_mode_rbac_isolation_worker_execution_cancel_recover_and_sha256(
    tmp_path: Path,
) -> None:
    queue = _FakeRedisQueue(available=True)
    settings = _server_settings(tmp_path)
    app = create_app(
        settings=settings,
        overrides={"compute_queue": queue},
    )
    with TestClient(app) as admin_client:
        # Unauthenticated request to compute API must be rejected with 401
        anon = admin_client.get(
            "/api/v1/compute/jobs",
            headers={"Host": "bio.example.internal"},
        )
        assert anon.status_code == 401

        # Admin logs in and provisions Researcher A, Researcher B, and Viewer C
        admin_headers = _login(admin_client, "root_admin", "AdminStrongPassword!2026")
        for username, password, role in (
            ("res_a", "ResearcherA!2026", "researcher"),
            ("res_b", "ResearcherB!2026", "researcher"),
            ("view_c", "ViewerC!2026", "viewer"),
        ):
            created = admin_client.post(
                "/api/v1/auth/users",
                json={"username": username, "password": password, "role": role},
                headers=admin_headers,
            )
            assert created.status_code == 201, created.text

        # Researcher A submits a real AIDD molecule audit job with uploaded CSVs
        # Reuse the single running app lifespan while giving each user an isolated cookie jar.
        client_a = TestClient(app)
        client_b = TestClient(app)
        client_v = TestClient(app)
        if True:
            headers_a = _login(client_a, "res_a", "ResearcherA!2026")
            headers_b = _login(client_b, "res_b", "ResearcherB!2026")
            headers_v = _login(client_v, "view_c", "ViewerC!2026")

            # Viewer cannot submit jobs
            viewer_submit = client_v.post(
                "/api/v1/compute/jobs",
                data={"job_type": "aidd_molecule_audit", "use_demo": "true"},
                headers=headers_v,
            )
            assert viewer_submit.status_code == 403

            submit = client_a.post(
                "/api/v1/compute/jobs",
                data={"job_type": "aidd_molecule_audit"},
                files={
                    "candidates_file": (
                        "candidates.csv",
                        DEMO_ABL1_CANDIDATES_CSV.encode("utf-8"),
                        "text/csv",
                    ),
                    "training_file": (
                        "training.csv",
                        DEMO_ABL1_TRAINING_CSV.encode("utf-8"),
                        "text/csv",
                    ),
                },
                headers=headers_a,
            )
            assert submit.status_code == 202, submit.text
            job_id = submit.json()["job_id"]
            assert submit.json()["status"] == "QUEUED"
            assert list(queue.items) == [job_id]

            # Researcher B cannot read, cancel, or download Researcher A's job
            assert (
                client_b.get(f"/api/v1/compute/jobs/{job_id}", headers=headers_b).status_code == 403
            )
            assert (
                client_b.post(
                    f"/api/v1/compute/jobs/{job_id}/cancel", headers=headers_b
                ).status_code
                == 403
            )

            # Viewer C cannot see unshared job
            assert (
                client_v.get(f"/api/v1/compute/jobs/{job_id}", headers=headers_v).status_code == 403
            )

            # Separate Worker process consumes the queued job and runs deterministic RDKit audit
            worker = ComputeWorker(
                store=app.state.dependencies.compute_store,
                queue=queue,
                auth_store=app.state.dependencies.auth_store,
                worker_id="worker-test-1",
            )
            processed_id = worker.run_once(timeout_seconds=0.1)
            assert processed_id == job_id

            status_a = client_a.get(f"/api/v1/compute/jobs/{job_id}", headers=headers_a)
            assert status_a.status_code == 200
            payload = status_a.json()
            assert payload["status"] == "COMPLETED"
            assert payload["worker_id"] == "worker-test-1"
            assert payload["result"]["chemistry_backend"] in {"rdkit", "builtin_smiles_graph"}
            assert "manifest.json" in payload["artifacts"]

            # Download artifact with SHA-256 verification header
            dl_a = client_a.get(
                f"/api/v1/compute/jobs/{job_id}/artifacts/aidd_audit_report.md",
                headers=headers_a,
            )
            assert dl_a.status_code == 200
            expected_sha = dl_a.headers["x-bioagent-sha256"]
            assert sha256(dl_a.content).hexdigest() == expected_sha

            # Researcher A shares job with Viewer C -> read & download allowed, cancel forbidden
            share = client_a.post(
                f"/api/v1/compute/jobs/{job_id}/share",
                json={"username": "view_c"},
                headers=headers_a,
            )
            assert share.status_code == 200, share.text

            assert (
                client_v.get(f"/api/v1/compute/jobs/{job_id}", headers=headers_v).status_code == 200
            )
            dl_v = client_v.get(
                f"/api/v1/compute/jobs/{job_id}/artifacts/manifest.json",
                headers=headers_v,
            )
            assert dl_v.status_code == 200
            assert (
                client_v.post(
                    f"/api/v1/compute/jobs/{job_id}/cancel", headers=headers_v
                ).status_code
                == 403
            )

            # Cancel a queued job before worker executes it
            queued_job = client_a.post(
                "/api/v1/compute/jobs",
                data={"job_type": "aidd_molecule_audit", "use_demo": "true"},
                headers=headers_a,
            ).json()["job_id"]
            cancel_resp = client_a.post(
                f"/api/v1/compute/jobs/{queued_job}/cancel",
                headers=headers_a,
            )
            assert cancel_resp.status_code == 200
            assert cancel_resp.json()["status"] == "CANCELLED"
            # Worker skips cancelled job cleanly
            assert worker.run_once(timeout_seconds=0.1) == queued_job
            assert (
                client_a.get(f"/api/v1/compute/jobs/{queued_job}", headers=headers_a).json()[
                    "status"
                ]
                == "CANCELLED"
            )

        # Admin can inspect audit logs and trigger stale job recovery
        audit_resp = admin_client.get("/api/v1/auth/audit-logs", headers=admin_headers)
        assert audit_resp.status_code == 200
        actions = {row["action"] for row in audit_resp.json()["events"]}
        expected_actions = {
            "login_success",
            "user_create",
            "job_submit",
            "job_share",
            "artifact_download",
        }
        assert expected_actions <= actions

        recover_resp = admin_client.post(
            "/api/v1/compute/jobs/recover",
            json={"stale_after_seconds": 60},
            headers=admin_headers,
        )
        assert recover_resp.status_code == 200
        assert "recovered_job_ids" in recover_resp.json()


def test_server_mode_protects_workbench_and_exposes_auth_status(tmp_path: Path) -> None:
    queue = _FakeRedisQueue(available=True)
    app = create_app(
        settings=_server_settings(tmp_path),
        overrides={"compute_queue": queue},
    )
    with TestClient(app) as client:
        # Public status endpoint reports server mode and unauthenticated state
        status_anon = client.get(
            "/api/v1/auth/status",
            headers={"Host": "bio.example.internal"},
        )
        assert status_anon.status_code == 200
        assert status_anon.json()["deploy_mode"] == "server"
        assert status_anon.json()["authenticated"] is False

        # Control-center routes must reject unauthenticated callers in server mode
        blocked = client.post(
            "/api/v1/control-center/aidd/demo",
            json={},
            headers={"Host": "bio.example.internal"},
        )
        assert blocked.status_code == 401

        # Admin logs in and creates a viewer and a researcher
        admin_headers = _login(client, "root_admin", "AdminStrongPassword!2026")
        status_authed = client.get(
            "/api/v1/auth/status",
            headers={"Host": "bio.example.internal"},
        )
        assert status_authed.status_code == 200
        assert status_authed.json()["authenticated"] is True
        assert status_authed.json()["user"]["role"] == "admin"

        for username, password, role in (
            ("r_user", "Researcher!2026", "researcher"),
            ("v_user", "ViewerUser!2026", "viewer"),
        ):
            r = client.post(
                "/api/v1/auth/users",
                json={"username": username, "password": password, "role": role},
                headers=admin_headers,
            )
            assert r.status_code == 201

        viewer_client = TestClient(app)
        viewer_headers = _login(viewer_client, "v_user", "ViewerUser!2026")
        # Viewer is read-only on workbench/control-center mutations
        viewer_mut = viewer_client.post(
            "/api/v1/control-center/aidd/demo",
            json={},
            headers=viewer_headers,
        )
        assert viewer_mut.status_code == 403

        res_client = TestClient(app)
        res_headers = _login(res_client, "r_user", "Researcher!2026")
        # Researcher can run control-center AIDD demo using session cookie + session CSRF
        res_ok = res_client.post(
            "/api/v1/control-center/aidd/demo",
            json={},
            headers=res_headers,
        )
        assert res_ok.status_code == 201, res_ok.text
