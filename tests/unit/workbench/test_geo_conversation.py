import asyncio
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from bioagent.geo.search_repository import GeoSearchRecord, GeoSearchRepository, GeoSearchStatus
from bioagent.retrieval.contracts import DatasetSearchHit, DatasetSearchQuery, EvidenceRef
from bioagent.workbench.actions import GeoLookupAction
from bioagent.workbench.models import TurnModelSnapshot, TurnStatus
from bioagent.workbench.store import WorkbenchStore
from bioagent.workbench.turns import PreparedChat, TurnService


def record(chat_id):
    query = DatasetSearchQuery(text="lung cancer")
    hit = DatasetSearchHit(
        provider="geo", source_id="GSE12345", title="Lung tumour versus adjacent tissue",
        source_uri="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE12345",
        organisms=("Homo sapiens",), sample_count=12,
        evidence=EvidenceRef.fixture("geo", "GSE12345"),
    )
    return GeoSearchRecord(
        id=uuid4(), conversation_id=chat_id, turn_id=uuid4(), revision=3,
        query=query, query_hash=query.query_hash, status=GeoSearchStatus.AWAITING_SELECTION,
        items=(hit,), total=1,
    )


def snapshot():
    return TurnModelSnapshot(provider="ollama", model="mock", base_url="http://localhost:11434",
                             revision=1, structured_method="function_calling", thinking="default")


@pytest.mark.parametrize("text", [
    "使用这个数据分析一下GSE287471", "GSE287471的数据帮我看看", "查gse287471。"
])
def test_chinese_adjacent_accession_does_not_ask_user_to_type_it_again(tmp_path, text):
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        turn = store.begin_turn(chat.id, uuid4(), text, snapshot())
        turn = store.update_turn(turn.id, TurnStatus.RUNNING)
        geo = Mock()
        geo.create_source.return_value = {"id": str(uuid4()), "status": "DISCOVERING"}
        service = TurnService(store, Mock(), geo=geo)
        continued = asyncio.run(service._run_geo_lookup(turn, GeoLookupAction(
            kind="geo_lookup", accession="GSE287471"
        )))
        geo.create_source.assert_called_once()
        assert store.get_conversation(chat.id).geo_source_id is not None
        pending = store.get_turn(turn.id).pending_input
        assert continued or pending is not None and "当前消息中提供" not in pending.question


def test_approval_response_cannot_change_attached_data(tmp_path):
    from bioagent.workbench.models import WorkbenchError

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        turn = store.begin_turn(chat.id, uuid4(), "调用工具", snapshot())
        store.update_turn(turn.id, TurnStatus.RUNNING)
        turn = store.require_input(turn.id, "TOOL_APPROVAL:{}")
        gateway = Mock()
        service = TurnService(store, Mock(), gateway=gateway)
        with pytest.raises(WorkbenchError, match="INPUT_RESPONSE_CONFLICT"):
            asyncio.run(service.respond(
                turn.id, turn.pending_input.request_id, turn.pending_input.revision,
                "clarify", "approve", dataset_ids=(uuid4(),),
            ))
        gateway.decide_approval.assert_not_called()


@pytest.mark.parametrize("text", ["1", "选第1个", "用第 1 个"])
def test_visible_result_number_is_selected_before_model_gets_file_catalog(tmp_path, text):
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        search = record(chat.id)
        repository.write(search)
        store.set_geo_search(chat.id, search.id)
        turn = store.begin_turn(chat.id, uuid4(), text, snapshot())
        called = []

        async def model(_messages):
            called.append(True)
            yield "File catalog inspected"

        searches = Mock()
        source_id = uuid4()
        searches.select.return_value = {"source_id": str(source_id)}
        service = TurnService(store, Mock(), geo=Mock(), geo_search=searches,
                              geo_search_repository=repository)
        job = SimpleNamespace(turn_id=turn.id, model=PreparedChat(snapshot(), model),
                              approval=None, denied=False)
        asyncio.run(service._execute(job))
        searches.select.assert_called_once_with(str(search.id), "GSE12345", search.revision)
        assert called == [True]
        assert store.get_conversation(chat.id).geo_source_id == source_id


def test_index_from_foreign_search_is_never_used(tmp_path):
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        foreign = record(uuid4())
        repository.write(foreign)
        store.set_geo_search(chat.id, foreign.id)
        turn = store.begin_turn(chat.id, uuid4(), "1", snapshot())
        searches = Mock()
        service = TurnService(store, Mock(), geo=Mock(), geo_search=searches,
                              geo_search_repository=repository)
        asyncio.run(service._run_geo_lookup(turn, GeoLookupAction(
            kind="geo_lookup", accession="GSE12345"
        )))
        searches.select.assert_not_called()
        assert store.get_conversation(chat.id).geo_source_id is None


@pytest.mark.parametrize("text,accession,selected", [
    ("帮我选一个", "GSE12345", False),
    ("请帮我选择一个合适的数据集", "GSE12345", False),
    ("GSE12345", "GSE12345", True),
    ("不要帮我选一个", "GSE12345", False),
    ("帮我选一个", "GSE99999", False),
    ("GSE99999", "GSE12345", False),
    ("GSE12345和GSE99999", "GSE12345", False),
    ("XGSE12345", "GSE12345", False),
    ("第1组和第2组", "GSE12345", False),
])
def test_current_explicit_choice_authorizes_selection_and_recommendation_does_not_select(
    tmp_path, text, accession, selected
):
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        search = record(chat.id)
        repository.write(search)
        store.set_geo_search(chat.id, search.id)
        turn = store.begin_turn(chat.id, uuid4(), text, snapshot())
        turn = store.update_turn(turn.id, TurnStatus.RUNNING)
        geo, searches = Mock(), Mock()
        searches.select.return_value = {"source_id": str(uuid4())}
        service = TurnService(store, Mock(), geo=geo, geo_search=searches,
                              geo_search_repository=repository)
        asyncio.run(service._run_geo_lookup(turn, GeoLookupAction(
            kind="geo_lookup", accession=accession
        )))
        assert searches.select.call_count == int(selected)
        geo.create_source.assert_not_called()


def test_changed_search_revision_requires_refresh_without_losing_provenance(tmp_path):
    from bioagent.geo.search_service import GeoSearchServiceError

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoSearchRepository(tmp_path / "searches")
        search = record(chat.id)
        repository.write(search)
        store.set_geo_search(chat.id, search.id)
        turn = store.begin_turn(chat.id, uuid4(), "1", snapshot())
        searches = Mock()
        searches.select.side_effect = GeoSearchServiceError("GEO_SEARCH_REVISION_CONFLICT")
        service = TurnService(store, Mock(), geo=Mock(), geo_search=searches,
                              geo_search_repository=repository)

        async def model(_messages):
            raise AssertionError("Selection must be deterministic")
            yield ""

        asyncio.run(service._execute(SimpleNamespace(
            turn_id=turn.id, model=PreparedChat(snapshot(), model), approval=None, denied=False
        )))
        assert store.get_conversation(chat.id).geo_source_id is None
        assert "更新" in store.get_turn(turn.id).pending_input.question


def test_followup_on_owned_source_does_not_require_retyping_accession(tmp_path):
    from bioagent.geo.repository import GeoRepository

    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        chat = store.create_conversation(store.create_project("RNA").id, "chat")
        repository = GeoRepository(tmp_path / "sources")
        source_id = uuid4()
        state = {"id": str(source_id), "accession": "GSE12345", "status": "DISCOVERING",
                 "source": None, "context": {"conversation_id": str(chat.id)}}
        repository.write_state("sources", source_id, state)
        store.set_geo_source(chat.id, source_id)
        turn = store.begin_turn(chat.id, uuid4(), "继续检查这个数据集", snapshot())
        turn = store.update_turn(turn.id, TurnStatus.RUNNING)
        geo = Mock()
        geo.get_source.return_value = state
        service = TurnService(store, Mock(), geo=geo, geo_repository=repository)
        asyncio.run(service._run_geo_lookup(turn, GeoLookupAction(
            kind="geo_lookup", accession="GSE12345"
        )))
        geo.create_source.assert_not_called()
        assert store.get_conversation(chat.id).geo_source_id == source_id
        assert "当前消息中提供" not in store.get_turn(turn.id).pending_input.question
