"""Production SDK + normal local API; HTTP peer only is mocked."""

import importlib.util
import json
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.harness.finalize import evidence_catalog
from bioagent.workbench.models import TurnModelSnapshot

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location(
    "harness_fixture", ROOT / "tests/fixtures/harness/factory.py"
)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


@pytest.mark.parametrize(
    "scenario",
    [
        "correct",
        "repair",
        "twice_bad",
        "plain_repair",
        "schema",
        "chat_completed",
        "chat_pending",
        "chat_concept",
        "chat_json",
        "chat_oversize",
        "budget",
        "cross_chat",
        "fdr",
        "nonfinite",
        "connection",
        "rate",
        "broken",
    ],
)
def test_answers_through_real_sdk_api(tmp_path, scenario, record_property):
    requests, state = [], {}
    snapshot = TurnModelSnapshot(
        provider="openai_compatible",
        model="fixture",
        base_url="https://fixture.invalid/v1",
        revision=1,
        structured_method="function_calling",
        thinking="disabled",
    )

    def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if len(requests) == 2 and scenario == "connection":
            raise httpx.ConnectError("fixture unreachable", request=request)
        if len(requests) == 2 and scenario == "rate":
            return httpx.Response(429, json={"error": {"message": "fixture rate limit"}})
        if len(requests) == 2 and scenario == "broken":
            return httpx.Response(
                200, text="data: {not json}\n\n", headers={"content-type": "text/event-stream"}
            )
        catalog = evidence_catalog(state["deps"].research, UUID(state["chat"]))
        if scenario.startswith("chat_"):
            content = (
                '{"tools":["read_context_record"]}'
                if scenario == "chat_json"
                else "x" * 16385
                if scenario == "chat_oversize"
                else "你好，欢迎继续讨论。"
            )
        else:
            fact = next(
                f
                for f in catalog["facts"]
                if f["field"] == ("FDR" if scenario == "fdr" else "logFC")
            )
            if scenario in {"repair", "twice_bad", "plain_repair"} and (
                len(requests) == 1 or scenario == "twice_bad"
            ):
                fact["direction"] = "higher"
            if scenario == "cross_chat":
                fact["chat_id"] = str(uuid4())
            if scenario == "fdr":
                fact["value"] = "0.004"
            if scenario == "nonfinite":
                fact["value"] = "1e9999999"
            content = json.dumps(dict(facts=[fact], interpretation="模型解释", limitations=[]))
            if scenario in {"schema", "budget", "connection", "rate", "broken"}:
                content = "Clu is absolutely high. BAD_CANDIDATE_SECRET"
        if scenario == "plain_repair" and len(requests) == 2:
            content = "WRONG_PLAIN_REPAIR: Basal expression is absolutely higher."
        chunk = dict(
            id="fixture",
            object="chat.completion.chunk",
            model="fixture",
            choices=[
                dict(index=0, delta=dict(role="assistant", content=content), finish_reason="stop")
            ],
        )
        return httpx.Response(
            200,
            text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
            headers={"content-type": "text/event-stream"},
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    model = ChatOpenAI(
        model="fixture",
        api_key="fixture-value",
        base_url=snapshot.base_url,
        http_async_client=http,
        max_retries=0,
    )
    app = create_app(
        Settings(
            _env_file=None,
            harness_v2=True,
            data_dir=tmp_path / "data",
            runs_dir=tmp_path / "runs",
            checkpoint_db=tmp_path / "cp.sqlite",
            workbench_db=tmp_path / "wb.sqlite",
        ),
        {
            "graph": object(),
            "planner": object(),
            "executor": object(),
            "model_adapter": SimpleNamespace(prepare=lambda *args: (model, snapshot)),
            "readiness": lambda: True,
        },
    )
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        boot = api.get("/api/v1/workbench/bootstrap").json()
        api.headers["X-CSRF-Token"] = boot["csrf_token"]
        project = api.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = api.post(
            "/api/v1/workbench/conversations", json={"title": "c", "project_id": project["id"]}
        ).json()["id"]
        deps = app.state.dependencies
        state.update(chat=chat, deps=deps)
        installed = fixture.install_run(deps.research, UUID(chat))
        if scenario == "chat_pending":
            deps.research._write(installed.run.model_copy(update={"status": "AWAITING_APPROVAL"}))
        # Runtime probe is separate from model HTTP; fixtures never execute R.
        deps.research.refresh_capabilities = lambda: None
        deps.research.capabilities = lambda: {}
        profile = api.post(
            "/api/v1/model-profiles",
            json={
                "label": "fixture",
                "provider": snapshot.provider,
                "model": snapshot.model,
                "base_url": snapshot.base_url,
                "thinking": "disabled",
            },
        ).json()
        url = f"/api/v1/workbench/conversations/{chat}"
        api.patch(url, json={"agent_instructions": "中文回答", "expected_instructions_revision": 0})
        if scenario == "budget":
            original = deps.workbench.harness.settle_step

            def settle(identity, step):
                original(identity, step)
                if step.content.startswith("Clu"):
                    turn_id = deps.workbench._db.execute(
                        "SELECT turn_id FROM harness_steps WHERE id=?", (identity,)
                    ).fetchone()[0]
                    for _ in range(11):
                        deps.workbench.harness.reserve_request(UUID(turn_id), {}, purpose="route")

            deps.workbench.harness.settle_step = settle
        response = api.post(
            url + "/turns",
            json={
                "text": "用JSON列出支持工具"
                if scenario == "chat_json"
                else "log2 fold change 是什么意思？"
                if scenario == "chat_concept"
                else "你好"
                if scenario.startswith("chat_")
                else "continue"
                if scenario == "plain_repair"
                else "解释 Clu 结果",
                "client_request_id": str(uuid4()),
                "profile_id": profile["id"],
            },
        )
        assert response.status_code == 202, response.text
        identity = response.json()["id"]
        for _ in range(1000):
            turn = api.get(f"/api/v1/workbench/turns/{identity}").json()
            if turn["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
                break
            time.sleep(0.01)
        assert turn["status"] == "COMPLETED", turn
        expected_calls = (
            1
            if scenario
            in {
                "correct",
                "chat_completed",
                "chat_pending",
                "chat_concept",
                "chat_json",
                "chat_oversize",
                "budget",
            }
            else 2
        )
        assert len(requests) == expected_calls
        if len(requests) > 1:
            repair_payload = requests[1]
            assert not repair_payload.get("tools")
            assert repair_payload["model"] == snapshot.model
            original_system = requests[0]["messages"][0]["content"]
            assert any(
                m["role"] == "system" and m["content"] == original_system
                for m in repair_payload["messages"]
            ), [m["content"][:80] for m in repair_payload["messages"]]
            assert any("中文回答" in str(m["content"]) for m in repair_payload["messages"])

        messages = api.get(url + "/messages").json()["items"]
        answers = [m["content"] for m in messages if m["role"] == "assistant"]
        assert len(answers) == 1
        output = answers[0]
        events = deps.workbench.list_events(UUID(chat), limit=100)
        assert not any(e.kind == "message.delta" for e in events)
        assert "BAD_CANDIDATE_SECRET" not in json.dumps([e.model_dump(mode="json") for e in events])
        if scenario.startswith("chat_"):
            if scenario == "chat_json":
                assert output == '{"tools":["read_context_record"]}'
            elif scenario == "chat_oversize":
                assert "MESSAGE_TOO_LARGE" in output and len(output.encode()) <= 16384
            else:
                assert output == "你好，欢迎继续讨论。"
        else:
            assert "checked_facts" in output
            if scenario in {"correct", "repair"}:
                assert "-5.44287688411243" in output and "Basal 相对 LP 更低" in output
                assert "unverified_interpretation" in output
            else:
                assert "rejected" in output and "BAD_CANDIDATE_SECRET" not in output
                assert "模型解释" not in output
        if scenario == "plain_repair":
            from bioagent.workbench.harness.projection import history

            assert "WRONG_PLAIN_REPAIR" not in output
            assert "ANSWER_SCHEMA_INVALID" in output
            assert "-5.44287688411243" in output
            assert "WRONG_PLAIN_REPAIR" not in json.dumps(
                [e.model_dump(mode="json") for e in events]
            )
            assert "WRONG_PLAIN_REPAIR" not in str(
                history(deps.workbench, deps.workbench.context_messages(UUID(chat)))
            )
            reviews = deps.workbench._db.execute(
                "SELECT record,published FROM harness_reviews WHERE turn_id=?", (identity,)
            ).fetchall()
            assert all(json.loads(r[0])["scientific"] for r in reviews)
            assert sum(r[1] for r in reviews) == 1
        rows = deps.workbench._db.execute(
            "SELECT purpose FROM harness_attempts WHERE turn_id=?", (identity,)
        ).fetchall()
        assert sum(r[0] == "repair" for r in rows) == expected_calls - 1
        record_property("model_requests", len(requests))
        record_property("tool_actions", turn["action_count"])
        record_property("final_messages", len(answers))
        record_property("status", turn["status"])
