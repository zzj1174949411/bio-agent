import json
from pathlib import Path

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_center_preflight_offline_agent_scoring_and_export(tmp_path):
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
        root = "/api/v1/control-center/evaluations"
        assert client.get(root).status_code == 200
        assert client.post(root + "/agent-baseline").status_code == 403
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        response = client.post(root + "/agent-baseline")
        assert response.status_code == 201
        agent = response.json()
        assert agent["target"] == "agent" and agent["execution"] == "mock"
        assert agent["checks_total"] >= 8 and agent["checks_passed"] == agent["checks_total"]
        assert agent["mean_all"] is None
        bad_score = client.patch(
            root + f"/{agent['id']}/scores/{agent['rows'][0]['question_id']}",
            json={"expected_revision": 1, "scores": {"correct": True}},
        )
        assert bad_score.status_code == 422
        dataset = json.loads(
            (Path(__file__).parents[3] / "evals/literature/example.json").read_text(
                encoding="utf-8"
            )
        )
        rag = client.post(root + "/rag-preflight", json={"dataset": dataset, "split": "all"}).json()
        assert rag["target"] == "rag" and rag["counts"] == {"NOT_RUN": 2}
        result = client.patch(
            root + f"/{rag['id']}/scores/demo_table",
            json={"expected_revision": 1, "scores": {"correct": 1}},
        )
        assert result.status_code == 422
        assert client.get(root + "?target=rag").json()["total"] == 1
        assert (
            client.get(root + f"/{agent['id']}/export")
            .headers["content-disposition"]
            .startswith("attachment;")
        )
        assert client.get(root, headers={"origin": "https://attacker.test"}).status_code == 403
        assert app.state.dependencies.usage.query()["total"] == 0
