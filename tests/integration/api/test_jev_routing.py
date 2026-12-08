import asyncio
import json
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.models import TurnModelSnapshot
from bioagent.workbench.tool_loop import ToolLoopResult
from bioagent.workbench.turns import PreparedChat

sys.path.insert(0, str(Path(__file__).parents[2] / "unit" / "knowledge"))
from test_retrieval import BoundaryEmbedding, prepared  # noqa: E402, F401

ROOT = Path(__file__).resolve().parents[3]
WB = "/api/v1/workbench"
JEV = f"{WB}/jev-routing"
MODEL = "jev-1.14.0"
KEY = "synthetic-test-token"
SNAPSHOT = TurnModelSnapshot(
    provider="ollama",
    model="fixture-generator",
    base_url="http://localhost:11434",
    revision=1,
    structured_method="function_calling",
    thinking="default",
)


class MemoryKeyring:
    def __init__(self):
        self.values = {}

    def set(self, ref, value):
        self.values[ref] = value

    def get(self, ref):
        return self.values.get(ref)

    def delete(self, ref):
        self.values.pop(ref, None)


class CitationModel:
    async def ainvoke(self, messages):
        evidence = json.loads(messages[-1].content)["evidence"]
        return SimpleNamespace(content=json.dumps({
            "answer": "Fixture comparison grounded in the supplied source.",
            "citations": [evidence[0]["chunk_id"]],
        }))


def make_app(tmp_path, *, handler, factory, keyring=None):
    settings = Settings(
        _env_file=None, harness_v2=False,
        deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite", knowledge_dir=tmp_path / "knowledge",
    )
    return create_app(settings, {
        "chat_model_factory": factory, "secret_store": keyring or MemoryKeyring(),
        "jev_transport": httpx.MockTransport(handler),
    })


def bootstrap(client):
    client.headers["X-CSRF-Token"] = client.get(f"{WB}/bootstrap").json()["csrf_token"]


def enable(client):
    current = client.get(JEV).json()
    configured = client.put(f"{JEV}/credential", json={
        "key": KEY, "expected_revision": current["revision"],
    }).json()
    return client.patch(JEV, json={
        "enabled": True, "model": MODEL, "expected_revision": configured["revision"],
    })


def chat(client):
    project = client.post(f"{WB}/projects", json={"title": "fixture project"})
    assert project.status_code == 201, project.text
    response = client.post(f"{WB}/conversations", json={
        "title": "fixture chat", "project_id": project.json()["id"],
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def send(client, conversation, question, dataset_ids=(), request_id=None):
    endpoint = f"{WB}/conversations/{conversation}/turns"
    response = client.post(endpoint, json={
        "client_request_id": request_id or str(uuid4()), "text": question,
        "profile_id": str(UUID(int=1)), "dataset_ids": dataset_ids,
    })
    assert response.status_code == 202, response.text
    return response.json()["id"]


def wait_for_turn(client, identity):
    for _ in range(300):
        response = client.get(f"{WB}/turns/{identity}")
        assert response.status_code == 200, response.text
        turn = response.json()
        if turn["status"] not in ("QUEUED", "RUNNING"):
            return turn
        time.sleep(.02)
    pytest.fail("turn did not settle")


def decision(request, *, literature=.02, memory=.02, execution=.02):
    return httpx.Response(200, json={
        "model": json.loads(request.content)["model"],
        "answers": {
            name: {"type": "noul", "noul": probability}
            for name, probability in zip(
                ("needs_literature", "needs_personal_memory", "requests_execution"),
                (literature, memory, execution), strict=True,
            )
        },
        "usage": {"input_tokens": 44, "output_tokens": 7},
    })


async def plain_stream(messages):
    yield "Ordinary model response."


def test_settings_write_only_and_chat_entry(tmp_path):
    requests = []

    def transport(request):
        requests.append(request)
        return decision(request)

    app = make_app(tmp_path, handler=transport,
                   factory=lambda *_: PreparedChat(SNAPSHOT, plain_stream))
    with TestClient(app, base_url="http://localhost") as client:
        status = client.get(JEV)
        assert status.status_code == 200, status.text
        assert status.json()["status"] == "disabled"
        assert status.headers["cache-control"] == "no-store"
        assert client.put(f"{JEV}/credential", json={"key": KEY}).status_code == 403
        bootstrap(client)
        malformed = client.put(f"{JEV}/credential", json={
            "key": KEY + "\n", "expected_revision": status.json()["revision"],
        })
        assert malformed.status_code == 422
        assert KEY not in malformed.text
        saved = enable(client)
        assert saved.status_code == 200 and saved.json()["status"] == "configured"
        assert KEY not in saved.text and "credential_ref" not in saved.json()
        conversation = chat(client)
        request_id = str(uuid4())
        turn_id = send(client, conversation, "What is an MA plot?", request_id=request_id)
        turn = wait_for_turn(client, turn_id)
        assert turn["routing"]["route"] == "llm"
        assert turn["routing"]["source"] == "jev"
        assert send(client, conversation, "What is an MA plot?", request_id=request_id) == turn_id
        assert len(requests) == 1
        assert requests[0].headers["authorization"] == f"Bearer {KEY}"
        usage = client.get(f"/api/v1/control-center/usage?source=agent_route&task_id={turn_id}")
        row, = usage.json()["items"]
        assert (row["status"], row["total_tokens"], row["cost"]) == ("SUCCEEDED", 51, None)
        assert KEY not in usage.text and KEY not in str(turn)


def test_in_flight_turn_freezes_credential_model_and_revision(tmp_path):
    entered, release = Event(), Event()
    requests = []

    async def transport(request):
        state = json.loads(request.content)
        requests.append((request.headers["authorization"], state["model"]))
        if len(requests) == 1:
            entered.set()
            while not release.is_set():
                await asyncio.sleep(.01)
        return decision(request)

    app = make_app(tmp_path, handler=transport,
                   factory=lambda *_: PreparedChat(SNAPSHOT, plain_stream))
    with TestClient(app, base_url="http://localhost") as client:
        bootstrap(client)
        prior = enable(client).json()
        first_chat, next_chat = chat(client), chat(client)
        identity = send(client, first_chat, "What is a p value?")
        try:
            assert entered.wait(2)
            rotated = client.put(f"{JEV}/credential", json={
                "key": "next-fixture-token", "expected_revision": prior["revision"],
            })
            assert rotated.status_code == 200, rotated.text
            updated = client.patch(JEV, json={
                "expected_revision": rotated.json()["revision"], "enabled": True,
                "model": "jev-1.13.0",
            })
            assert updated.status_code == 200, updated.text
            new = wait_for_turn(client, send(client, next_chat, "什么是 p 值？"))
            assert new["routing"]["config_revision"] == updated.json()["revision"]
            cleared = client.delete(
                f"{JEV}/credential", params={"expected_revision": updated.json()["revision"]},
            )
            assert cleared.status_code == 200, cleared.text
            missing = wait_for_turn(client, send(client, next_chat, "Hello again"))
            assert missing["routing"]["reason_code"] == "JEV_MISSING_CREDENTIAL"
        finally:
            release.set()
        old = wait_for_turn(client, identity)
        assert requests == [(f"Bearer {KEY}", MODEL), ("Bearer next-fixture-token", "jev-1.13.0")]
        assert old["routing"]["config_revision"] == prior["revision"]
        assert old["routing"]["actual_model"] == MODEL


@pytest.mark.parametrize("status", [401, 429, 529])
def test_provider_failure_uses_the_legacy_model_and_records_failed_usage(tmp_path, status):
    hit = 0

    def transport(_request):
        nonlocal hit
        hit += 1
        return httpx.Response(status, text="Fixture provider body must remain private")

    app = make_app(tmp_path, handler=transport,
                   factory=lambda *_: PreparedChat(SNAPSHOT, plain_stream))
    with TestClient(app, base_url="http://localhost") as client:
        bootstrap(client)
        conversation = chat(client)
        disabled = wait_for_turn(client, send(client, conversation, "What is an MA plot?"))
        assert disabled["routing"]["reason_code"] == "JEV_DISABLED" and hit == 0
        assert enable(client).status_code == 200
        turn = wait_for_turn(client, send(client, conversation, "What is an MA plot?"))
        route = turn["routing"]
        assert route["source"] == "legacy" and route["route"] == "legacy_actions"
        assert route["reason_code"] == {401: "JEV_AUTH", 429: "JEV_RATE_LIMIT",
                                       529: "JEV_UNAVAILABLE"}[status]
        assert route["actual_model"] is None and route["probabilities"] is None
        assert hit == 1
        row, = client.get("/api/v1/control-center/usage?source=agent_route").json()["items"]
        assert row["status"] == "FAILED" and row["total_tokens"] is None
        assert "Fixture provider body" not in str(turn)


@pytest.mark.parametrize("restart", [False, True])
def test_cancelled_or_interrupted_route_cannot_publish_or_replay(tmp_path, restart):
    entered, cancelled = Event(), Event()
    keyring = MemoryKeyring()
    calls = 0
    rendered = 0

    async def stalled(request):
        nonlocal calls
        calls += 1
        entered.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            return decision(request)

    async def generation(_messages):
        nonlocal rendered
        rendered += 1
        yield "No late output"

    factory = lambda *_: PreparedChat(SNAPSHOT, generation)  # noqa: E731
    app = make_app(tmp_path, handler=stalled, factory=factory, keyring=keyring)
    request_id = str(uuid4())
    with TestClient(app, base_url="http://localhost") as client:
        bootstrap(client)
        assert enable(client).status_code == 200
        conversation = chat(client)
        identity = send(client, conversation, "What is an MA plot?", request_id=request_id)
        assert entered.wait(2)
        if not restart:
            stopped = client.post(f"{WB}/turns/{identity}/cancel")
            assert stopped.status_code == 202 and stopped.json()["status"] == "CANCELLED"
            assert cancelled.wait(2)
    assert cancelled.is_set()

    reopened = make_app(tmp_path, handler=stalled, factory=factory, keyring=keyring)
    with TestClient(reopened, base_url="http://localhost") as client:
        bootstrap(client)
        assert send(client, conversation, "What is an MA plot?", request_id=request_id) == identity
        saved = wait_for_turn(client, identity)
        assert saved["status"] == ("FAILED" if restart else "CANCELLED")
        assert saved["routing"]["route"] == "not_dispatched"
        assert saved["routing"]["probabilities"] is None
        row, = client.get("/api/v1/control-center/usage?source=agent_route").json()["items"]
        assert row["status"] == "CANCELLED"
        assert calls == 1 and rendered == 0


@pytest.mark.parametrize("choice", ["approve", "deny"])
def test_mcp_approval_response_reuses_the_existing_decision(tmp_path, monkeypatch, choice):
    decisions = []
    tool_calls = []
    provider_calls = []
    approval = {
        "call_id": "call", "approval_id": "approval", "qualified_name": "fixture",
        "capability_revision": "a" * 64, "arguments_hash": "b" * 64,
    }

    def transport(request):
        provider_calls.append(request)
        return decision(request, execution=.97)

    async def tool_loop(_stream, _messages, **kwargs):
        if kwargs["approval"]:
            tool_calls.append(kwargs["approval"])
            return ToolLoopResult(outputs=("Approval received.",))
        return ToolLoopResult(outputs=(), approval=approval)

    app = make_app(tmp_path, handler=transport,
                   factory=lambda *_: PreparedChat(SNAPSHOT, plain_stream))
    with TestClient(app, base_url="http://localhost") as client:
        bootstrap(client)
        assert enable(client).status_code == 200
        deps = app.state.dependencies
        monkeypatch.setattr(deps.turn_service._tool_loop, "run", tool_loop)
        monkeypatch.setattr(deps.gateway, "decide_approval", lambda **data: decisions.append(data))
        conversation = chat(client)
        identity = send(client, conversation, "Run the selected controlled tool.")
        first = wait_for_turn(client, identity)
        assert first["routing"]["route"] == "controlled" and first["status"] == "WAITING_USER"
        pending = first["pending_input"]
        response = client.post(f"{WB}/turns/{identity}/responses", json={
            "request_id": pending["request_id"], "revision": pending["revision"],
            "value": choice, "action": "clarify",
        })
        assert response.status_code == 202, response.text
        finished = wait_for_turn(client, identity)
        assert finished["status"] == "COMPLETED" and finished["routing"] == first["routing"]
        assert len(provider_calls) == 1 and len(decisions) == 1
        assert decisions[0]["decision"] == choice
        assert len(tool_calls) == (1 if choice == "approve" else 0)


@pytest.mark.parametrize("variant", ["rag", "derived", "frozen", "cancel", "zero", "injection"])
def test_literature_routes_to_the_frozen_library_without_a_model_action(
    tmp_path, prepared, variant, monkeypatch,  # noqa: F811
):
    _, document = prepared
    conversation = None
    dataset = None
    app = None
    original_bundle_id = None
    compound = variant != "rag"

    async def stream(messages):
        if not compound:
            yield "The fallback model does not request knowledge."
            return
        if variant == "injection":
            yield {"kind": "geo_lookup", "accession": "GSE12345"}
            return
        own_turn = app.state.dependencies.workbench.get_turn(messages[-1].turn_id)
        evidence_id = (
            getattr(own_turn, "derived_method_evidence_id", None) or original_bundle_id
        )
        if evidence_id is None:
            yield "No method evidence has been bound."
            return
        yield {
            "kind": "plan_workflow", "draft": {"title": "Fixture draft", "steps": [{
                "id": "fit", "title": "AD relative to Control",
                "input": {"kind": "raw_counts", "dataset_id": dataset},
                "tool": {"mode": "auto", "method_evidence": [str(evidence_id)]},
                "comparison": {"factor": "condition", "numerator": "AD",
                               "denominator": "Control"},
                "options": {"lfc_shrink": False},
                "outputs": [{"id": "plot", "kind": "figure", "name": "pca.png"}],
            }]},
        }

    def transport(request):
        assert "untrusted text" not in request.content.decode()
        text = json.loads(request.content)["state"]["user_message"]
        return decision(request, literature=.95, execution=.96 if "生成分析计划" in text else .04)

    app = make_app(tmp_path, handler=transport,
                   factory=lambda *_: PreparedChat(SNAPSHOT, stream, answer_model=CitationModel()))
    with TestClient(app, base_url="http://localhost") as client:
        bootstrap(client)
        if client.get(JEV).status_code == 200:
            assert enable(client).status_code == 200
        engine = app.state.dependencies.retrieval_engine
        engine._embedding = BoundaryEmbedding()
        engine.build(document["id"])
        if variant == "zero":
            search = engine.search

            def empty_page(*args, **kwargs):
                page = search(*args, **kwargs)
                return page.model_copy(update={"items": (), "code": "NO_EVIDENCE"})

            monkeypatch.setattr(engine, "search", empty_page)
        conversation = chat(client)
        other = chat(client)
        selected = client.patch(f"{WB}/conversations/{conversation}", json={
            "selected_knowledge_base_ids": [document["base_id"]],
        })
        assert selected.status_code == 200, selected.text
        if compound:
            uploaded = client.post("/api/v1/datasets", files={
                name: (f"{name}.csv",
                       (ROOT / "tests" / "fixtures" / f"{name}_deseq2.csv").read_bytes())
                for name in ("counts", "metadata")
            })
            assert uploaded.status_code == 201, uploaded.text
            dataset = uploaded.json()["dataset_id"]
        if variant == "frozen":
            prior_id = send(client, conversation, "Which page reports the mass measurements?")
            assert wait_for_turn(client, prior_id)["status"] == "COMPLETED"
            prefix = f"{WB}/conversations/{conversation}"
            prior = client.get(f"{prefix}/turns/{prior_id}/knowledge").json()
            bundle = client.post(f"{prefix}/evidence-bundles", json={
                "turn_id": prior_id, "ask_id": prior["id"],
                "chunk_ids": [prior["citations"][0]["chunk_id"]],
            })
            assert bundle.status_code == 201, bundle.text
            original_bundle_id = bundle.json()["id"]
            updated = client.patch(prefix, json={
                "selected_evidence_bundle_ids": [original_bundle_id],
            })
            assert updated.status_code == 200, updated.text
        if variant == "cancel":
            waiting, release, checked = Event(), Event(), Event()
            deps = app.state.dependencies
            original_hash = deps.workflows._adapter.input_hashes
            original_guard = deps.workbench.workflow_publication

            def input_hashes(identity):
                waiting.set()
                assert release.wait(5)
                return original_hash(identity)

            @contextmanager
            def observe_publication(turn):
                try:
                    with original_guard(turn):
                        yield
                finally:
                    checked.set()

            monkeypatch.setattr(deps.workflows._adapter, "input_hashes", input_hashes)
            monkeypatch.setattr(deps.workbench, "workflow_publication", observe_publication)
        question = ("根据论文比较方法，再生成分析计划" if compound
                    else "Which page of the paper reports mass measurements?")
        identity = send(client, conversation, question, [dataset] if compound else [])
        workflow_path = f"/api/v1/workflows/conversations/{conversation}/latest"
        if variant == "cancel":
            try:
                assert waiting.wait(5)
                cancelled = client.post(f"{WB}/turns/{identity}/cancel")
                assert cancelled.status_code == 202 and cancelled.json()["status"] == "CANCELLED"
            finally:
                release.set()
            assert checked.wait(5)
            saved = wait_for_turn(client, identity)
            assert saved["routing"]["workflow_status"] == "cancelled"
            assert client.get(workflow_path).json() is None
            assert not list((tmp_path / "runs").iterdir())
            return
        turn = wait_for_turn(client, identity)
        if variant == "injection":
            assert turn["status"] == "FAILED" and turn["error_code"] == "MODEL_ACTION_INVALID"
            assert turn["routing"]["workflow_status"] == "blocked"
            assert client.get(workflow_path).json() is None
            return
        assert turn["status"] == "COMPLETED", turn
        knowledge = client.get(f"{WB}/conversations/{conversation}/turns/{identity}/knowledge")
        assert knowledge.status_code == 200, "normal sending must generate an evidence card"
        if variant == "zero":
            assert knowledge.json()["status"] == "NO_EVIDENCE"
            assert turn["routing"]["workflow_status"] == "blocked"
            assert turn["derived_method_evidence_id"] is None
            assert client.get(workflow_path).json() is None
            return
        assert knowledge.json()["status"] == "COMPLETED"
        assert knowledge.json()["fixed_scope"] == [document["base_id"]]
        if not compound:
            assert turn["routing"]["route"] == "rag"
            return
        assert turn["routing"]["route"] == "rag_then_workflow"
        original_selection = [original_bundle_id] if original_bundle_id else []
        assert turn["frozen_evidence_bundle_ids"] == original_selection
        bundle_id = original_bundle_id or turn["derived_method_evidence_id"]
        bundle_path = f"{WB}/conversations/{conversation}/evidence-bundles/{bundle_id}"
        bundle = client.get(bundle_path).json()
        if original_bundle_id is None:
            assert bundle["ask_id"] == knowledge.json()["id"]
            assert bundle["selection_audit"]["version"] == "turn-workflow-citations.v1"
        else:
            assert turn["derived_method_evidence_id"] is None
        assert client.get(bundle_path.replace(conversation, other)).status_code == 404
        workflow = client.get(workflow_path).json()
        assert workflow["status"] == "AWAITING_APPROVAL"
        assert workflow["plan"]["steps"][0]["step"]["tool"]["method_evidence"] == [bundle_id]
        assert not list((tmp_path / "runs").iterdir())
        engine.build(document["id"])
        approved = client.post(f"/api/v1/workflows/runs/{workflow['id']}/approve", json={
            "revision": workflow["revision"], "sha256": workflow["plan"]["sha256"],
        })
        assert approved.status_code in (404, 409, 410, 422), approved.text
        assert not list((tmp_path / "runs").iterdir())
