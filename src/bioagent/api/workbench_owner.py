"""Browser session compatibility and explicit local workspace access."""

import re
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from fastapi import Request, Response

from bioagent.workbench.models import Conversation
from bioagent.workbench.store import WorkbenchStore

_WORKBENCH_OWNER_COOKIE = "bioagent_workbench_owner"
_OWNER_TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
OWNER_MAX_AGE_SECONDS = 365 * 24 * 60 * 60


def ensure_workbench_owner(request: Request, response: Response) -> str:
    token = _workbench_owner(request)
    if token is None:
        token = token_urlsafe(32)
    # Renew the opaque session for compatibility; it does not authorize workspace data.
    response.set_cookie(
        _WORKBENCH_OWNER_COOKIE,
        token,
        max_age=OWNER_MAX_AGE_SECONDS,
        httponly=True,
        samesite="strict",
    )
    return _owner_hash(token)


def workbench_owner_hash(request: Request) -> str | None:
    token = _workbench_owner(request)
    return _owner_hash(token) if token is not None else None


def _owner_hash(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def _workbench_owner(request: Request) -> str | None:
    token = request.cookies.get(_WORKBENCH_OWNER_COOKIE)
    if not isinstance(token, str) or _OWNER_TOKEN.fullmatch(token) is None:
        return None
    return token


def require_local_conversation(workbench: WorkbenchStore, conversation_id: UUID) -> Conversation:
    """Local single-user access, behind Host/Origin/CSRF middleware.

    Browser cookies never partition workspace data. Legacy owner rows remain
    untouched for old-version maintenance; resource lineage is checked by callers.
    """
    return workbench.get_conversation(conversation_id)
