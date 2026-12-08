"""An explicit download is an operation even when the model would refuse it."""

import gzip
import json
import time
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.geo.download import DownloadResult
from bioagent.geo.models import GeoSource
from bioagent.workbench.models import TurnModelSnapshot


@pytest.fixture
def download_chat(tmp_path, monkeypatch):
    requests, downloads, discoveries = [], [], []
    content = gzip.compress(b"gene\tGSM123456\nEGFR\t2.71\n", mtime=0)
    snapshot = TurnModelSnapshot(provider="openai_compatible", model="fixture",
        base_url="https://fixture.invalid/v1", revision=1,
        structured_method="function_calling", thinking="disabled")

    def respond(request):
        requests.append(json.loads(request.content))
        chunk = {"id": "fixture", "object": "chat.completion.chunk", "model": "fixture",
            "choices": [{"index": 0, "delta": {"role": "assistant",
                "content": "我无法替你下载，必须在确认卡片上确认。"}, "finish_reason": "stop"}]}
        return httpx.Response(200, text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    def discover(_self, accession):
        discoveries.append(accession)
        identity = uuid4()
        return GeoSource(id=identity, accession=accession, retrieved_at=datetime.now(UTC),
                         candidates=({
            "id": uuid4(), "source_id": identity, "accession": accession,
            "url": "https://ftp.ncbi.nlm.nih.gov/geo/fixture.txt.gz",
            "file_name": f"{accession}_expression_TPM.txt.gz", "data_kind": "NORMALIZED",
            "compression": "GZIP", "evidence": ("public expression matrix",),
        },))

    def download(_self, url, path, **options):
        downloads.append(url)
        path.write_bytes(content)
        return DownloadResult(path, sha256(content).hexdigest(), len(content),
                              "application/gzip", None, None)

    monkeypatch.setattr("bioagent.geo.client.GeoClient.discover", discover)
    monkeypatch.setattr("bioagent.geo.download.GeoDownloader.download", download)
    http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    model = ChatOpenAI(model="fixture", api_key="fixture-value", base_url=snapshot.base_url,
                       http_async_client=http, max_retries=0)
    app = create_app(Settings(_env_file=None, harness_v2=True, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite"),
        {"graph": object(), "planner": object(), "executor": object(),
         "model_adapter": SimpleNamespace(prepare=lambda *args: (model, snapshot)),
         "readiness": lambda: True})
    with TestClient(app, base_url="http://127.0.0.1:8000") as api:
        api.headers["X-CSRF-Token"] = api.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        project = api.post("/api/v1/workbench/projects", json={"title": "p"}).json()
        chat = api.post("/api/v1/workbench/conversations", json={
            "title": "c", "project_id": project["id"]}).json()["id"]
        profile = api.post("/api/v1/model-profiles", json={"label": "fixture",
            "provider": snapshot.provider, "model": snapshot.model,
            "base_url": snapshot.base_url, "thinking": "disabled"}).json()["id"]

        def send(text):
            result = api.post(f"/api/v1/workbench/conversations/{chat}/turns", json={
                "text": text, "client_request_id": str(uuid4()), "profile_id": profile})
            assert result.status_code == 202, result.text
            for _ in range(500):
                turn = api.get(f"/api/v1/workbench/turns/{result.json()['id']}").json()
                if turn["status"] in {"COMPLETED", "FAILED", "WAITING_USER"}:
                    break
                time.sleep(0.01)
            return turn

        yield SimpleNamespace(api=api, deps=app.state.dependencies, chat=chat, project=project,
            send=send, requests=requests, downloads=downloads, discoveries=discoveries,
            root=tmp_path, content=content)


@pytest.mark.parametrize("followup", [False, True])
def test_download_runs_with_real_services_despite_model_permission_refusal(download_chat, followup):
    ctx = download_chat
    if followup:
        prior = ctx.send("我选择的数据是 GSE349075")
        assert prior["status"] == "COMPLETED"
        stale = ctx.deps.geo_service.create_source("GSE287471", conversation_id=ctx.chat,
                                                 turn_id=prior["id"])
        ctx.deps.workbench.set_geo_source(UUID(ctx.chat), UUID(stale["id"]))
        before = len(ctx.requests)
        text = "帮我下载一下数据"
    else:
        before = 0
        text = "GSE349075就这个吧，你把表达矩阵下载下来，分析一下"
    turn = ctx.send(text)
    assert turn["status"] == "COMPLETED", turn
    assert len(ctx.downloads) == 1, ctx.deps.geo_repository.list_states("sources")
    assert len(ctx.requests) == before  # fixed command execution needs no model request
    assert turn["action_count"] == 2
    selected = ctx.deps.workbench.get_conversation(ctx.chat).geo_source_id
    assert ctx.deps.geo_service.get_source(selected)["accession"] == "GSE349075"
    imports = ctx.deps.geo_repository.list_states("imports")
    assert len(imports) == 1 and imports[0]["status"] == "DOWNLOADED"
    assert imports[0]["raw_sha256"] == sha256(ctx.content).hexdigest()
    expected = ctx.root / "data" / "projects" / ctx.project["id"] / "downloads" / "GSE349075"
    assert (expected / "GSE349075_expression_TPM.txt.gz").read_bytes() == ctx.content
    rows = ctx.api.get(f"/api/v1/workbench/conversations/{ctx.chat}/messages").json()["items"]
    answer = next(m["content"] for m in rows
                  if m["turn_id"] == turn["id"] and m["role"] == "assistant")
    assert "已下载" in answer and str(expected) in answer
    assert "无法替你" not in answer and "确认卡片" not in answer
    assert ctx.api.get("/api/v1/runs").json()["runs"] == []
    with ctx.deps.workbench._lock:
        calls = ctx.deps.workbench._db.execute(
            "SELECT c.status FROM harness_calls c JOIN harness_steps s ON s.id=c.step_id "
            "WHERE s.turn_id=?", (turn["id"],)).fetchall()
    assert [row[0] for row in calls] == ["SUCCEEDED", "SUCCEEDED"]


@pytest.mark.parametrize("text", [
    "不要下载 GSE349075", "为什么不能下载 GSE349075？", "下载数据是什么意思？",
    "请解释下载 GSE349075 的步骤", "只查看 GSE349075 的样本分组",
])
def test_discussion_and_negation_do_not_download(download_chat, text):
    ctx = download_chat
    assert ctx.send(text)["status"] == "COMPLETED"
    assert ctx.downloads == [] and ctx.discoveries == []
    assert len(ctx.requests) == 1


def test_multiple_explicit_accessions_require_target_instead_of_guessing(download_chat):
    ctx = download_chat
    turn = ctx.send("下载 GSE349075 或 GSE287471 的表达矩阵")
    assert turn["status"] == "WAITING_USER"
    assert ctx.downloads == [] and ctx.discoveries == []
    assert ctx.requests == []


@pytest.mark.parametrize("directory_form", ["保存到", "到", "to"])
def test_user_directory_and_repeat_reuse_completed_download(download_chat, directory_form):
    ctx = download_chat
    chosen = ctx.root / "my project" / "expression"
    text = f'下载 GSE349075 的表达矩阵，{directory_form} "{chosen}"'
    assert ctx.send(text)["status"] == "COMPLETED"
    assert (chosen / "GSE349075_expression_TPM.txt.gz").read_bytes() == ctx.content
    repeated = ctx.send(text)
    assert repeated["status"] == "COMPLETED"
    assert len(ctx.downloads) == 1
    assert len(ctx.requests) == 0


def test_download_timeout_is_reported_as_actual_failure(download_chat, monkeypatch):
    from bioagent.geo.download import GeoDownloadError

    def timeout(*args, **kwargs):
        raise GeoDownloadError("DOWNLOAD_TIMEOUT")

    monkeypatch.setattr("bioagent.geo.download.GeoDownloader.download", timeout)
    ctx = download_chat
    turn = ctx.send("下载 GSE349075 的表达矩阵")
    assert turn["status"] == "COMPLETED", turn
    rows = ctx.api.get(f"/api/v1/workbench/conversations/{ctx.chat}/messages").json()["items"]
    answer = next(m["content"] for m in rows
                  if m["turn_id"] == turn["id"] and m["role"] == "assistant")
    assert "DOWNLOAD_TIMEOUT" in answer
    assert "已下载" not in answer
    assert ctx.requests == []


def test_missing_target_asks_for_identity_not_permission(download_chat):
    ctx = download_chat
    turn = ctx.send("帮我下载一下数据")
    assert turn["status"] == "WAITING_USER"
    assert "GSE" in turn["pending_input"]["question"]
    assert ctx.requests == [] and ctx.downloads == []


def test_existing_user_file_is_preserved_and_download_success_is_not_hidden(download_chat):
    ctx = download_chat
    target = ctx.root / "chosen"
    target.mkdir()
    original = target / "GSE349075_expression_TPM.txt.gz"
    original.write_bytes(b"existing user data")
    turn = ctx.send(f'下载 GSE349075 的表达矩阵，保存到 "{target}"')
    assert turn["status"] == "COMPLETED", turn
    assert original.read_bytes() == b"existing user data"
    state = ctx.deps.geo_repository.list_states("imports")[0]
    assert state["status"] == "DOWNLOADED" and state["raw_sha256"]
    rows = ctx.api.get(f"/api/v1/workbench/conversations/{ctx.chat}/messages").json()["items"]
    answer = next(m["content"] for m in rows
                  if m["turn_id"] == turn["id"] and m["role"] == "assistant")
    assert "已下载" in answer and "保存到指定目录失败" in answer
    assert "DOWNLOAD_TARGET_EXISTS" in answer


def test_filename_target_overrides_stale_dataset_and_missing_name_never_downloads(download_chat):
    ctx = download_chat
    prior = ctx.send("我选择的数据是 GSE287471")
    stale = ctx.deps.geo_service.create_source("GSE287471", conversation_id=ctx.chat,
                                             turn_id=prior["id"])
    ctx.deps.workbench.set_geo_source(UUID(ctx.chat), UUID(stale["id"]))
    turn = ctx.send("下载 GSE349075_expression_TPM.txt.gz")
    assert turn["status"] == "COMPLETED", turn
    selected = ctx.deps.workbench.get_conversation(ctx.chat).geo_source_id
    assert ctx.deps.geo_service.get_source(selected)["accession"] == "GSE349075"
    count = len(ctx.downloads)
    missing = ctx.send("下载 GSE349075_nonexistent_counts.csv.gz")
    assert missing["status"] == "WAITING_USER", missing
    assert len(ctx.downloads) == count
    assert "未找到" in missing["pending_input"]["question"]


def test_download_retries_a_previous_failed_source_instead_of_replaying_its_error(download_chat):
    ctx = download_chat
    prior = ctx.send("我选择的数据是 GSE349075")
    stale = ctx.deps.geo_service.create_source("GSE349075", conversation_id=ctx.chat,
                                             turn_id=prior["id"])
    for _ in range(100):
        state = ctx.deps.geo_service.get_source(stale["id"])
        if state["status"] == "AWAITING_SELECTION":
            break
        time.sleep(0.01)
    state.update(status="FAILED", error_code="GEO_DISCOVERY_FAILED")
    ctx.deps.geo_repository.write_state("sources", UUID(stale["id"]), state)
    ctx.deps.workbench.set_geo_source(UUID(ctx.chat), UUID(stale["id"]))
    turn = ctx.send("帮我下载一下数据")
    assert turn["status"] == "COMPLETED", turn
    assert ctx.deps.workbench.get_conversation(ctx.chat).geo_source_id != UUID(stale["id"])
    assert len(ctx.downloads) == 1
    assert ctx.discoveries == ["GSE349075", "GSE349075"]
