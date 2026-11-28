from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.knowledge.store import KnowledgeStore
from bioagent.services.research import GenomePlan


def settings(tmp_path):
    return Settings(
        _env_file=None, deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite", knowledge_dir=tmp_path / "knowledge",
    )


def test_monitor_jobs_current_revision_deleted_and_reopened(tmp_path):
    store = KnowledgeStore(tmp_path)
    base = store.create_base("papers")
    doc = store.import_pdf(base["id"], "private.pdf", b"%PDF-fixture")["document"]
    first = store.monitor_jobs(limit=501)
    assert len(first) == 1 and first[0]["id"] == doc["job"]["id"]
    store.fail(doc["job"]["id"], "SYNTHETIC")
    retry = store.retry(doc["id"])
    assert KnowledgeStore(tmp_path).monitor_jobs(limit=501)[0]["id"] == retry["id"]
    store.delete_base(base["id"])
    assert store.monitor_jobs(limit=501) == []


def test_snapshot_real_sources_and_local_boundary(tmp_path):
    configured = settings(tmp_path)
    app = create_app(configured)
    route = "/api/v1/control-center/snapshot"
    with TestClient(app, base_url="http://localhost") as client:
        deps = app.state.dependencies
        run = str(uuid4())
        deps.run_repository.write(run, {
            "run_id": run, "dataset_id": str(uuid4()), "status": "AWAITING_APPROVAL",
            "plan_revision": 1,
        })
        store = deps.knowledge_service.store
        base = store.create_base("papers")
        doc = store.import_pdf(base["id"], "private.pdf", b"%PDF-fixture")["document"]
        response = client.get(route)
        assert response.status_code == 200, response.text
        data = response.json()
        assert {t["source_id"] for t in data["tasks"]} == {"bioagent", "rag"}
        assert data["counts"]["WAITING"] == 1 and data["counts"]["QUEUED"] == 1
        assert all(t["started_at"] is None for t in data["tasks"])
        assert next(t for t in data["tasks"] if t["source_id"] == "rag")["title"] == (
            "文献处理 · private.pdf"
        )
        assert store.job(doc["job"]["id"])["status"] == "QUEUED"  # GET never starts work
        assert client.get(route, headers={"host": "attacker.test"}).status_code == 403
        assert client.get(route, headers={"origin": "https://attacker.test"}).status_code == 403
        assert client.post(route).status_code == 403  # boundary before method dispatch
        bootstrap = client.get("/api/v1/workbench/bootstrap").json()
        client.headers["X-CSRF-Token"] = bootstrap["csrf_token"]
        assert client.post(route).status_code in {404, 405}


def test_invalid_completed_is_not_success_and_corrupt_index_is_visible(tmp_path):
    app = create_app(settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        repo = app.state.dependencies.run_repository
        for status in ("COMPLETED", "RUNNING"):
            run = str(uuid4())
            path = repo.write(run, {"run_id": run, "dataset_id": str(uuid4()), "status": status})
            if status == "RUNNING":
                path.write_text("not json private-secret", encoding="utf-8")
        response = client.get("/api/v1/control-center/snapshot")
        assert response.status_code == 200
        data = response.json()
        assert data["counts"]["UNKNOWN"] == 2 and data["counts"]["SUCCEEDED"] == 0
        assert data["sources"][0]["availability"] == "DEGRADED"
        assert "private-secret" not in response.text
        corrupt = next(t for t in data["tasks"] if t["raw_status"] == "UNKNOWN")
        assert corrupt["updated_at"] is None


def test_unavailable_rag_preserves_analysis_and_does_not_expose_error(tmp_path, monkeypatch):
    app = create_app(settings(tmp_path))
    with TestClient(app, base_url="http://localhost") as client:
        deps = app.state.dependencies
        run = str(uuid4())
        deps.run_repository.write(run, {
            "run_id": run, "dataset_id": str(uuid4()), "status": "RUNNING",
        })

        def broken(**kwargs):
            raise OSError("private-key C:/private/database.sqlite")

        monkeypatch.setattr(deps.knowledge_service.store, "monitor_jobs", broken)
        response = client.get("/api/v1/control-center/snapshot")
        assert response.status_code == 200
        assert response.json()["counts"]["RUNNING"] == 1
        assert response.json()["sources"][1]["availability"] == "UNAVAILABLE"
        assert "private-key" not in response.text and "database.sqlite" not in response.text


@pytest.mark.parametrize(("state", "expected"), [
    ("AWAITING_APPROVAL", "WAITING"), ("COMPLETED", "SUCCEEDED"),
    ("FAILED", "FAILED"), ("INTERRUPTED", "UNKNOWN"),
])
def test_research_tasks_are_visible_without_executing_or_exposing_inputs(
    tmp_path, monkeypatch, state, expected,
):
    configured = settings(tmp_path)
    with TestClient(create_app(configured), base_url="http://localhost") as client:
        deps = client.app.state.dependencies
        project = deps.workbench.create_project("private project")
        chat = deps.workbench.create_conversation(project.id, "private question")
        run = deps.research.create(chat.id, GenomePlan(kind="genome"), {
            "vcf": b"private-input-only",
        })
        finished = datetime.now(UTC)
        if state != "AWAITING_APPROVAL":
            deps.research._write(run.model_copy(update={"status": state, "finished_at": finished}))

        def forbidden(*args, **kwargs):
            pytest.fail("monitoring must not submit or approve work")

        monkeypatch.setattr(deps.research, "approve", forbidden)
        monkeypatch.setattr(deps.research._jobs, "submit", forbidden)
        response = client.get("/api/v1/control-center/snapshot")
        assert response.status_code == 200
        task = next(t for t in response.json()["tasks"] if t["native_id"] == str(run.id))
        assert task["source_id"] == "research" and task["kind"] == "research"
        assert task["raw_status"] == state and task["status"] == expected
        assert task["evidence_status"] == "SOURCE_RECORD"
        assert task["started_at"] is None
        assert task["title"] == "VCF 变异质控"
        assert task["project_id"] == str(project.id)
        assert task["conversation_id"] == str(chat.id)
        assert task["project_title"] == "private project"
        assert task["conversation_title"] == "private question"
        # Purged or missing workbench conversations must not mark research source UNAVAILABLE.
        orphan_run = deps.research.create(uuid4(), GenomePlan(kind="genome"), {
            "vcf": b"orphan-input",
        })
        after_orphan = client.get("/api/v1/control-center/snapshot").json()
        research_src = next(s for s in after_orphan["sources"] if s["id"] == "research")
        assert research_src["availability"] != "UNAVAILABLE"
        orphan_task = next(
            t for t in after_orphan["tasks"] if t["native_id"] == str(orphan_run.id)
        )
        assert orphan_task["project_id"] is None and orphan_task["conversation_id"] is None
        assert response.json()["counts"][expected] == 1
        for private in ("private-input-only", run.digest):
            assert private not in response.text

    with TestClient(create_app(configured), base_url="http://localhost") as reopened:
        assert any(t["native_id"] == str(run.id) for t in reopened.get(
            "/api/v1/control-center/snapshot",
        ).json()["tasks"])


def test_workflow_latest_revision_is_visible_and_monitoring_does_not_advance(tmp_path):
    from bioagent.workflows.models import (
        PreparedPlan,
        PreparedStep,
        WorkflowRun,
        WorkflowStep,
        plan_digest,
    )

    with TestClient(create_app(settings(tmp_path)), base_url="http://localhost") as client:
        store = client.app.state.dependencies.workflows.store
        step = PreparedStep(
            step=WorkflowStep(
                id="fit", title="private analysis",
                input={"kind": "raw_counts", "dataset_id": uuid4()},
                tool={"tool_id": "deseq2"},
                comparison={"factor": "condition", "numerator": "A", "denominator": "B"},
                outputs=[{"id": "table", "kind": "table", "name": "all_results.csv"}],
            ), tool_id="deseq2", tool_revision="a" * 64, input_hashes=("b" * 64, "c" * 64),
        )
        plan = PreparedPlan(
            title="private analysis", steps=(step,),
            sha256=plan_digest("private analysis", (step,)),
        )
        first = WorkflowRun.new(uuid4(), plan, datetime.now(UTC))
        store.create(first)
        latest = WorkflowRun.new(first.id, plan, datetime.now(UTC), revision=2)
        store.create(latest, previous=first)
        response = client.get("/api/v1/control-center/snapshot")
        tasks = [t for t in response.json()["tasks"] if t["source_id"] == "workflow"]
        assert len(tasks) == 1
        assert tasks[0]["native_id"] == str(first.id)
        assert tasks[0]["status"] == "WAITING" and tasks[0]["kind"] == "workflow"
        assert tasks[0]["updated_at"] == latest.updated_at.isoformat().replace("+00:00", "Z")
        assert store.read(first.id).approved_at is None
        assert len(store.events(first.id)) == 2
        assert tasks[0]["title"] == "private analysis"
        assert tasks[0]["progress"]["steps"][0]["title"] == "private analysis"
        assert tasks[0]["progress"]["steps"][0]["state"] == "PENDING"


def test_unreadable_research_preserves_other_sources(tmp_path):
    configured = settings(tmp_path)
    with TestClient(create_app(configured), base_url="http://localhost") as client:
        identity = uuid4()
        directory = configured.data_dir / "research" / str(uuid4()) / str(identity)
        directory.mkdir(parents=True)
        (directory / "run.json").write_text("private-corrupt-record", encoding="utf-8")
        deps = client.app.state.dependencies
        run = str(uuid4())
        deps.run_repository.write(run, {
            "run_id": run, "dataset_id": str(uuid4()), "status": "RUNNING",
        })
        response = client.get("/api/v1/control-center/snapshot")
        sources = {s["id"]: s for s in response.json()["sources"]}
        assert sources["research"]["availability"] == "UNAVAILABLE"
        assert response.json()["counts"]["RUNNING"] == 1
        assert "private-corrupt-record" not in response.text


def test_snapshot_reports_the_current_recorded_operation(tmp_path):
    from bioagent.services.research_progress import record_progress

    configured = settings(tmp_path)
    with TestClient(create_app(configured), base_url="http://localhost") as client:
        deps = client.app.state.dependencies
        project = deps.workbench.create_project("VCF project")
        chat = deps.workbench.create_conversation(project.id, "variant quality")
        run = deps.research.create(chat.id, GenomePlan(kind="genome"), {"vcf": b"test-input"})
        deps.research._write(run.model_copy(update={"status": "RUNNING"}))
        directory = configured.data_dir / "research" / str(chat.id) / str(run.id)
        for identity in ("check_inputs", "load", "qc"):
            record_progress(directory, identity)
        response = client.get("/api/v1/control-center/snapshot").json()
        task = next(t for t in response["tasks"] if t["native_id"] == str(run.id))
        assert task["stage"] == "校验 VCF 并逐位点质控"
        assert task["started_at"] is not None
        assert task["progress"]["completed_steps"] == 2
        assert task["progress"]["steps"][2]["state"] == "RUNNING"
        assert task["progress"]["steps"][3]["state"] == "PENDING"
        # Re-saving an observed record must preserve its durable read contract.
        deps.research._write(deps.research.read(chat.id, run.id))
        assert deps.research.read(chat.id, run.id).progress.completed_steps == 2
