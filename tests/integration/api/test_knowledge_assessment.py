import asyncio
import json
import time
from hashlib import sha256
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.knowledge.service import KnowledgeService


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(KnowledgeService, "start", lambda *_: None)
    app = create_app(Settings(
        _env_file=None, deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite", knowledge_dir=tmp_path / "knowledge",
    ))
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


def test_only_ingest_and_replay_share_one_durable_run(client):
    token = client.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
    headers = {"X-CSRF-Token": token}
    base = client.post("/api/v1/knowledge/bases", json={"name": "Test"}, headers=headers)

    config = {"mode": "ingest", "base_id": base.json()["id"], "request_id": str(uuid4())}
    request = {
        "data": {"options": json.dumps(config)},
        "files": {"files": ("example.pdf", b"%PDF-1.4 mock", "application/pdf")},
        "headers": headers,
    }
    first = client.post("/api/v1/knowledge/assessments", **request)
    assert first.status_code == 202, first.text
    second = client.post("/api/v1/knowledge/assessments", **request)
    assert second.status_code == 202
    assert second.json()["id"] == first.json()["id"]
    history = client.get("/api/v1/knowledge/assessments").json()["items"]
    assert history[0]["id"] == first.json()["id"]



ROOT = "/api/v1/knowledge"
PDF = b"%PDF-1.4 synthetic measurement"
ARTICLE = "A control sample was kept at 20 degrees Celsius."
REFERENCE = "GOLD_ONLY_SENTINEL: 20 degrees Celsius"


class Embedding:
    identity = "fixture/assessment"
    dimension = 3

    def __init__(self):
        self.inputs = []

    def encode(self, texts, *, query=False):
        self.inputs.extend(texts)
        return [[1.0, 0.0, 0.0] for _ in texts]


def publish_pdf(store):
    job = store.claim()
    assert job
    folder = store.job_dir(job["id"])
    folder.mkdir()
    for name in ["docling.json", "settings.json", "models.json"]:
        (folder / name).write_bytes(b"{}")
    digest = sha256(b"{}").hexdigest()
    payload = {
        "source_sha256": job["source_sha256"],
        "parser_version": "mock",
        "settings_sha256": digest, "models_sha256": digest, "raw_sha256": digest,
        "page_count": 1, "elements": [{
            "id": "#/text/1", "kind": "text", "order": 0, "text": ARTICLE,
            "locations": [{"page": 1, "bbox": [0, 0, 10, 10], "origin": "TOPLEFT"}],
        }],
        "warnings": [], "assets": [],
    }
    (folder / "parsed.json").write_text(json.dumps(payload), encoding="utf-8")
    assert store.publish(job["id"])


def authorized(client):
    client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
    return client.post(ROOT + "/bases", json={"name": "Assessment fixture"}).json()["id"]


def dataset(client):
    questions = [{
        "id": "q1", "question": "At which temperature was the control kept?",
        "reference_answer": REFERENCE, "reference_claims": ["The temperature was 20 °C"],
        "answerable": True, "evidence": [{
            "source_sha256": sha256(PDF).hexdigest(), "page": 1, "quote": ARTICLE,
        }],
    }, {
        "id": "q2", "question": "What was the stated pressure?", "answerable": False,
    }]
    response = client.post(ROOT + "/assessment-datasets", json={
        "schema_version": "knowledge-assessment.v1", "name": "Portable", "questions": questions,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def options(base, dataset_id, profile, **budget):
    return {
        "base_id": base, "dataset_id": dataset_id, "request_id": str(uuid4()),
        "mode": "import", "generate_model_id": str(profile.id), "judge_model_id": str(profile.id),
        "budget": {"calls": 2, "input_bytes": 32000, "output_tokens": 400, "per_output_tokens": 200,
                   **budget},
    }


def submit(client, payload, *, pdf=True):
    response = client.post(
        ROOT + "/assessments", data={"options": json.dumps(payload)},
        files={"files": ("paper.pdf", PDF, "application/pdf")} if pdf else None,
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def poll(client, key, predicate):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        run = client.get(ROOT + f"/assessments/{key}").json()
        if predicate(run):
            return run
        time.sleep(0.05)
    pytest.fail(f"Unexpected assessment state: {run.get('status')} · {run.get('error_code')}")


def terminal(run):
    return run["status"] in {"COMPLETED", "FAILED", "CANCELLED", "INTERRUPTED"}


@pytest.fixture
def model(client, monkeypatch):
    pytest.importorskip("qdrant_client")
    deps = client.app.state.dependencies
    embedding = Embedding()
    deps.retrieval_engine._embedding = embedding
    profile = deps.model_profiles.create(
        label="Fixture only", provider="deepseek", model="deepseek-v4-flash",
        base_url="https://api.deepseek.com", thinking="disabled",
        structured_method="function_calling",
    )

    from pydantic import SecretStr

    monkeypatch.setattr(deps.model_profiles, "_credential", lambda _: SecretStr("synthetic"))
    calls = []
    observer = {"cancel_during": None, "cancelled": False}

    async def transport(request):
        body = json.loads(request.content)
        calls.append(body)
        prompt = json.loads(body["messages"][-1]["content"])
        if len(calls) == observer["cancel_during"]:
            try:
                await asyncio.sleep(60)
            except asyncio.CancelledError:
                observer["cancelled"] = True
        if "actual_answer" in prompt:
            content = {
                "correctness": "correct", "faithfulness": "correct", "covered_claims": [1],
                "supported_citations": prompt["actual_citations"], "unsupported_claims": [],
                "numbers_and_units": "correct", "abstention": None, "reason": "Shows 20 °C.",
            }
        else:
            content = {"answer": "20 °C.", "citations": [prompt["evidence"][0]["chunk_id"]]}
        return httpx.Response(200, json={
            "object": "chat.completion", "id": "mock-chat", "created": 1,
            "model": "deepseek-v4-flash", "usage": {
                "prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
            }, "choices": [{
                "index": 0, "message": {"role": "assistant", "content": json.dumps(content)},
                "finish_reason": "stop",
            }],
        })

    def factory(**kwargs):
        mocked = httpx.MockTransport(transport)
        return ChatOpenAI(
            **kwargs, http_client=httpx.Client(transport=mocked),
            http_async_client=httpx.AsyncClient(transport=mocked),
        )

    monkeypatch.setattr("bioagent.models.adapters.ChatOpenAI", factory)
    return deps, profile, embedding, calls, observer


def test_auto_pipeline_freezes_scope_reviews_two_calls_and_preserves_total(client, model):
    deps, profile, embedding, calls, _ = model
    base = authorized(client)
    dataset_id = dataset(client)
    payload = options(base, dataset_id, profile)
    key = submit(client, payload)
    publish_pdf(deps.knowledge_service.store)
    run = poll(client, key, terminal)
    assert run["status"] == "COMPLETED", run
    assert len(run["sources"]) == 1 and set(run["questions"]) == {"q1", "q2"}
    assert run["questions"]["q1"]["metrics"] == [1.0, 1.0]
    assert run["questions"]["q2"]["anchor_status"] == "NO_ANNOTATION"
    assert run["questions"]["q2"]["phases"]["generate"]["status"] == "BUDGET_EXHAUSTED"
    q1 = run["questions"]["q1"]
    assert q1["phases"]["judge"]["judgment"]["correctness"] == "correct"
    assert len(calls) == 2 and all(body["max_tokens"] == 200 for body in calls)
    assert all("tools" not in body for body in calls)
    assert REFERENCE not in json.dumps(calls[0])
    assert REFERENCE in calls[1]["messages"][-1]["content"]
    assert not any("GOLD_ONLY_SENTINEL" in text for text in embedding.inputs)
    assert deps.usage.query(task_id=key)["summary"]["total_tokens"] == 240
    assert submit(client, payload) == key
    assert len(calls) == 2
    other = submit(client, {
        **payload, "request_id": str(uuid4()), "mode": "indexed",
        "document_ids": list(run["sources"]), "generate_model_id": None, "judge_model_id": None,
    }, pdf=False)
    existing = poll(client, other, terminal)
    assert existing["sources"] == run["sources"]
    assert len(calls) == 2
    ref = q1["phases"]["generate"]["citations"][0]
    assert client.post(ROOT + "/evidence/validate", json=ref).status_code == 200
    deps.retrieval_engine.build(ref["document_id"])
    assert client.post(ROOT + "/evidence/validate", json=ref).status_code == 409


def test_cancel_ignores_late_judge_and_audits_attempt(client, model):
    deps, profile, _, calls, observer = model
    observer["cancel_during"] = 2
    key = submit(client, options(authorized(client), dataset(client), profile))
    publish_pdf(deps.knowledge_service.store)
    poll(client, key, lambda run: len(calls) == 2 or terminal(run))
    assert len(calls) == 2
    response = client.post(ROOT + f"/assessments/{key}/cancel")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "CANCELLED"
    for _ in range(100):
        if observer["cancelled"]:
            break
        time.sleep(0.02)
    assert observer["cancelled"]
    run = client.get(ROOT + f"/assessments/{key}").json()
    assert run["questions"]["q1"]["phases"]["judge"]["status"] == "CANCELLED"
    usage = deps.usage.query(task_id=key)["items"]
    assert {item["status"] for item in usage} == {"SUCCEEDED", "CANCELLED"}
    assert len(calls) == 2


def test_ingestion_failure_has_no_calls_and_can_resume(client, model):
    deps, profile, _, calls, _ = model
    key = submit(client, options(authorized(client), dataset(client), profile))
    store = deps.knowledge_service.store
    job = store.claim()
    store.fail(job["id"], "FIXTURE_PARSE_FAILED")
    failed = poll(client, key, terminal)
    assert failed["status"] == "FAILED" and not calls
    assert failed["questions"]["q1"]["status"] == "NOT_RUN"
    assert client.post(ROOT + f"/assessments/{key}/resume").status_code == 200
    poll(client, key, lambda run: run["status"] == "PARSING")
    publish_pdf(store)
    assert poll(client, key, terminal)["status"] == "COMPLETED"


def test_portable_versions_validate_without_echoing_reference(client):
    authorized(client)
    first_key = dataset(client)
    listing = client.get(ROOT + "/assessment-datasets")
    assert listing.status_code == 200
    assert first_key == listing.json()["items"][0]["id"]
    assert dataset(client) == first_key
    assert REFERENCE not in listing.text
    example = client.get(ROOT + "/assessment-datasets/example").json()
    example["questions"][0]["answerable"] = "false"
    example["questions"][0]["reference_answer"] = REFERENCE
    invalid = client.post(ROOT + "/assessment-datasets", json=example)
    assert invalid.status_code == 422 and REFERENCE not in invalid.text

def test_cancels_owned_parse_but_preserves_shared_parse_and_index(client, model, monkeypatch):
    deps, _, _, calls, _ = model
    library = authorized(client)
    engine = deps.retrieval_engine
    process_index = engine.run_one
    monkeypatch.setattr(engine, "run_one", lambda: False)
    first = {"mode": "ingest", "base_id": library, "request_id": str(uuid4())}
    own_parse = submit(client, first)
    cancelled = client.post(ROOT + f"/assessments/{own_parse}/cancel").json()
    assert next(iter(cancelled["documents"].values()))["status"] == "CANCELLED"
    assert not engine.store.claim()

    other_base = client.post(ROOT + "/bases", json={"name": "Shared"}).json()["id"]
    first["base_id"] = other_base
    owner = submit(client, {**first, "request_id": str(uuid4())})
    observer = submit(client, {**first, "request_id": str(uuid4())})
    publish_pdf(engine.store)
    a = poll(client, owner, lambda run: run["status"] == "INDEXING")
    b = poll(client, observer, lambda run: run["status"] == "INDEXING")
    first_doc = next(iter(a["documents"].values()))
    second_doc = next(iter(b["documents"].values()))
    assert first_doc["index_job"] == second_doc["index_job"]
    assert first_doc["index_owned"] and not second_doc["index_owned"]
    assert client.post(ROOT + f"/assessments/{owner}/cancel").json()["status"] == "CANCELLED"
    assert engine.catalog.job(first_doc["index_job"]).status == "QUEUED"
    assert process_index()
    assert poll(client, observer, terminal)["status"] == "COMPLETED"
    assert not calls


def test_recovery_preserves_completed_judgment_and_unknown_reservation(client, model):
    deps, profile, _, calls, _ = model
    key = submit(client, options(authorized(client), dataset(client), profile))
    publish_pdf(deps.knowledge_service.store)
    original = poll(client, key, terminal)
    assert original["status"] == "COMPLETED", original["error_code"]
    assert len(calls) == 2
    service = deps.knowledge_assessment
    with service.knowledge._db():
        original["status"] = "EVALUATING"
        original["questions"]["q1"]["status"] = "RUNNING"
        original["questions"]["q2"]["status"] = "RUNNING"
        original["questions"]["q2"]["phases"]["generate"] = {"status": "RESERVED"}
        service.store.save(original)
        service._recover()
    recovered = client.get(ROOT + f"/assessments/{key}").json()
    assert recovered["status"] == "INTERRUPTED"
    assert recovered["questions"]["q2"]["phases"]["generate"]["status"] == "INTERRUPTED_UNKNOWN"
    client.post(ROOT + f"/assessments/{key}/resume")
    resumed = poll(client, key, terminal)
    assert resumed["status"] == "COMPLETED"
    assert resumed["questions"]["q1"]["phases"]["judge"]["judgment"]
    assert len(calls) == 2


def test_input_over_limit_skips_call_and_keeps_retrieval_score(client, model):
    deps, profile, _, calls, _ = model
    payload = options(authorized(client), dataset(client), profile, per_input_bytes=1000)
    key = submit(client, payload)
    publish_pdf(deps.knowledge_service.store)
    result = poll(client, key, terminal)
    assert result["status"] == "COMPLETED"
    assert result["questions"]["q1"]["metrics"] == [1.0, 1.0]
    assert result["questions"]["q1"]["phases"]["generate"]["status"] == "INPUT_LIMIT"
    assert not calls and result["reserved"]["calls"] == 0

def test_model_revision_change_blocks_calls_without_discarding_lookup(client, model):
    deps, profile, _, calls, _ = model
    key = submit(client, options(authorized(client), dataset(client), profile))
    deps.model_profiles.update(profile.id, expected_revision=profile.revision, label="Changed")
    publish_pdf(deps.knowledge_service.store)
    result = poll(client, key, terminal)
    assert result["status"] == "COMPLETED"
    q1 = result["questions"]["q1"]
    assert q1["metrics"] == [1.0, 1.0]
    assert q1["phases"]["generate"]["status"] == "ASSESSMENT_MODEL_CHANGED"
    assert not calls
