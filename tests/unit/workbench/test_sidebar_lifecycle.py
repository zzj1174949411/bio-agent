from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from bioagent.workbench.models import Project, TurnStatus
from bioagent.workbench.store import WorkbenchStore


def test_soft_delete_survives_restart_and_parent_restore_preserves_child(tmp_path):
    path = tmp_path / "wb.sqlite"
    with WorkbenchStore(path) as store:
        project = store.create_project("parent")
        chat = store.create_conversation(project.id, "child")
        store.set_deleted(chat.id, conversation=True, deleted=True)
        store.set_deleted(project.id, conversation=False, deleted=True)
    with WorkbenchStore(path) as store:
        assert store.list_projects().items[0].deleted
        store.set_deleted(project.id, conversation=False, deleted=False)
        assert store.list_conversations(project.id).items[0].deleted
        with pytest.raises(ValueError, match="WORKBENCH_DELETED"):
            store.begin_turn(chat.id, uuid4(), "hello", None)
        store.set_deleted(chat.id, conversation=True, deleted=False)
        assert not store.list_conversations(project.id).items[0].deleted
        assert not Project.model_validate(project.model_dump(exclude={"deleted"})).deleted


@pytest.mark.parametrize("status", [TurnStatus.QUEUED, TurnStatus.RUNNING, TurnStatus.WAITING_USER])
def test_active_turn_blocks_parent_and_child_delete(tmp_path, status):
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        project = store.create_project("parent")
        chat = store.create_conversation(project.id, "child")
        turn = store.begin_turn(chat.id, uuid4(), "hello", None)
        if status != TurnStatus.QUEUED:
            store.update_turn(turn.id, TurnStatus.RUNNING)
        if status == TurnStatus.WAITING_USER:
            store.update_turn(turn.id, status)
        for identity, conversation in [(chat.id, True), (project.id, False)]:
            with pytest.raises(ValueError, match="DELETE_ACTIVE_TURN"):
                store.set_deleted(identity, conversation=conversation, deleted=True)


def test_submit_delete_race_is_serialized(tmp_path):
    path = tmp_path / "wb.sqlite"
    with WorkbenchStore(path) as store:
        p = store.create_project("parent")
        c = store.create_conversation(p.id, "child")
    gate = Barrier(2)

    def operation(delete):
        with WorkbenchStore(path) as store:
            gate.wait(timeout=10)
            try:
                if delete:
                    store.set_deleted(p.id, conversation=False, deleted=True)
                else:
                    store.begin_turn(c.id, uuid4(), "hello", None)
                return "ok"
            except ValueError as error:
                return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(operation, [True, False]))
    assert results.count("ok") == 1
    assert set(results) & {"DELETE_ACTIVE_TURN", "WORKBENCH_DELETED"}


def test_permanent_delete_requires_trash_and_removes_descendants_after_restart(tmp_path):
    path = tmp_path / "purge.sqlite"
    with WorkbenchStore(path) as store:
        p = store.create_project("project")
        c = store.create_conversation(p.id, "child")
        store.bind_conversation_owner(c.id, "a" * 64)
        t = store.begin_turn(c.id, uuid4(), "hello", None)
        store.update_turn(t.id, TurnStatus.RUNNING)
        store.update_turn(t.id, TurnStatus.COMPLETED)
        with pytest.raises(ValueError, match="PURGE_REQUIRES_TRASH"):
            store.purge(p.id, conversation=False)
        store.set_deleted(p.id, conversation=False, deleted=True)
        store.purge(p.id, conversation=False)
        for table in [
            "projects",
            "conversations",
            "turns",
            "messages",
            "events",
            "conversation_owners",
        ]:
            assert store._db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0
        assert not store._db.execute("PRAGMA foreign_key_check").fetchall()
    with WorkbenchStore(path) as store:
        assert not store.list_projects().items
        with pytest.raises(ValueError, match="PROJECT_NOT_FOUND"):
            store.set_deleted(p.id, conversation=False, deleted=False)


def test_permanent_delete_chat_preserves_siblings_and_refuses_active_turn(tmp_path):
    with WorkbenchStore(tmp_path / "purge.sqlite") as store:
        p = store.create_project("parent")
        c = store.create_conversation(p.id, "child")
        sibling = store.create_conversation(p.id, "sibling")
        store.set_deleted(c.id, conversation=True, deleted=True)
        store.purge(c.id, conversation=True)
        assert [item.id for item in store.list_conversations(p.id).items] == [sibling.id]
        # A stale/manually inconsistent trashed record still cannot conceal an active job.
        store.set_deleted(sibling.id, conversation=True, deleted=True)
        store._db.execute(
            "UPDATE conversations SET record=json_set(record,'$.deleted',0) WHERE id=?",
            (str(sibling.id),),
        )
        store.begin_turn(sibling.id, uuid4(), "hello", None)
        store._db.execute(
            "UPDATE conversations SET record=json_set(record,'$.deleted',1) WHERE id=?",
            (str(sibling.id),),
        )
        with pytest.raises(ValueError, match="DELETE_ACTIVE_TURN"):
            store.purge(sibling.id, conversation=True)


def test_purge_and_restore_are_serialized(tmp_path):
    path = tmp_path / "race.sqlite"
    with WorkbenchStore(path) as store:
        p = store.create_project("project")
        store.set_deleted(p.id, conversation=False, deleted=True)
    gate = Barrier(2)

    def operate(restore):
        with WorkbenchStore(path) as store:
            gate.wait(timeout=10)
            try:
                if restore:
                    store.set_deleted(p.id, conversation=False, deleted=False)
                else:
                    store.purge(p.id, conversation=False)
                return "ok"
            except ValueError as error:
                return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(operate, [True, False]))
    assert results.count("ok") == 1
    assert set(results) & {"PURGE_REQUIRES_TRASH", "PROJECT_NOT_FOUND"}
