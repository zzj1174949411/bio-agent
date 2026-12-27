"""Unit tests for headless server-mode authenticated secret vault."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from bioagent.models.profiles import ModelError
from bioagent.models.secrets import ServerSecretStore


def test_server_secret_store_roundtrip_encryption_and_tamper_detection(tmp_path: Path) -> None:
    store = ServerSecretStore(tmp_path)
    secret_val = "sk-deepseek-test-secret-value-999"
    store.set("profile:deepseek-1", SecretStr(secret_val))

    # Never stored in plaintext on disk
    vault_text = (tmp_path / ".secrets.vault.json").read_text(encoding="utf-8")
    assert secret_val not in vault_text

    loaded = store.get("profile:deepseek-1")
    assert loaded is not None
    assert loaded.get_secret_value() == secret_val

    # Tampered ciphertext must fail closed
    vault_data = json.loads(vault_text)
    orig = vault_data["profile:deepseek-1"]
    vault_data["profile:deepseek-1"] = ("A" if orig[0] != "A" else "B") + orig[1:]
    (tmp_path / ".secrets.vault.json").write_text(json.dumps(vault_data), encoding="utf-8")
    with pytest.raises(ModelError, match="SECRET_STORE_UNAVAILABLE"):
        store.get("profile:deepseek-1")

    # Delete cleanly removes entry
    store.delete("profile:deepseek-1")
    assert store.get("profile:deepseek-1") is None
