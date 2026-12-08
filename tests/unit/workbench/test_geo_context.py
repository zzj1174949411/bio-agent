import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from bioagent.geo.models import GeoField, GeoSample, GeoSource
from bioagent.geo.repository import GeoRepository
from bioagent.geo.search_repository import GeoSearchRecord, GeoSearchRepository, GeoSearchStatus
from bioagent.retrieval.contracts import DatasetSearchHit, DatasetSearchQuery, EvidenceRef
from bioagent.workbench.models import TurnModelSnapshot
from bioagent.workbench.store import WorkbenchStore


def record(chat_id, **updates):
    query = DatasetSearchQuery(text="lung cancer")
    item = DatasetSearchHit(
        provider="geo",
        source_id="GSE12345",
        title="Lung tumour versus adjacent tissue",
        summary="bulk RNA-seq; raw-count availability not yet inspected",
        source_uri="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12345",
        organisms=("Homo sapiens",),
        sample_count=12,
        evidence=EvidenceRef.fixture("geo", "GSE12345"),
    )
    return GeoSearchRecord(
        id=uuid4(),
        conversation_id=chat_id,
        turn_id=uuid4(),
        revision=3,
        query=query,
        query_hash=query.query_hash,
        status=GeoSearchStatus.AWAITING_SELECTION,
        items=(item,),
        total=1,
    ).model_copy(update=updates)


def test_model_receives_current_catalog_snapshot_when_user_asks_for_recommendation(
    tmp_path, monkeypatch
):
    from bioagent.models.profiles import ModelProfile
    from bioagent.workbench.turns import ConfiguredChatFactory

    snapshot = TurnModelSnapshot(
        provider="ollama",
        model="mock",
        base_url="http://localhost:11434",
        revision=1,
        structured_method="function_calling",
        thinking="default",
    )
    profile = ModelProfile(id=uuid4(), label="Mock", credential_ref=None, **snapshot.model_dump())
    profiles = Mock()
    profiles.request_config.return_value = (profile, None)
    profiles.get.return_value = profile
    prompt = []

    async def output(messages, **kwargs):
        prompt.extend(messages)
        yield SimpleNamespace(content="建议先核查 GSE12345 的 raw counts。")

    monkeypatch.setattr(
        "bioagent.models.adapters.ChatOllama", Mock(return_value=SimpleNamespace(astream=output))
    )
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        search = record(chat.id)
        repository.write(search)
        store.set_geo_search(chat.id, search.id)
        store.begin_turn(chat.id, uuid4(), "从刚才搜索结果帮我推荐一个", snapshot)
        prepared = ConfiguredChatFactory(
            profiles, workbench=store, geo_search_repository=repository
        )(profile.id, None)

        preview = ConfiguredChatFactory(
            profiles, workbench=store, geo_search_repository=repository
        ).preview_context(profile.id, tuple(store.list_messages(chat.id).items))
        assert preview["breakdown"]["geo"] > 0

        async def run():
            return [
                chunk async for chunk in prepared.stream(tuple(store.list_messages(chat.id).items))
            ]

        asyncio.run(run())
    contents = "\n".join(str(message.content) for message in prompt)
    assert "GSE12345" in contents
    assert "Lung tumour versus adjacent tissue" in contents
    assert "untrusted" in contents
    assert "raw counts" in contents
    assert "owner_token_sha256" not in contents


@pytest.mark.parametrize("foreign,owned", [(True, False), (False, True)])
def test_geo_context_does_not_expose_foreign_or_browser_owned_search(tmp_path, foreign, owned):
    from bioagent.workbench.geo_context import catalog_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        search = record(
            uuid4() if foreign else chat.id, owner_token_sha256="a" * 64 if owned else None
        )
        repository.write(search)
        store.set_geo_search(chat.id, search.id)
        assert catalog_context(store, repository, chat.id) is None


def test_context_is_bounded_and_keeps_failure_status_and_no_fake_candidates(tmp_path):
    from bioagent.workbench.geo_context import catalog_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        search = record(
            chat.id,
            status=GeoSearchStatus.FAILED,
            items=(),
            total=0,
            error_code="GEO_SEARCH_NO_RESULTS",
        )
        repository.write(search)
        store.set_geo_search(chat.id, search.id)
        context = catalog_context(store, repository, chat.id)
        assert context is not None
        assert context["status"] == "FAILED"
        assert context["items"] == []
        assert context["error_code"] == "GEO_SEARCH_NO_RESULTS"
        assert len(json.dumps(context, ensure_ascii=False).encode()) <= 16384


def test_context_bounds_large_metadata_and_reloads_the_current_search(tmp_path):
    from bioagent.workbench.geo_context import catalog_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        first = record(chat.id)
        rows = []
        for index in range(100):
            accession = f"GSE{10000 + index}"
            rows.append(
                first.items[0].model_copy(
                    update={
                        "source_id": accession,
                        "source_uri": f"https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={accession}",
                        "evidence": EvidenceRef.fixture("geo", accession),
                        "title": "x" * 500,
                        "summary": "untrusted content " * 200,
                    }
                )
            )
        first = first.model_copy(update={"items": tuple(rows), "total": 100})
        repository.write(first)
        store.set_geo_search(chat.id, first.id)
        context = catalog_context(store, repository, chat.id)
        assert context is not None
        assert len(json.dumps(context, ensure_ascii=False).encode()) <= 16384
        assert context["omitted_count"] > 0
        assert len(context["index"]) == 100
        assert context["index"][-1] == {"number": 100, "accession": "GSE10099"}
        replacement = record(chat.id)
        repository.write(replacement)
        store.set_geo_search(chat.id, replacement.id)
        context = catalog_context(store, repository, chat.id)
        assert context is not None
        assert context["search_id"] == str(replacement.id)
        assert context["items"][0]["accession"] == "GSE12345"


def source_record(chat_id):
    identity = uuid4()
    candidate_id = uuid4()
    source = GeoSource(
        id=identity, accession="GSE287471", title="LUAD tumour, adjacent and tumoroid",
        retrieved_at=datetime.now(UTC),
        fields=({"name": "overall_design", "value": "three sources; group sizes need sample labels",
                 "origin": "GEO"},),
        samples=({"accession": "GSM123456", "title": "patient tumour",
                  "characteristics": ({"name": "tissue", "value": "lung tumour",
                                       "origin": "GEO"},)},),
        candidates=({"id": candidate_id, "source_id": identity, "accession": "GSE287471",
                     "url": "https://ftp.ncbi.nlm.nih.gov/geo/series/GSE287nnn/GSE287471/suppl/file.txt.gz",
                     "file_name": "GSE287471_All_Samples_TPM.txt.gz", "data_kind": "NORMALIZED",
                     "evidence": ("filename contains TPM",), "compression": "GZIP"},),
    )
    return {"id": str(identity), "status": "AWAITING_SELECTION", "revision": 2,
            "accession": "GSE287471", "source": source.model_dump(mode="json"),
            "context": {"conversation_id": str(chat_id), "turn_id": str(uuid4())},
            "error_code": None}


def test_current_source_files_and_sample_labels_are_model_visible_and_metered(tmp_path):
    from bioagent.models.profiles import ModelProfile
    from bioagent.workbench.turns import ConfiguredChatFactory

    snapshot = TurnModelSnapshot(
        provider="ollama", model="mock", base_url="http://localhost:11434", revision=1,
        structured_method="function_calling", thinking="default",
    )
    profile = ModelProfile(id=uuid4(), label="mock", **snapshot.model_dump())
    profiles, adapter = Mock(), Mock()
    profiles.get.return_value = profile
    seen = []

    class Model:
        def bind_tools(self, tools):
            return self

        async def astream(self, messages, **kwargs):
            seen.extend(messages)
            yield SimpleNamespace(content="当前发现的是TPM，不能直接生成DESeq2计划。")

    adapter.prepare.return_value = (Model(), snapshot)
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoRepository(tmp_path / "geo")
        source = source_record(chat.id)
        repository.write_state("sources", source["id"], source)
        store.set_geo_source(chat.id, source["id"])
        store.begin_turn(chat.id, uuid4(), "看看这个文件能不能用", snapshot)
        factory = ConfiguredChatFactory(profiles, adapter=adapter, workbench=store,
                                        geo_repository=repository)
        messages = tuple(reversed(store.list_messages(chat.id).items))
        preview = factory.preview_context(profile.id, messages)
        assert preview["breakdown"]["geo"] > 0
        prepared = factory(profile.id, None)

        async def run():
            return [chunk async for chunk in prepared.stream(messages)]

        asyncio.run(run())
    contents = "\n".join(str(m.content) for m in seen)
    assert "GSE287471_All_Samples_TPM.txt.gz" in contents
    assert "NORMALIZED" in contents
    assert "lung tumour" in contents
    assert "three sources" in contents
    assert "untrusted" in contents
    assert "ftp.ncbi" not in contents


@pytest.mark.parametrize("foreign", [False, True])
def test_source_context_has_explicit_status_and_never_leaks_foreign_data(tmp_path, foreign):
    from bioagent.workbench.geo_context import source_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoRepository(tmp_path / "geo")
        source = source_record(uuid4() if foreign else chat.id)
        repository.write_state("sources", source["id"], source)
        store.set_geo_source(chat.id, source["id"])
        context = source_context(store, repository, chat.id)
        if foreign:
            assert context is None
        else:
            assert context["status"] == "AWAITING_SELECTION"
            assert context["candidates"][0]["data_kind"] == "NORMALIZED"
            assert context["sample_count"] == 1


def test_large_source_keeps_requested_file_and_sample_labels_with_explicit_omissions(tmp_path):
    from bioagent.workbench.geo_context import source_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoRepository(tmp_path / "geo")
        state = source_record(chat.id)
        source = GeoSource.model_validate(state["source"])
        candidates = tuple(source.candidates[0].model_copy(update={
            "id": uuid4(), "file_name": f"file_{i}_" + "x" * 900 + ".txt.gz",
        }) for i in range(40))
        source = source.model_copy(update={
            "candidates": candidates,
            "fields": source.fields * 100,
        })
        state["source"] = source.model_dump(mode="json")
        repository.write_state("sources", source.id, state)
        store.set_geo_source(chat.id, source.id)
        context = source_context(
            store, repository, chat.id, mentioned_text=candidates[-1].file_name
        )
        assert context is not None
        assert len(json.dumps(context, ensure_ascii=False).encode()) <= 16384
        assert context["candidates"][0]["file_name"] == candidates[-1].file_name
        assert context["omitted_candidates"] > 0
        assert context["omitted_fields"] > 0
        assert context["samples"][0]["accession"] == "GSM123456"


def test_source_summarizes_all_sample_labels_before_truncating_detail_rows(tmp_path):
    from bioagent.workbench.geo_context import source_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoRepository(tmp_path / "geo")
        state = source_record(chat.id)
        source = GeoSource.model_validate(state["source"])
        tissues = (["colorectal"] * 9 + ["lung"] * 10 + ["breast"] * 9
                   + ["prostate"] * 9 + ["liver"] * 10)
        samples = []
        for index, tissue in enumerate(tissues):
            tissue_label = GeoField(name="Sample_characteristics_ch1",
                                    value=f"tissue: {tissue}", origin="SOFT")
            fields = [tissue_label, GeoField(name="disease", value="carcinoma", origin="GEO")]
            if index < 45:
                fields.append(GeoField(name="condition", value="tumor", origin="GEO"))
            samples.append(GeoSample(
                accession=f"GSM{100000 + index}", title="long sample label " * 30,
                characteristics=tuple(fields), fields=tuple(fields),
            ))
        state["source"] = source.model_copy(update={
            "samples": tuple(samples),
            "fields": tuple(GeoField(name="overall_design", value="long design " * 100,
                                     origin="GEO") for _ in range(100)),
        }).model_dump(mode="json")
        repository.write_state("sources", source.id, state)
        store.set_geo_source(chat.id, source.id)

        context = source_context(store, repository, chat.id)
        summary = context["sample_metadata_summary"]
        assert summary["source"] == "persisted_geo_sample_metadata"
        assert summary["sample_count"] == 47
        assert summary["covers_all_samples"] is True
        assert summary["statistical_analysis"] is False
        fields = {row["name"]: row for row in summary["fields"]}
        assert {row["value"]: row["sample_count"] for row in fields["tissue"]["values"]} == {
            "colorectal": 9, "lung": 10, "breast": 9, "prostate": 9, "liver": 10,
        }
        assert fields["disease"]["values"] == [{"value": "carcinoma", "sample_count": 47}]
        assert fields["condition"]["sample_count_with_value"] == 45
        assert fields["condition"]["missing_sample_count"] == 2
        assert "do not establish absence" in summary["interpretation_limit"]
        assert len(context["samples"]) < 9
        assert context["omitted_samples"] > 0
        assert len(json.dumps(context, ensure_ascii=False).encode()) <= 16384


def test_source_summary_bounds_high_cardinality_and_marks_omitted_labels(tmp_path):
    from bioagent.workbench.geo_context import source_context

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoRepository(tmp_path / "geo")
        state = source_record(chat.id)
        source = GeoSource.model_validate(state["source"])
        names = ("tissue", "disease", "condition", "cell type", "treatment", "group",
                 "diagnosis", "cell line", "sample type")
        samples = tuple(GeoSample(
            accession=f"GSM{100000 + index}",
            characteristics=tuple(
                GeoField(name=name, value=f"{index}_" + "标签" * 300, origin="GEO")
                for name in names
            ),
        ) for index in range(100))
        state["source"] = source.model_copy(update={"samples": samples}).model_dump(mode="json")
        repository.write_state("sources", source.id, state)
        store.set_geo_source(chat.id, source.id)
        context = source_context(store, repository, chat.id)
        summary = context["sample_metadata_summary"]
        assert summary["covers_all_samples"] is True
        assert summary["sample_count"] == 100
        fields = {row["name"]: row for row in summary["fields"]}
        assert {"tissue", "disease", "condition"}.issubset(fields)
        assert fields["tissue"]["sample_count_with_value"] == 100
        assert fields["tissue"]["distinct_value_count"] == 100
        assert fields["tissue"]["omitted_value_count"] > 0
        assert fields["tissue"]["truncated_values"] is True
        assert summary["omitted_field_count"] > 0
        assert len(json.dumps(summary, ensure_ascii=False).encode()) <= 4096
        assert len(json.dumps(context, ensure_ascii=False).encode()) <= 16384
