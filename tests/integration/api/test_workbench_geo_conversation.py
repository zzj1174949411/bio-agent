"""Production wiring, real stores/services; external discovery and model are fixtures."""

import time
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.geo.models import GeoSource
from bioagent.retrieval.contracts import DatasetSearchHit, DatasetSearchPage, EvidenceRef


@pytest.mark.parametrize("selection", ["1", "帮我选一个", "使用这个数据分析一下GSE287471"])
def test_conversation_selects_metadata_and_can_discuss_discovered_file(
    tmp_path, monkeypatch, selection
):
    calls = []
    accession = "GSE287471"
    file_name = f"{accession}_All_Samples_TPM.txt.gz"

    class Model:
        def __init__(self, **options):
            pass

        def bind_tools(self, tools):
            return self

        async def astream(self, messages, **options):
            text = next(m.content for m in reversed(messages) if m.type == "human")
            calls.append(text)
            action = (
                {"name": "dataset_search", "args": {"text": "lung cancer"}}
                if text == "搜索肺癌数据" else
                {"name": "geo_lookup", "args": {"accession": accession}}
            )
            if text == file_name:
                context = "\n".join(m.content for m in messages if m.type == "system")
                assert file_name in context and "NORMALIZED" in context
                assert "lung tumour" in context and "GSM123456" in context
                yield SimpleNamespace(content="已看到该 TPM 文件及样本标签，不能直接用于 DESeq2。")
            else:
                yield SimpleNamespace(content="", tool_calls=[{"id": "geo", **action}])

    def discover(_self, requested):
        assert requested == accession
        identity = uuid4()
        return GeoSource(
            id=identity, accession=accession, title="Local synthetic fixture",
            retrieved_at=datetime.now(UTC),
            samples=({"accession": "GSM123456", "title": "lung tumour"},),
            candidates=({
                "id": uuid4(), "source_id": identity, "accession": accession,
                "url": "https://ftp.ncbi.nlm.nih.gov/geo/fixture.txt.gz",
                "file_name": file_name, "data_kind": "NORMALIZED",
                "compression": "GZIP", "evidence": ("filename contains TPM",),
            },),
        )

    def search(_self, _query):
        return DatasetSearchPage(items=(DatasetSearchHit(
            provider="geo", source_id=accession, title="Local synthetic fixture",
            source_uri=f"https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={accession}",
            evidence=EvidenceRef.fixture("geo", accession),
        ),), total=1)

    monkeypatch.setattr("bioagent.models.adapters.ChatOllama", Model)
    monkeypatch.setattr("bioagent.geo.client.GeoClient.discover", discover)
    monkeypatch.setattr("bioagent.api.dependencies.NcbiGeoCatalogProvider.search", search)
    downloader = Mock(side_effect=AssertionError("No download is authorized by metadata selection"))
    monkeypatch.setattr("bioagent.geo.download.GeoDownloader.download", downloader)
    app = create_app(Settings(
        _env_file=None, deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    ))

    def wait(read, ready):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            value = read()
            if ready(value):
                return value
            time.sleep(0.01)
        pytest.fail(f"Workflow did not reach expected state: {value}")

    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        client.headers["X-CSRF-Token"] = client.get(
            "/api/v1/workbench/bootstrap"
        ).json()["csrf_token"]
        project = client.post("/api/v1/workbench/projects", json={"title": "fixture"}).json()
        chat = client.post("/api/v1/workbench/conversations", json={
            "project_id": project["id"], "title": "chat",
        }).json()
        profile = client.post("/api/v1/model-profiles", json={
            "label": "fixture", "provider": "ollama", "model": "fixture",
            "base_url": "http://localhost:11434",
        }).json()

        pending_turn = None

        def send(text):
            nonlocal pending_turn
            pending = pending_turn["pending_input"] if pending_turn else None
            if pending:
                result = client.post(
                    f"/api/v1/workbench/turns/{pending_turn['id']}/responses", json={
                        "request_id": pending["request_id"], "revision": pending["revision"],
                        "action": "clarify", "value": text,
                    },
                )
            else:
                result = client.post(f"/api/v1/workbench/conversations/{chat['id']}/turns", json={
                "client_request_id": str(uuid4()), "text": text, "profile_id": profile["id"],
                })
            assert result.status_code == 202, result.text
            pending_turn = wait(
                lambda: client.get(f"/api/v1/workbench/turns/{result.json()['id']}").json(),
                lambda turn: turn["status"] in {"WAITING_USER", "COMPLETED", "FAILED"},
            )
            return pending_turn

        dependencies = app.state.dependencies
        if selection != "使用这个数据分析一下GSE287471":
            assert send("搜索肺癌数据")["status"] == "WAITING_USER"
            current = dependencies.workbench.get_conversation(chat["id"])
            wait(lambda: dependencies.geo_search_service.get(current.geo_search_id),
                 lambda state: state["status"] == "AWAITING_SELECTION")
        turn = send(selection)
        assert turn["status"] == "WAITING_USER", turn
        current = dependencies.workbench.get_conversation(chat["id"])
        source = wait(lambda: dependencies.geo_service.get_source(current.geo_source_id),
                      lambda state: state["status"] != "DISCOVERING")
        assert source["status"] == "AWAITING_SELECTION", source
        if current.geo_search_id:
            selected = dependencies.geo_search_repository.read(current.geo_search_id)
            assert selected.selected_accession == accession
            assert selected.status.value == "SELECTED"
            assert source["search_provenance"]["search_id"] == str(selected.id)
        assert send(file_name)["status"] == "COMPLETED"
        assert calls.count(selection) == (0 if selection == "1" else 1)
        downloader.assert_not_called()
        assert client.get("/api/v1/runs").json()["runs"] == []
