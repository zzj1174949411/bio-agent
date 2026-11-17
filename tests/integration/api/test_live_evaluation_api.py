import time
from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_live_api_preflight_start_poll_cancel_and_csrf(tmp_path):
    settings = Settings(
        _env_file=None,
        deepseek_api_key=None,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    )
    app = create_app(settings, {"planner": object(), "executor": object(), "graph": object()})
    with TestClient(app, base_url="http://localhost") as client:
        root = "/api/v1/control-center/evaluations/live"
        assert client.get(root + "/jobs").status_code == 200
        profiles = app.state.dependencies.model_profiles
        profile = profiles.create(
            label="fixture",
            provider="ollama",
            model="fixture",
            base_url="http://localhost:11434",
            structured_method="function_calling",
            thinking="disabled",
        )
        payload = dict(
            target="agent",
            model_profile_id=str(profile.id),
            expected_revision=1,
            dataset={
                "dataset_id": "fixture",
                "kind": "synthetic_example",
                "questions": [
                    {"id": "one", "question": "hello", "category": "answer", "rubric": "answer"}
                ],
            },
            max_calls=1,
        )
        assert client.post(root + "/preflight", json=payload).status_code == 403
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        preview = client.post(root + "/preflight", json=payload)
        assert preview.status_code == 200, preview.text
        assert app.state.dependencies.usage.query()["total"] == 0
        assert (
            client.post(
                root + "/jobs",
                json={
                    "request": payload,
                    "preflight_sha256": "0" * 64,
                    "client_request_id": str(uuid4()),
                },
            ).status_code
            == 409
        )

        async def question(*args):
            return dict(status="COMPLETED", answer="fixture", reason=None, citations=[])

        app.state.dependencies.live_evaluations._question = question
        body = {
            "request": payload,
            "preflight_sha256": preview.json()["sha256"],
            "client_request_id": str(uuid4()),
        }
        started = client.post(root + "/jobs", json=body)
        assert started.status_code == 202, started.text
        identity = started.json()["id"]
        assert client.post(root + "/jobs", json=body).json()["id"] == identity
        for _ in range(100):
            job = client.get(root + "/jobs/" + identity).json()
            if job["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.01)
        assert job["status"] == "COMPLETED" and job["result_id"]
        assert "request" not in job and "protocol" not in job
        assert client.post(root + "/jobs/" + identity + "/cancel").json()["status"] == "COMPLETED"
        assert (
            client.get(root + "/jobs", headers={"origin": "https://attacker.test"}).status_code
            == 403
        )
