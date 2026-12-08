import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier

import pytest
from pydantic import SecretStr

from bioagent.config import Settings
from bioagent.models.store import ModelProfileStore
from bioagent.workbench.store import WorkbenchStore


class Secrets:
    def __init__(self):
        self.values = {}
        self.operations = []
        self.delete_fails = False

    def set(self, ref, value):
        self.operations.append(("set", ref))
        self.values[ref] = value

    def get(self, ref):
        return self.values.get(ref)

    def delete(self, ref):
        self.operations.append(("delete", ref))
        if self.delete_fails:
            raise RuntimeError("synthetic keyring deletion failure")
        self.values.pop(ref, None)


@pytest.fixture
def config(tmp_path):
    from bioagent.models.jev_config import JevSettingsStore

    path = tmp_path / "workbench.sqlite"
    secrets = Secrets()
    with WorkbenchStore(path), ModelProfileStore(
        path, Settings(_env_file=None, deepseek_api_key=None), secrets,
    ) as owner:
        store = JevSettingsStore(owner)
        saved = store.set_credential(1, SecretStr("fixture-old"))
        yield store, owner, secrets, saved.revision


@pytest.mark.parametrize("clear", [False, True])
def test_failed_commit_preserves_the_previous_credential(config, monkeypatch, clear):
    from bioagent.models.jev_config import JevConfigError

    store, owner, secrets, revision = config
    old_ref, = secrets.values
    original = owner._transaction
    inject = True

    @contextmanager
    def transaction():
        nonlocal inject
        with original() as db:
            yield db
            if inject:
                inject = False
                raise sqlite3.OperationalError("synthetic metadata commit failure")

    monkeypatch.setattr(owner, "_transaction", transaction)
    with pytest.raises(JevConfigError, match="JEV_CREDENTIAL_UPDATE_FAILED"):
        store.set_credential(revision, None if clear else SecretStr("fixture-new"))
    assert store.status().revision == revision
    assert store.status().credential_configured
    assert list(secrets.values) == [old_ref]
    assert secrets.values[old_ref].get_secret_value() == "fixture-old"


def test_clear_detaches_before_keyring_cleanup_and_retries_after_reopen(config):
    from bioagent.models.jev_config import JevSettingsStore

    store, owner, secrets, revision = config
    secrets.delete_fails = True
    cleared = store.set_credential(revision, None)
    assert not cleared.credential_configured
    assert cleared.credential_cleanup_pending
    assert secrets.values
    secrets.delete_fails = False
    reopened = JevSettingsStore(owner)
    assert not reopened.status().credential_cleanup_pending
    assert not secrets.values


def test_rotation_and_clear_cannot_both_use_the_same_revision(config):
    from bioagent.models.jev_config import JevConfigError

    store, _, secrets, revision = config
    barrier = Barrier(2, timeout=2)

    def change(value):
        barrier.wait()
        try:
            return store.set_credential(revision, value)
        except JevConfigError as error:
            return error.code

    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(change, SecretStr("fixture-new"))
        second = pool.submit(change, None)
        results = [first.result(), second.result()]
    assert results.count("JEV_REVISION_CONFLICT") == 1
    status = store.status()
    assert status.revision == revision + 1
    assert len(secrets.values) == int(status.credential_configured)
