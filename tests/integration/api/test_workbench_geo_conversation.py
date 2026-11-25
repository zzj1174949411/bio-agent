"""Production wiring, real stores/services; external discovery and model are fixtures."""

import csv
import gzip
import json
import os
import time
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.geo.download import DownloadResult, GeoDownloadError
from bioagent.geo.models import GeoSource
from bioagent.retrieval.contracts import DatasetSearchHit, DatasetSearchPage, EvidenceRef


@pytest.mark.parametrize("selection", [
    "1", "帮我选一个", "查看 GSE287471 的文件和样本", "选择 GSE287471 并下载适合的文件",
    "选择 GSE287471 并下载变异文件",
    pytest.param("选择 GSE287471 并下载计数表", id="mapped-bulk"),
    pytest.param("选择 GSE287471 并下载当前文件", id="cancel-download"),
    pytest.param("选择 GSE287471 并下载实验文件", id="network-error"),
    pytest.param(
        "选择 GSE60450 并下载适合的文件", id="public-geo",
        marks=pytest.mark.skipif(
            os.environ.get("BIOAGENT_TASK805_PUBLIC") != "1",
            reason="需要显式开启 NCBI 公开文件的网络验收",
        ),
    ),
    pytest.param(
        "选择 GSE60450 并下载官方样本资料", id="public-geo-soft",
        marks=pytest.mark.skipif(
            os.environ.get("BIOAGENT_TASK805_PUBLIC") != "1",
            reason="需要显式开启 NCBI 公开文件的网络验收",
        ),
    ),
])
def test_conversation_selects_metadata_and_can_discuss_discovered_file(
    tmp_path, monkeypatch, selection
):
    calls = []
    public = "GSE60450" in selection
    public_soft = "样本资料" in selection
    cancel_case = "当前文件" in selection
    network_case = "实验文件" in selection
    download_started = Event()
    accession = "GSE60450" if public else "GSE287471"
    analyzing = "变异" in selection
    bulk = "计数表" in selection
    file_name = "fixture.vcf.gz" if analyzing else f"{accession}_All_Samples_TPM.txt.gz"
    if public:
        file_name = (
            "GSE60450_family.soft" if public_soft else "GSE60450_Lactation-GenewiseCounts.txt.gz"
        )
    acquiring = "下载" in selection or selection == "1"
    downloaded = gzip.compress(
        b"##fileformat=VCFv4.3\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        b"1\t10\t.\tA\tG\t90\tPASS\t.\n1\t11\t.\tC\tA\t8\tLowQual\t.\n"
        if analyzing else b"gene\tGSM123456\nEGFR\t2.71\n",
        mtime=0,
    )
    bulk_samples = tuple(
        (f"{condition}_{index}", f"GSM{123450 + offset * 3 + index}", condition)
        for offset, condition in enumerate(("Control", "AD")) for index in range(1, 4)
    )
    if bulk:
        file_name = "verified_counts.csv"
        downloaded = (
            Path(__file__).resolve().parents[2] / "fixtures" / "counts_deseq2.csv"
        ).read_bytes()
    digest = sha256(downloaded).hexdigest()
    if public:
        digest = (
            "35a1950322dccaa555d13108492ab5b981cef51b7cd2d8de59658d2051cd4549"
            if public_soft else "906b6ec4c33e95ca0ba454a3e0d07ad74e9cb7528ee38b89a9b122f5674a5f0d"
        )

    class Model:
        def __init__(self, **options):
            pass

        def bind_tools(self, tools):
            return self

        async def astream(self, messages, **options):
            text = next(m.content for m in reversed(messages) if m.type == "human")
            calls.append(text)
            if text == "我想比较过滤前后的变异数量":
                yield SimpleNamespace(content="可以用 VCF 质控报告比较两者。")
                return
            if text in {"请拟定 VCF 质控方案", "请修改 VCF 质控方案，仅保留 PASS"}:
                yield SimpleNamespace(content="", tool_calls=[{
                    "id": "plan", "name": "plan_research", "args": {
                        "plan": {"kind": "genome", "pass_only": "PASS" in text},
                        "goal": "比较过滤前后的变异数量",
                        "rationale": "文件是 VCF，需要报告过滤状态。",
                        "files": {"vcf": str(import_id)},
                    },
                }])
                return
            if text == "使用 edgeR 生成差异分析方案":
                yield SimpleNamespace(content="", tool_calls=[{
                    "id": "bulk-plan", "name": "plan_research", "args": {
                        "plan": {"kind": "edger", "factor": "condition",
                                 "numerator": "AD", "denominator": "Control"},
                        "goal": "比较 AD 相对 Control 的表达差异",
                        "rationale": "已确认样本映射和原始整数计数",
                        "files": {}, "mapped_import_id": import_id,
                    },
                }])
                return
            if text == "报告中的变异还剩几条？":
                result_text = next(
                    m.content.split("\n", 1)[1] for m in messages
                    if m.type == "system" and m.content.startswith(
                        "Current conversation research run."
                    )
                )
                assert json.loads(result_text)["summary"]["retained_records"] == 1
                yield SimpleNamespace(content="质控报告保留 1 条。")
                return
            if acquiring and text in {selection, "再下载一次这个数据集"}:
                source = next(
                    (json.loads(m.content.split("\n", 1)[1]) for m in messages
                     if m.type == "system" and m.content.startswith(
                         "The following current GEO source snapshot"
                     )), None,
                )
                repeat = text == "再下载一次这个数据集" and calls.count(text) == 1
                if source and source.get("imports") and not repeat:
                    prepared = source["imports"][0]
                    if network_case:
                        assert prepared["error_code"] == "DOWNLOAD_TIMEOUT"
                        yield SimpleNamespace(content="下载超时，当前没有完成检查。")
                        return
                    assert prepared["status"] == "DOWNLOADED", prepared
                    if not public_soft:
                        assert prepared["raw_sha256"] == digest
                    assert prepared["inspection"]
                    yield SimpleNamespace(content="已检查下载的文件。")
                    return
                if source and source["candidates"]:
                    candidate = next(item for item in source["candidates"]
                                     if item["file_name"] == file_name)
                    yield SimpleNamespace(content="", tool_calls=[{
                        "id": "download", "name": "geo_import", "args": {
                            "source_id": source["source_id"],
                            "candidate_id": candidate["id"],
                            "revision": source["revision"],
                        },
                    }])
                    return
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
            samples=tuple({
                "accession": gsm, "title": f"{name} {condition}",
            } for name, gsm, condition in bulk_samples) if bulk else (
                {"accession": "GSM123456", "title": "lung tumour"},
            ),
            candidates=({
                "id": uuid4(), "source_id": identity, "accession": accession,
                "url": "https://ftp.ncbi.nlm.nih.gov/geo/fixture.txt.gz",
                "file_name": file_name,
                "data_kind": "RAW_COUNTS" if bulk else "UNSUPPORTED" if analyzing else "NORMALIZED",
                "compression": "NONE" if bulk else "GZIP",
                "evidence": (f"catalog file: {file_name}",),
            },),
        )

    def search(_self, _query):
        return DatasetSearchPage(items=(DatasetSearchHit(
            provider="geo", source_id=accession, title="Local synthetic fixture",
            source_uri=f"https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={accession}",
            evidence=EvidenceRef.fixture("geo", accession),
        ),), total=1)

    monkeypatch.setattr("bioagent.models.adapters.ChatOllama", Model)
    if not public:
        monkeypatch.setattr("bioagent.geo.client.GeoClient.discover", discover)
        monkeypatch.setattr("bioagent.api.dependencies.NcbiGeoCatalogProvider.search", search)
    def download(_url, path, **options):
        if cancel_case:
            download_started.set()
            assert options["cancel_event"].wait(10)
            raise GeoDownloadError("DOWNLOAD_CANCELLED")
        if network_case:
            raise GeoDownloadError("DOWNLOAD_TIMEOUT")
        path.write_bytes(downloaded)
        return DownloadResult(path, digest, len(downloaded), "application/gzip", None, None)

    downloader = Mock(side_effect=download if acquiring else AssertionError(
        "No download is authorized by metadata selection",
    ))
    if not public:
        monkeypatch.setattr("bioagent.geo.download.GeoDownloader.download", downloader)
    app = create_app(Settings(
        _env_file=None, harness_v2=False,
        deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    ))

    def wait(read, ready, seconds=10):
        deadline = time.monotonic() + seconds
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

        def send(text, *, settle=True):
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
            if not settle:
                return result.json()
            pending_turn = wait(
                lambda: client.get(f"/api/v1/workbench/turns/{result.json()['id']}").json(),
                lambda turn: turn["status"] in {"WAITING_USER", "COMPLETED", "FAILED"},
                80 if public else 10,
            )
            return pending_turn

        dependencies = app.state.dependencies
        if analyzing:
            assert send("我想比较过滤前后的变异数量")["status"] == "COMPLETED"
        if not public and not selection.startswith("查看"):
            assert send("搜索肺癌数据")["status"] == "WAITING_USER"
            downloader.assert_not_called()
            current = dependencies.workbench.get_conversation(chat["id"])
            wait(lambda: dependencies.geo_search_service.get(current.geo_search_id),
                 lambda state: state["status"] == "AWAITING_SELECTION")
        turn = send(selection, settle=not cancel_case)
        if cancel_case:
            assert download_started.wait(10)
            url = f"/api/v1/workbench/turns/{turn['id']}"
            assert client.post(f"{url}/cancel").status_code == 202
            wait(lambda: dependencies.geo_repository.list_states("imports"),
                 lambda values: bool(values) and values[0]["status"] == "CANCELLED")
            assert client.get(url).json()["status"] == "CANCELLED"
            assert client.get("/api/v1/runs").json()["runs"] == []
            return
        if network_case:
            assert turn["status"] == "COMPLETED", turn
            state = dependencies.geo_repository.list_states("imports")[0]
            assert state["status"] == "FAILED"
            assert state["raw_sha256"] is None
            assert client.get("/api/v1/runs").json()["runs"] == []
            return
        if acquiring:
            assert turn["status"] == "COMPLETED", turn
            if not public:
                downloader.assert_called_once()
            assert calls.count(selection) == (2 if selection == "1" else 3)
            messages = client.get(
                f"/api/v1/workbench/conversations/{chat['id']}/messages",
            ).json()["items"]
            assert any(
                item["turn_id"] == turn["id"] and "已检查下载的文件" in item["content"]
                for item in messages
            )
            assert client.get("/api/v1/runs").json()["runs"] == []
            root = f"/api/v1/workbench/conversations/{chat['id']}/research"
            assert client.get(f"{root}/history").json() == []
            source_id = str(dependencies.workbench.get_conversation(chat["id"]).geo_source_id)
            downloads = f"/api/v1/geo/sources/{source_id}/imports"
            imports = client.get(downloads, params={"conversation_id": chat["id"]}).json()
            assert len(imports) == 1
            import_id = imports[0]["id"]
            original = client.get(
                f"{downloads}/{import_id}/file", params={"conversation_id": chat["id"]},
            )
            assert original.status_code == 200, original.text[:100]
            original_digest = sha256(original.content).hexdigest()
            assert original_digest == imports[0]["raw_sha256"]
            if not public_soft:
                assert original_digest == digest
            if public:
                inspection = imports[0]["inspection"]
                if public_soft:
                    assert inspection["format"] == "GEO SOFT"
                    assert inspection["prefix_only"]
                    assert original.content.count(b"\n^SAMPLE = GSM") == 12
                else:
                    assert inspection["prefix_only"]
                assert len(original.content) == imports[0]["bytes_downloaded"]
                print(json.dumps({
                    key: imports[0][key]
                    for key in ("source_file", "raw_sha256", "bytes_downloaded", "inspection")
                }, ensure_ascii=False))
            if analyzing:
                proposed = send("请拟定 VCF 质控方案")
                assert proposed["status"] == "COMPLETED", proposed
                first = client.get(root).json()
                assert first["status"] == "AWAITING_APPROVAL"
                assert send("请修改 VCF 质控方案，仅保留 PASS")["status"] == "COMPLETED"
                draft = client.get(root).json()
                assert first["digest"] != draft["digest"]
                assert draft["status"] == "AWAITING_APPROVAL"
                path = tmp_path / "data" / "research" / chat["id"] / draft["id"]
                assert not (path / "parameters.json").exists()
                assert client.post(f"{root}/{first['id']}/approve", json={
                    "digest": first["digest"],
                }).status_code == 409
                url = f"{root}/{draft['id']}"
                assert client.get(f"{url}/artifacts/report.html").status_code in {404, 409}
                approval = {"digest": draft["digest"]}
                foreign = client.post("/api/v1/workbench/conversations", json={
                    "project_id": project["id"], "title": "Separate conversation",
                }).json()["id"]
                assert client.get(downloads, params={"conversation_id": foreign}).status_code == 404
                assert client.get(
                    f"/api/v1/workbench/conversations/{foreign}/research/{draft['id']}",
                ).status_code == 404
                raw = dependencies.geo_service.verified_download(
                    UUID(chat["id"]), UUID(source_id), UUID(import_id),
                ).path
                raw.write_bytes(b"changed")
                try:
                    assert client.post(f"{url}/approve", json=approval).status_code == 409
                    assert not (path / "parameters.json").exists()
                finally:
                    raw.write_bytes(original.content)
                with monkeypatch.context() as changed:
                    changed.setattr(dependencies.research._runner, "package_versions", lambda: {})
                    assert client.post(f"{url}/approve", json=approval).status_code == 409
                    assert not (path / "parameters.json").exists()
                assert client.post(f"{url}/approve", json=approval).status_code == 202
                assert client.post(f"{url}/approve", json=approval).status_code == 409
                result = wait(lambda: client.get(url).json(),
                              lambda value: value["status"] not in {"QUEUED", "RUNNING"}, 90)
                assert result["status"] == "COMPLETED", result
                assert result["summary"]["input_records"] == 2
                assert result["summary"]["retained_records"] == 1
                assert send("报告中的变异还剩几条？")["status"] == "COMPLETED"
            elif bulk:
                methods = {
                    item["id"]: item for item in client.get(
                        "/api/v1/workflows/capabilities",
                    ).json()["items"]
                }
                assert methods["edger"]["dispatch"] == "research"
                assert methods["edger"]["status"] == methods["limma-voom"]["status"] == "verified"
                assert "limma" not in methods
                response = client.post(
                    f"/api/v1/geo/imports/{import_id}/mapping",
                    params={"conversation_id": chat["id"]},
                )
                assert response.status_code == 200, response.text
                selected = client.post(f"/api/v1/geo/imports/{import_id}/selection", json={
                    "source_id": source_id, "candidate_id": imports[0]["candidate_id"],
                    "revision": imports[0]["revision"], "raw_sha256": digest,
                    "feature_column": "feature_id",
                    "sample_columns": [name for name, _, _ in bulk_samples],
                    "sample_map": {name: gsm for name, gsm, _ in bulk_samples},
                    "groups": {gsm: condition for _, gsm, condition in bulk_samples},
                    "numerator": "AD", "denominator": "Control", "evidence": ["fixture mapping"],
                })
                assert selected.status_code == 202, selected.text
                imported = wait(lambda: client.get(f"/api/v1/geo/imports/{import_id}").json(),
                                lambda value: value["status"] != "VALIDATING")
                assert imported["status"] == "READY", imported
                proposed = send("使用 edgeR 生成差异分析方案")
                assert proposed["status"] == "COMPLETED", proposed
                draft = client.get(root).json()
                assert draft["status"] == "AWAITING_APPROVAL"
                assert draft["chat_binding"]["environment"]["edgeR"]
                assert draft["chat_binding"]["environment"]["statmod"]
                url = f"{root}/{draft['id']}"
                assert client.get(f"{url}/artifacts/differential.csv").status_code in {404, 409}
                approved = client.post(f"{url}/approve", json={"digest": draft["digest"]})
                assert approved.status_code == 202, approved.text
                result = wait(lambda: client.get(url).json(),
                              lambda value: value["status"] not in {"QUEUED", "RUNNING"}, 90)
                assert result["status"] == "COMPLETED", result
                table = client.get(f"{url}/artifacts/differential.csv")
                row = next(row for row in csv.DictReader(table.text.splitlines())
                           if row["feature_id"] == "GENE_001")
                assert float(row["log2FoldChange"]) > 0
                assert float(row["padj"]) < 0.05
            elif not public:
                assert send("再下载一次这个数据集")["status"] == "COMPLETED"
                downloader.assert_called_once()
            return
        assert turn["status"] == "WAITING_USER", turn
        current = dependencies.workbench.get_conversation(chat["id"])
        if selection == "帮我选一个":
            assert current.geo_source_id is None
            downloader.assert_not_called()
            return
        source = wait(lambda: dependencies.geo_service.get_source(current.geo_source_id),
                      lambda state: state["status"] != "DISCOVERING")
        assert source["status"] == "AWAITING_SELECTION", source
        if current.geo_search_id:
            selected = dependencies.geo_search_repository.read(current.geo_search_id)
            assert selected.selected_accession == accession
            assert selected.status.value == "SELECTED"
            assert source["search_provenance"]["search_id"] == str(selected.id)
        assert send(file_name)["status"] == "COMPLETED"
        assert calls.count(selection) == 1
        downloader.assert_not_called()
        assert client.get("/api/v1/runs").json()["runs"] == []
