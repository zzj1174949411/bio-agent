import time
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.models import TurnModelSnapshot
from bioagent.workbench.turns import PreparedChat

ROOT = Path(__file__).resolve().parents[3]
SNAPSHOT = TurnModelSnapshot(
    provider="ollama", model="mock", base_url="http://localhost:11434", revision=1,
    structured_method="function_calling", thinking="default",
)


def test_chat_proposes_workflow_and_user_approval_runs_real_analysis(tmp_path, monkeypatch):
    for library in (ROOT / "renv" / "library").glob("*/R-*/**/DESeq2"):
        monkeypatch.setenv("R_LIBS", str(library.parent))
        break
    proposal = {}

    def prepare(*args):
        async def stream(messages):
            yield proposal
        return PreparedChat(SNAPSHOT, stream)

    settings = Settings(
        _env_file=None, harness_v2=False,  # This fixture yields legacy action dictionaries.
        deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "checkpoints.sqlite",
        workbench_db=tmp_path / "workbench.sqlite",
    )
    app = create_app(settings, {"chat_model_factory": prepare})

    def wait_turn(client, identity):
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            turn = client.get(f"/api/v1/workbench/turns/{identity}").json()
            if turn["status"] not in {"QUEUED", "RUNNING"}:
                return turn
            time.sleep(0.03)
        pytest.fail("turn did not settle")

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        def create_conversation(title):
            project = client.post("/api/v1/workbench/projects", json={"title": title}).json()
            return client.post("/api/v1/workbench/conversations", json={
                "project_id": project["id"], "title": title,
            }).json()["id"]

        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        chat = create_conversation("Research")
        other = create_conversation("Other")
        uploaded = client.post("/api/v1/datasets", files={
            name: (f"{name}.csv", (ROOT / "tests" / "fixtures" / f"{name}_deseq2.csv").read_bytes())
            for name in ("counts", "metadata")
        })
        assert uploaded.status_code == 201
        dataset = uploaded.json()["dataset_id"]
        proposal.update(kind="plan_workflow", draft={"title": "Differential expression", "steps": [{
            "id": "fit", "title": "AD relative to Control",
            "input": {"kind": "raw_counts", "dataset_id": dataset},
            "tool": {"mode": "auto"},
            "comparison": {"factor": "condition", "numerator": "AD", "denominator": "Control"},
            "options": {"lfc_shrink": False},
            "outputs": [{"id": "plot", "kind": "figure", "name": "pca.png"},
                        {"id": "report", "kind": "report", "name": "report.html"}],
        }]})

        def send(conversation, text, ids):
            reply = client.post(f"/api/v1/workbench/conversations/{conversation}/turns", json={
                "client_request_id": str(uuid4()), "text": text, "dataset_ids": ids,
                "profile_id": str(uuid4()),
            })
            assert reply.status_code == 202
            return wait_turn(client, reply.json()["id"])

        foreign = send(other, "Plan a workflow with DESeq2", [])
        assert foreign["error_code"] == "DATASET_NOT_SELECTED"
        denied = send(chat, "用 edgeR 做多步骤分析", [dataset])
        assert denied["error_code"] == "TOOL_UNAVAILABLE"
        stored = send(chat, "用 DESeq2 1.50.2 做分析流程", [dataset])
        assert stored["status"] == "COMPLETED", stored
        url = f"/api/v1/workflows/conversations/{chat}/latest"
        workflow = client.get(url).json()
        assert workflow["status"] == "AWAITING_APPROVAL"
        assert workflow["plan"]["steps"][0]["step"]["tool"]["mode"] == "required"
        assert workflow["plan"]["steps"][0]["step"]["tool"]["version"] == "1.50.2"
        assert client.get(f"/api/v1/workflows/conversations/{other}/latest").json() is None
        proposal.update(workflow_id=workflow["id"], revision=workflow["revision"])
        unchanged = send(chat, "What does this estimate mean?", [dataset])
        assert unchanged["error_code"] == "WORKFLOW_AMENDMENT_NOT_REQUESTED"
        evidence_id, base = uuid4(), uuid4()
        knowledge = app.state.dependencies.turn_service.services.knowledge
        monkeypatch.setattr(knowledge, "resolve_bundles", lambda *_: (
            SimpleNamespace(reference=SimpleNamespace(base_id=base)),
        ))
        monkeypatch.setattr(knowledge, "snapshot", lambda _: ())
        app.state.dependencies.workbench.set_evidence_selection(UUID(chat), (evidence_id,))
        proposal["draft"]["steps"][0]["tool"] = {
            "mode": "auto", "method_evidence": [str(evidence_id)],
        }
        proposal["draft"]["steps"][0]["options"]["alpha"] = 0.10
        amended = send(chat, "按选中的文献修改工作流的 FDR 为 0.10", [dataset])
        assert amended["status"] == "COMPLETED", amended
        workflow = client.get(url).json()
        assert workflow["revision"] == 2
        revised_step = workflow["plan"]["steps"][0]["step"]
        assert revised_step["options"]["alpha"] == 0.10
        assert revised_step["tool"]["method_evidence"] == [str(evidence_id)]
        assert workflow["plan"]["steps"][0]["step"]["tool"]["version"] == "1.50.2"
        assert not list((tmp_path / "runs").iterdir())
        approved = client.post(f"/api/v1/workflows/runs/{workflow['id']}/approve", json={
            "revision": workflow["revision"], "sha256": workflow["plan"]["sha256"],
        })
        assert approved.status_code == 200
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            workflow = client.get(url).json()
            if workflow["status"] == "COMPLETED":
                break
            assert workflow["status"] in {"APPROVED", "RUNNING"}, workflow
            time.sleep(0.15)
        else:
            pytest.fail("workflow did not finish independently of the chat")
        assert workflow["steps"][0]["qc_status"] in {"PASS", "WARN"}
        assert len(workflow["steps"][0]["artifacts"]) == 2
        for output in workflow["steps"][0]["artifacts"]:
            uri = f"/api/v1/runs/{output['run_id']}/artifacts/{output['artifact_id']}"
            artifact = client.get(uri)
            assert artifact.status_code == 200
            assert sha256(artifact.content).hexdigest() == output["sha256"]
