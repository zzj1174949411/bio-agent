"""OS credentials for local desktop mode and authenticated vault for headless server containers."""

from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import os
from pathlib import Path
from secrets import token_bytes
from typing import Protocol

import keyring
from keyring.backend import KeyringBackend
from pydantic import SecretStr

from bioagent.models.profiles import ModelError


class SecretStore(Protocol):
    def set(self, ref: str, value: SecretStr) -> None: ...
    def get(self, ref: str) -> SecretStr | None: ...
    def delete(self, ref: str) -> None: ...


class SystemSecretStore:
    _SERVICE = "bioagent.model-profiles"
    _SYSTEM_BACKENDS = {
        ("keyring.backends.Windows", "WinVaultKeyring"),
        ("keyring.backends.macOS", "Keyring"),
        ("keyring.backends.SecretService", "Keyring"),
        ("keyring.backends.kwallet", "DBusKeyring"),
        ("keyring.backends.kwallet", "DBusKeyringKWallet4"),
        ("keyring.backends.kwallet", "DBusKeyringKWallet5"),
    }

    def _backend(self) -> KeyringBackend:
        backend = keyring.get_keyring()
        # Chainers may include an insecure third-party fallback. Fail closed;
        # users must configure a supported OS backend for managed credentials.
        if (type(backend).__module__, type(backend).__name__) not in self._SYSTEM_BACKENDS:
            raise ModelError("SECRET_STORE_UNAVAILABLE")
        return backend

    def set(self, ref: str, value: SecretStr) -> None:
        try:
            self._backend().set_password(self._SERVICE, ref, value.get_secret_value())
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None

    def get(self, ref: str) -> SecretStr | None:
        try:
            value = self._backend().get_password(self._SERVICE, ref)
            return SecretStr(value) if value is not None else None
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None

    def delete(self, ref: str) -> None:
        try:
            backend = self._backend()
            if backend.get_password(self._SERVICE, ref) is not None:
                backend.delete_password(self._SERVICE, ref)
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None


def _keystream(master_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(master_key + nonce + counter.to_bytes(4, "big")).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


class ServerSecretStore:
    """Authenticated local-volume secret vault for headless Linux/Docker server mode.

    Persists credentials inside ``data_dir/.secrets.vault.json`` with 0600 permissions,
    per-secret random nonce, SHA-256 CTR stream encryption, and HMAC-SHA256 integrity tag.
    """

    def __init__(self, data_dir: Path) -> None:
        self._dir = data_dir
        self._dir.mkdir(parents=True, exist_ok=True)
        self._key_path = self._dir / ".secrets.key"
        self._vault_path = self._dir / ".secrets.vault.json"

    def _master_key(self) -> bytes:
        env_key = os.environ.get("BIOAGENT_SECRET_MASTER_KEY", "").strip()
        if env_key:
            return hashlib.sha256(env_key.encode("utf-8")).digest()
        if self._key_path.is_file():
            raw = self._key_path.read_bytes()
            if len(raw) >= 32:
                return hashlib.sha256(raw).digest()
        generated = token_bytes(32)
        self._key_path.write_bytes(generated)
        with contextlib.suppress(OSError):
            os.chmod(self._key_path, 0o600)
        return hashlib.sha256(generated).digest()

    def _load_vault(self) -> dict[str, str]:
        if not self._vault_path.is_file():
            return {}
        try:
            data = json.loads(self._vault_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except (OSError, ValueError):
            pass
        raise ModelError("SECRET_STORE_UNAVAILABLE")

    def _save_vault(self, data: dict[str, str]) -> None:
        tmp = self._vault_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(tmp, 0o600)
        tmp.replace(self._vault_path)
        with contextlib.suppress(OSError):
            os.chmod(self._vault_path, 0o600)

    def set(self, ref: str, value: SecretStr) -> None:
        try:
            key = self._master_key()
            plaintext = value.get_secret_value().encode("utf-8")
            nonce = token_bytes(16)
            stream = _keystream(key, nonce, len(plaintext))
            ciphertext = bytes(a ^ b for a, b in zip(plaintext, stream, strict=True))
            mac = hmac.new(key, ref.encode("utf-8") + nonce + ciphertext, hashlib.sha256).digest()
            token = base64.urlsafe_b64encode(nonce + mac + ciphertext).decode("ascii")
            vault = self._load_vault()
            vault[ref] = token
            self._save_vault(vault)
        except ModelError:
            raise
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None

    def get(self, ref: str) -> SecretStr | None:
        try:
            vault = self._load_vault()
            encoded = vault.get(ref)
            if encoded is None:
                return None
            raw = base64.urlsafe_b64decode(encoded.encode("ascii"))
            if len(raw) < 48:
                raise ModelError("SECRET_STORE_UNAVAILABLE")
            nonce, mac, ciphertext = raw[:16], raw[16:48], raw[48:]
            key = self._master_key()
            expected_mac = hmac.new(
                key, ref.encode("utf-8") + nonce + ciphertext, hashlib.sha256
            ).digest()
            if not hmac.compare_digest(mac, expected_mac):
                raise ModelError("SECRET_STORE_UNAVAILABLE")
            stream = _keystream(key, nonce, len(ciphertext))
            plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream, strict=True))
            return SecretStr(plaintext.decode("utf-8"))
        except ModelError:
            raise
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None

    def delete(self, ref: str) -> None:
        try:
            vault = self._load_vault()
            if ref in vault:
                del vault[ref]
                self._save_vault(vault)
        except ModelError:
            raise
        except Exception:
            raise ModelError("SECRET_STORE_UNAVAILABLE") from None
