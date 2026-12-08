from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_usage_empty_filters_price_and_local_boundary(tmp_path):
    settings = Settings(
        _env_file=None,
        deepseek_api_key=None,
        data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
        knowledge_dir=tmp_path / "knowledge",
    )
    app = create_app(settings, {"planner": object(), "executor": object(), "graph": object()})
    with TestClient(app, base_url="http://localhost") as client:
        route = "/api/v1/control-center/usage"
        response = client.get(route)
        assert response.status_code == 200
        assert response.json()["summary"]["total_tokens"] is None
        assert client.get(route, headers={"origin": "https://attacker.test"}).status_code == 403
        assert client.get(route + "?limit=1000").status_code == 422
        profile = app.state.dependencies.model_profiles.create(
            label="local",
            provider="ollama",
            model="m",
            base_url="http://localhost:11434",
            structured_method="function_calling",
            thinking="default",
        )
        payload = dict(
            profile_id=str(profile.id),
            expected_revision=profile.revision,
            input_per_million="1",
            output_per_million="2",
            currency="CNY",
        )
        prices = "/api/v1/control-center/prices"
        assert client.post(prices, json=payload).status_code == 403
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        assert client.post(prices, json={**payload, "expected_revision": 999}).status_code == 409
        assert client.post(prices, json=payload).status_code == 201
        store = app.state.dependencies.usage
        identity = str(uuid4())
        store.start(
            identity,
            {**profile.model_dump(mode="json"), "profile_id": str(profile.id)},
            source="wiki",
        )
        store.finish(
            identity,
            status="SUCCEEDED",
            usage={"input_tokens": 5, "output_tokens": 2, "total_tokens": 7},
        )
        data = client.get(route + "?source=wiki").json()
        assert data["total"] == 1 and data["items"][0]["cost"] == "0.000009"
        assert client.get(route + "?source=rag_ask").json()["total"] == 0
        assert client.get(route + "?since=2026-01-01").status_code == 422
        assert "base_url" not in client.get(prices).text
