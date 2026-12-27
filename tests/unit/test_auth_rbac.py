"""Unit tests for server-mode authentication, scrypt password hashing, RBAC, and audit logs."""

from __future__ import annotations

from pathlib import Path

import pytest

from bioagent.auth.store import AuthError, AuthStore, UserRole


def test_user_creation_password_hashing_and_session_lifecycle(tmp_path: Path) -> None:
    store = AuthStore(tmp_path / "auth.sqlite")
    admin = store.create_user("alice_admin", "StrongPass!2026", UserRole.ADMIN)
    assert admin.username == "alice_admin"
    assert admin.role is UserRole.ADMIN

    # Password is never stored in plaintext and verifies with constant-time scrypt
    raw_hash = store.get_password_hash(admin.user_id)
    assert raw_hash.startswith("scrypt$")
    assert "StrongPass!2026" not in raw_hash

    session = store.authenticate("alice_admin", "StrongPass!2026", ttl_seconds=3600)
    assert session.user.user_id == admin.user_id
    assert len(session.session_id) >= 32
    assert len(session.csrf_token) >= 32

    resolved = store.resolve_session(session.session_id)
    assert resolved is not None
    assert resolved.user.role is UserRole.ADMIN

    # Wrong password rejected and audited
    with pytest.raises(AuthError, match="INVALID_CREDENTIALS"):
        store.authenticate("alice_admin", "WrongPass!", ttl_seconds=3600)

    # Logout revokes session
    store.revoke_session(session.session_id)
    assert store.resolve_session(session.session_id) is None

    events = store.list_audit_events(limit=20)
    actions = [event["action"] for event in events]
    assert "user_create" in actions
    assert "login_success" in actions
    assert "login_failed" in actions
    assert "logout" in actions


def test_rbac_role_updates_and_duplicate_username_rejection(tmp_path: Path) -> None:
    store = AuthStore(tmp_path / "auth.sqlite")
    user = store.create_user("bob", "ResearcherPass#1", UserRole.RESEARCHER)

    with pytest.raises(AuthError, match="USERNAME_EXISTS"):
        store.create_user("bob", "AnotherPass#2", UserRole.VIEWER)

    updated = store.update_user_role(user.user_id, UserRole.VIEWER, actor_user_id="system")
    assert updated.role is UserRole.VIEWER

    # Weak password rejected
    with pytest.raises(AuthError, match="WEAK_PASSWORD"):
        store.create_user("short", "123", UserRole.VIEWER)
