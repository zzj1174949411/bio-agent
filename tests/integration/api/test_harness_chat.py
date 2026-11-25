"""Normal API + production factory/SDK; only the remote HTTP peer is mocked."""

import json
import time
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.extensions.models import SkillRecord, SkillSnapshot
from bioagent.workbench.models import TurnModelSnapshot


@pytest.mark.parametrize("bad_batch", [False, True])
def test_normal_chat_uses_two_native_tools_then_final_answer(tmp_path, bad_batch):
    requests = []
    saved = {}
    snapshot = TurnModelSnapshot(provider="openai_compatible", model="fixture",
        base_url="https://fixture.invalid/v1", revision=1,
        structured_method="function_calling", thinking="disabled")

    def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) < 3:
            record = saved["deps"].workbench.list_messages(saved["chat"]).items[0]
            delta = {"role": "assistant", "tool_calls": [{"index": 0,
                "id": f"call-{len(requests)}", "type": "function", "function": {
                    "name": "read_context_record", "arguments": json.dumps({
                        "message_id": str(record.id)})}}]}
            if len(requests) == 2 and not bad_batch:
                delta['tool_calls'][0]['function'] = {'name': 'load_skill',
                    'arguments': json.dumps({'skill_id': saved['skill']})}
            if bad_batch:
                delta["content"] = "must never publish this preamble"
                delta["tool_calls"].append({"index": 1, "id": "bad", "type": "function",
                    "function": {"name": "unknown_tool", "arguments": "{}"}})
            if bad_batch == "malformed":
                delta["tool_calls"][-1]["function"] = {
                    "name": "read_context_record", "arguments": '{"message_id":'}
            finish = "tool_calls"
        else:
            assert sum(m["role"] == "tool" for m in payload["messages"]) == 2
            delta, finish = {"role": "assistant", "content": "final evidence answer"}, "stop"
        chunk = {"id": "fixture", "object": "chat.completion.chunk", "model": "fixture",
                 "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
        return httpx.Response(200, text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    model = ChatOpenAI(model="fixture", api_key="fixture-value", base_url=snapshot.base_url,
                       http_async_client=http, max_retries=0)
    app = create_app(Settings(_env_file=None, harness_v2=True, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite", local_allowed_hosts=("127.0.0.1", "localhost")),
        {"graph": object(), "planner": object(), "executor": object(),
         "model_adapter": SimpleNamespace(prepare=lambda *args: (model, snapshot)),
         "readiness": lambda: True})
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        boot = api.get("/api/v1/workbench/bootstrap").json()
        assert boot["harness_v2_enabled"] is True
        api.headers["X-CSRF-Token"] = boot["csrf_token"]
        project = api.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = api.post("/api/v1/workbench/conversations", json={
            "title": "c", "project_id": project["id"]}).json()["id"]
        saved.update(chat=chat, deps=app.state.dependencies)
        skill_id = uuid4()
        content = 'fixture guidance: preserve source IDs and request approval for statistics.'
        checksum = sha256(content.encode()).hexdigest()
        record = SkillRecord(id=skill_id, name='fixture guidance', description='offline fixture',
            root_id='fixture', relative_path='SKILL.md', sha256=checksum)
        skills = app.state.dependencies.extension_store
        skills.sync((record,))
        skills.enable(skill_id, expected_hash=checksum, snapshot=SkillSnapshot(
            skill_id=skill_id, name=record.name, description=record.description,
            content=content, entry_hash=checksum, sha256=checksum, references=(),
            granted_tools=frozenset()))
        saved['skill'] = str(skill_id)
        profile = api.post("/api/v1/model-profiles", json={"label": "fixture",
            "provider": snapshot.provider, "model": snapshot.model,
            "base_url": snapshot.base_url, "thinking": "disabled"}).json()
        url = f"/api/v1/workbench/conversations/{chat}"
        updated = api.patch(url, json={"agent_instructions": "中文回答",
                                      "expected_instructions_revision": 0})
        assert updated.status_code == 200, updated.text
        assert api.patch(url, json={"agent_instructions": "stale",
                                    "expected_instructions_revision": 0}).status_code == 409
        assert api.patch(url, json={"agent_instructions": "中" * 3000,
                                    "expected_instructions_revision": 1}).status_code == 422
        result = api.post(url + "/turns", json={"text": "goal", "client_request_id": str(uuid4()),
                                               "profile_id": profile["id"]})
        assert result.status_code == 202, result.text
        identity = result.json()["id"]
        for _ in range(500):
            turn = api.get(f"/api/v1/workbench/turns/{identity}").json()
            if turn["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.01)
        assert turn["status"] == ("FAILED" if bad_batch else "COMPLETED"), turn
        messages = api.get(url + "/messages").json()["items"]
        assert len(requests) == (1 if bad_batch else 3)
        if bad_batch:
            assert turn["action_count"] == 0
            assert not any("must never publish" in m["content"] for m in messages)
        else:
            assert [r['messages'][-1]['role'] for r in requests] == ['user', 'tool', 'tool']
            calls = [c['function']['name'] for m in requests[-1]['messages']
                     for c in m.get('tool_calls', [])]
            assert calls == ['read_context_record', 'load_skill']
            assert turn["action_count"] == 2
            assert any(m["content"] == "final evidence answer" for m in messages)
            wire = requests[1]["messages"]
            assistant = next(m for m in wire if m.get("tool_calls"))
            tool = next(m for m in wire if m["role"] == "tool")
            assert assistant["tool_calls"][0]["id"] == tool["tool_call_id"]
            assert any("中文回答" in str(m["content"]) for m in wire)
            assert sum(m.get("content") == "goal" for m in wire) == 1
            # Audit snapshots describe precisely the model-visible protocol, not
            # the public chat transcript's copies of native messages.
            with saved["deps"].workbench._lock:
                snapshots = saved["deps"].workbench._db.execute(
                    "SELECT a.snapshot FROM harness_attempts a JOIN harness_steps s "
                    "ON s.id=a.id WHERE s.turn_id=? ORDER BY s.seq", (identity,)).fetchall()
            assert len(snapshots) == len(requests)
            for row, sent in zip(snapshots, requests, strict=True):
                captured = json.loads(row[0])
                assert captured["tools"] == sent["tools"]
                assert [m["role"] for m in captured["messages"]] == [
                    m["role"] for m in sent["messages"]]
                assert [m["content"] for m in captured["messages"]] == [
                    m.get("content") or "" for m in sent["messages"]]
                assert captured["request_hash"]
