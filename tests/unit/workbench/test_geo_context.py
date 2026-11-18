import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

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
        replacement = record(chat.id)
        repository.write(replacement)
        store.set_geo_search(chat.id, replacement.id)
        context = catalog_context(store, repository, chat.id)
        assert context is not None
        assert context["search_id"] == str(replacement.id)
        assert context["items"][0]["accession"] == "GSE12345"
