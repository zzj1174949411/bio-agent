from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings


def test_catalog_and_constraint_check_are_read_only(tmp_path: Path) -> None:
    app = create_app(Settings(
        _env_file=None, deepseek_api_key=None,
        data_dir=tmp_path / "data", runs_dir=tmp_path / "runs",
        checkpoint_db=tmp_path / "checkpoint.sqlite",
        workbench_db=tmp_path / "workbench.sqlite",
    ))
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        root = "/api/v1/workflows"
        assert client.post(f"{root}/tool-check", json={
            "constraint": {"mode": "auto"},
        }).status_code == 403
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        listed = client.get(f"{root}/capabilities")
        assert listed.status_code == 200
        tools = {item["id"]: item for item in listed.json()["items"]}
        assert tools["deseq2"]["status"] == "verified"
        assert "entrypoint" not in listed.text and "renv.lock" not in listed.text
        blocked = client.post(f"{root}/tool-check", json={"constraint": {"tool_id": "edgeR"}})
        assert blocked.status_code == 200
        assert blocked.json() == {"selected": None, "reason": "TOOL_UNAVAILABLE"}
        assert not list((tmp_path / "runs").iterdir())
        foreign = client.post(f"{root}/tool-check", json={
            "constraint": {"tool_id": "deseq2", "method_evidence": [str(uuid4())]},
        })
        assert foreign.status_code == 422
        assert "METHOD_EVIDENCE_NOT_SELECTED" in foreign.text
