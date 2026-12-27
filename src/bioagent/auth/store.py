"""SQLite-backed authentication, scrypt password hashing, RBAC, and audit logging."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from secrets import token_bytes, token_urlsafe
from typing import Any
from uuid import uuid4

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,64}$")
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32


class AuthError(ValueError):
    """Stable deterministic error code for auth and RBAC failures."""


class UserRole(StrEnum):
    ADMIN = "admin"
    RESEARCHER = "researcher"
    VIEWER = "viewer"


@dataclass(frozen=True)
class UserRecord:
    user_id: str
    username: str
    role: UserRole
    is_active: bool
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "username": self.username,
            "role": self.role.value,
            "is_active": self.is_active,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class SessionRecord:
    session_id: str
    user: UserRecord
    csrf_token: str
    expires_at: str


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def hash_password(password: str) -> str:
    if len(password) < 8 or len(password) > 128:
        raise AuthError("WEAK_PASSWORD")
    salt = token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    digest_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${digest_b64}"


def verify_password(password: str, encoded: str) -> bool:
    parts = encoded.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = base64.urlsafe_b64decode(parts[4].encode("ascii"))
        expected = base64.urlsafe_b64decode(parts[5].encode("ascii"))
    except (ValueError, TypeError):
        return False
    actual = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=len(expected),
    )
    return hmac.compare_digest(actual, expected)


class AuthStore:
    """Durable SQLite store for users, sessions, RBAC roles, and operation audit logs."""

    def __init__(self, db_path: Path) -> None:
        self._path = db_path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'researcher', 'viewer')),
                    password_hash TEXT NOT NULL,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    csrf_token TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    actor_user_id TEXT,
                    actor_username TEXT,
                    actor_role TEXT,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT,
                    status TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_events(created_at DESC);
                """
            )

    def ensure_bootstrap_admin(
        self, username: str | None, password: str | None
    ) -> UserRecord | None:
        if not username or not password:
            return None
        existing = self.get_user_by_username(username)
        if existing is not None:
            return existing
        return self.create_user(username, password, UserRole.ADMIN, actor_user_id="bootstrap")

    def create_user(
        self,
        username: str,
        password: str,
        role: UserRole,
        *,
        actor_user_id: str | None = None,
        actor_username: str | None = None,
        actor_role: str | None = None,
    ) -> UserRecord:
        cleaned = username.strip()
        if not _USERNAME_RE.match(cleaned):
            raise AuthError("INVALID_USERNAME")
        pw_hash = hash_password(password)
        user_id = str(uuid4())
        now = _iso(_utc_now())
        try:
            with self._connect() as conn:
                conn.execute(
                    """
                    INSERT INTO users (
                        user_id, username, role, password_hash, is_active, created_at
                    )
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (user_id, cleaned, role.value, pw_hash, now),
                )
        except sqlite3.IntegrityError as exc:
            raise AuthError("USERNAME_EXISTS") from exc
        record = UserRecord(
            user_id=user_id,
            username=cleaned,
            role=role,
            is_active=True,
            created_at=now,
        )
        self.record_audit(
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_role=actor_role,
            action="user_create",
            resource_type="user",
            resource_id=user_id,
            status="ok",
            detail={"username": cleaned, "role": role.value},
        )
        return record

    def get_password_hash(self, user_id: str) -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT password_hash FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        if row is None:
            raise AuthError("USER_NOT_FOUND")
        return str(row["password_hash"])

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT user_id, username, role, is_active, created_at "
                "FROM users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def get_user_by_username(self, username: str) -> UserRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT user_id, username, role, is_active, created_at "
                "FROM users WHERE username = ?",
                (username.strip(),),
            ).fetchone()
        return self._row_to_user(row) if row is not None else None

    def list_users(self) -> list[UserRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_id, username, role, is_active, created_at "
                "FROM users ORDER BY created_at ASC"
            ).fetchall()
        return [self._row_to_user(row) for row in rows]

    def update_user_role(
        self,
        user_id: str,
        new_role: UserRole,
        *,
        actor_user_id: str | None = None,
        actor_username: str | None = None,
        actor_role: str | None = None,
    ) -> UserRecord:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE users SET role = ? WHERE user_id = ?",
                (new_role.value, user_id),
            )
            if cur.rowcount == 0:
                raise AuthError("USER_NOT_FOUND")
        updated = self.get_user_by_id(user_id)
        if updated is None:
            raise AuthError("USER_NOT_FOUND")
        self.record_audit(
            actor_user_id=actor_user_id,
            actor_username=actor_username,
            actor_role=actor_role,
            action="user_role_update",
            resource_type="user",
            resource_id=user_id,
            status="ok",
            detail={"role": new_role.value},
        )
        return updated

    def authenticate(
        self,
        username: str,
        password: str,
        *,
        ttl_seconds: int = 8 * 3600,
    ) -> SessionRecord:
        cleaned = username.strip()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT user_id, username, role, password_hash, is_active, created_at
                FROM users
                WHERE username = ?
                """,
                (cleaned,),
            ).fetchone()
        if row is None or not bool(row["is_active"]) or not verify_password(
            password, str(row["password_hash"])
        ):
            self.record_audit(
                actor_user_id=str(row["user_id"]) if row is not None else None,
                actor_username=cleaned,
                actor_role=str(row["role"]) if row is not None else None,
                action="login_failed",
                resource_type="session",
                resource_id=None,
                status="denied",
                detail={"reason": "invalid_credentials"},
            )
            raise AuthError("INVALID_CREDENTIALS")

        user = self._row_to_user(row)
        session_id = token_urlsafe(32)
        csrf_token = token_urlsafe(32)
        now = _utc_now()
        expires = _iso(now + timedelta(seconds=ttl_seconds))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, user_id, csrf_token, expires_at, revoked_at, created_at
                )
                VALUES (?, ?, ?, ?, NULL, ?)
                """,
                (session_id, user.user_id, csrf_token, expires, _iso(now)),
            )
        self.record_audit(
            actor_user_id=user.user_id,
            actor_username=user.username,
            actor_role=user.role.value,
            action="login_success",
            resource_type="session",
            resource_id=session_id[:12],
            status="ok",
            detail={},
        )
        return SessionRecord(
            session_id=session_id,
            user=user,
            csrf_token=csrf_token,
            expires_at=expires,
        )

    def resolve_session(self, session_id: str | None) -> SessionRecord | None:
        if not session_id:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT s.session_id, s.csrf_token, s.expires_at, s.revoked_at,
                       u.user_id, u.username, u.role, u.is_active, u.created_at
                FROM sessions s
                JOIN users u ON u.user_id = s.user_id
                WHERE s.session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None or row["revoked_at"] is not None or not bool(row["is_active"]):
            return None
        try:
            expires_dt = datetime.fromisoformat(str(row["expires_at"]))
        except ValueError:
            return None
        if expires_dt <= _utc_now():
            return None
        return SessionRecord(
            session_id=str(row["session_id"]),
            user=self._row_to_user(row),
            csrf_token=str(row["csrf_token"]),
            expires_at=str(row["expires_at"]),
        )

    def revoke_session(self, session_id: str) -> None:
        resolved = self.resolve_session(session_id)
        now = _iso(_utc_now())
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET revoked_at = ? WHERE session_id = ? AND revoked_at IS NULL",
                (now, session_id),
            )
        if resolved is not None:
            self.record_audit(
                actor_user_id=resolved.user.user_id,
                actor_username=resolved.user.username,
                actor_role=resolved.user.role.value,
                action="logout",
                resource_type="session",
                resource_id=session_id[:12],
                status="ok",
                detail={},
            )

    def record_audit(
        self,
        *,
        actor_user_id: str | None,
        actor_username: str | None,
        actor_role: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None,
        status: str,
        detail: dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_events (
                    event_id, actor_user_id, actor_username, actor_role,
                    action, resource_type, resource_id, status, detail_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid4()),
                    actor_user_id,
                    actor_username,
                    actor_role,
                    action,
                    resource_type,
                    resource_id,
                    status,
                    json.dumps(detail, ensure_ascii=False),
                    _iso(_utc_now()),
                ),
            )

    def list_audit_events(self, *, limit: int = 100) -> list[dict[str, Any]]:
        bounded = max(1, min(limit, 500))
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_id, actor_user_id, actor_username, actor_role,
                       action, resource_type, resource_id, status, detail_json, created_at
                FROM audit_events
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (bounded,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "event_id": str(row["event_id"]),
                    "actor_user_id": row["actor_user_id"],
                    "actor_username": row["actor_username"],
                    "actor_role": row["actor_role"],
                    "action": str(row["action"]),
                    "resource_type": str(row["resource_type"]),
                    "resource_id": row["resource_id"],
                    "status": str(row["status"]),
                    "detail": json.loads(str(row["detail_json"])),
                    "created_at": str(row["created_at"]),
                }
            )
        return results

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserRecord:
        return UserRecord(
            user_id=str(row["user_id"]),
            username=str(row["username"]),
            role=UserRole(str(row["role"])),
            is_active=bool(row["is_active"]),
            created_at=str(row["created_at"]),
        )
