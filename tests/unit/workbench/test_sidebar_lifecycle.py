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
