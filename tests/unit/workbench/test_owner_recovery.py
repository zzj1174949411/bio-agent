import sqlite3
from uuid import uuid4

import pytest

from bioagent.workbench.owner_recovery import recover_owner
from bioagent.workbench.store import WorkbenchStore


@pytest.fixture
def owners(tmp_path):
    path = tmp_path / "wb.sqlite"
    with WorkbenchStore(path) as store:
        project = store.create_project("local")
        chats = [store.create_conversation(project.id, str(i)) for i in range(3)]
        for chat, owner in zip(chats, ("a" * 64, "b" * 64, "c" * 64), strict=True):
            store.bind_conversation_owner(chat.id, owner)
    return path, chats


def test_explicit_recovery_backs_up_and_changes_exactly_one_owner(owners, tmp_path):
    path, chats = owners
    with sqlite3.connect(path) as db:
        before = list(db.iterdump())
    backup = recover_owner(
        path, chats[0].id, chats[1].id, tmp_path / "backup", lambda _: str(chats[0].id)
    )
    with sqlite3.connect(backup) as db:
        assert list(db.iterdump()) == before
    with WorkbenchStore(path) as store:
        assert store.owns_conversation(chats[0].id, "b" * 64)
        assert store.owns_conversation(chats[1].id, "b" * 64)
        assert store.owns_conversation(chats[2].id, "c" * 64)
    with sqlite3.connect(path) as db:
        after = list(db.iterdump())
    assert sum(a != b for a, b in zip(before, after, strict=True)) == 1


def test_recovery_requires_local_confirmation(owners, tmp_path):
    path, chats = owners
    with pytest.raises(ValueError, match="RECOVERY_NOT_CONFIRMED"):
        recover_owner(path, chats[0].id, chats[1].id, tmp_path / "backup", lambda _: "no")
    assert not (tmp_path / "backup").exists()


@pytest.mark.parametrize("changed", [0, 1])
def test_recovery_compare_and_swap_rejects_changed_target_or_source(owners, tmp_path, changed):
    path, chats = owners

    def confirm(_):
        with sqlite3.connect(path) as db:
            db.execute(
                "UPDATE conversation_owners SET owner_token_sha256=? WHERE conversation_id=?",
                ("d" * 64, str(chats[changed].id)),
            )
        return str(chats[0].id)

    with pytest.raises(ValueError, match="RECOVERY_STATE_CHANGED"):
        recover_owner(path, chats[0].id, chats[1].id, tmp_path / "backup", confirm)
    with WorkbenchStore(path) as store:
        assert store.owns_conversation(chats[0].id, ("d" if changed == 0 else "a") * 64)


def test_recovery_rejects_missing_owner_and_same_target(owners, tmp_path):
    path, chats = owners
    for source in (uuid4(), chats[0].id):
        with pytest.raises(ValueError):
            recover_owner(
                path, chats[0].id, source, tmp_path / "backup", lambda _: str(chats[0].id)
            )


def test_backup_failure_prevents_update(owners, tmp_path):
    path, chats = owners
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("occupied", encoding="utf-8")
    with pytest.raises(OSError):
        recover_owner(path, chats[0].id, chats[1].id, blocked, lambda _: str(chats[0].id))
    with WorkbenchStore(path) as store:
        assert store.owns_conversation(chats[0].id, "a" * 64)
