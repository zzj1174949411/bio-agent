"""Starting work is not a claim that scientific results already exist."""

import json
import time
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.models import TurnModelSnapshot


@pytest.mark.parametrize("reply", [
    "clarification", "file_diagnostics", "metadata_diagnostics", "planning_threshold", "fabricated",
])
def test_analysis_request_without_run_uses_natural_clarification_and_blocks_false_success(
    tmp_path, reply,
):
    requests = []
    natural = {
        "clarification": "请确认要比较的两组样本和方向，随后准备差异分析方案与火山图。",
        "file_diagnostics": "已完成文件检查，当前没有正常对照，还不能进行差异表达分析。",
        "metadata_diagnostics": (
            "样本元数据检查结果显示只有肿瘤标签，需要补正常肺对照，之后才能分析并画火山图。"),
        "planning_threshold": "计划使用 DESeq2，FDR=0.05 作为阈值，先确认正常对照，再进行分析。",
    }.get(reply, "")
    fabricated = reply == "fabricated"
    unverified = "已完成差异表达分析，发现 125 个显著基因，已生成火山图。"
    snapshot = TurnModelSnapshot(provider="openai_compatible", model="fixture",
        base_url="https://fixture.invalid/v1", revision=1,
        structured_method="function_calling", thinking="disabled")

    def respond(request):
        requests.append(json.loads(request.content))
        content = unverified if fabricated else natural
        chunk = {"id": "fixture", "object": "chat.completion.chunk", "model": "fixture",
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": content},
                         "finish_reason": "stop"}]}
        return httpx.Response(200, text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    model = ChatOpenAI(model="fixture", api_key="fixture-value", base_url=snapshot.base_url,
        http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(respond)), max_retries=0)
    app = create_app(Settings(_env_file=None, harness_v2=True, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite"), {
            "graph": object(), "planner": object(), "executor": object(),
            "model_adapter": SimpleNamespace(prepare=lambda *args: (model, snapshot)),
            "readiness": lambda: True,
        })
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        boot = api.get("/api/v1/workbench/bootstrap").json()
        api.headers["X-CSRF-Token"] = boot["csrf_token"]
        project = api.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = api.post("/api/v1/workbench/conversations", json={
            "title": "c", "project_id": project["id"]}).json()["id"]
        profile = api.post("/api/v1/model-profiles", json={"label": "fixture",
            "provider": snapshot.provider, "model": snapshot.model,
            "base_url": snapshot.base_url, "thinking": "disabled"}).json()["id"]
        result = api.post(f"/api/v1/workbench/conversations/{chat}/turns", json={
            "text": "做一下差异表达分析，画一下火山图", "profile_id": profile,
            "client_request_id": str(uuid4())})
        assert result.status_code == 202, result.text
        for _ in range(500):
            turn = api.get(f"/api/v1/workbench/turns/{result.json()['id']}").json()
            if turn["status"] in {"COMPLETED", "FAILED"}:
                break
            time.sleep(0.01)
        assert turn["status"] == "COMPLETED", turn
        assert len(requests) == (2 if fabricated else 1)
        assert not any("Final research response must be one JSON AnswerCandidate" in m["content"]
                       for m in requests[0]["messages"] if m["role"] == "system")
        rows = api.get(f"/api/v1/workbench/conversations/{chat}/messages").json()["items"]
        answers = [row["content"] for row in rows if row["role"] == "assistant"]
        assert len(answers) == 1
        if fabricated:
            assert unverified not in answers[0]
            assert "ANSWER_SCHEMA_INVALID" in answers[0]
        else:
            assert answers == [natural]
            assert "FACT_REFERENCES_REQUIRED" not in answers[0]
            assert "TARGET_RUN_REQUIRED" not in answers[0]
        assert api.get("/api/v1/runs").json()["runs"] == []
