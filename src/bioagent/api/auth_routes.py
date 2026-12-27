"""Server-mode authentication, session cookies, RBAC user management, and audit log routes."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from bioagent.api.dependencies import get_dependencies
from bioagent.auth.store import AuthError, SessionRecord, UserRole

SESSION_COOKIE_NAME = "bioagent_session"

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class CreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=128)
    role: UserRole


class UpdateRoleRequest(BaseModel):
    role: UserRole


def _error_response(code: str, status_code: int) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code})


def require_authenticated_session(
    request: Request,
    *,
    require_csrf: bool = False,
) -> SessionRecord:
    deps = get_dependencies(request)
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    session = deps.auth_store.resolve_session(session_id)
    if session is None:
        raise _error_response("AUTH_REQUIRED", 401)
    if require_csrf:
        provided = request.headers.get("x-csrf-token", "")
        if not provided or not hmac.compare_digest(
            provided.encode("utf-8"), session.csrf_token.encode("utf-8")
        ):
            deps.auth_store.record_audit(
                actor_user_id=session.user.user_id,
                actor_username=session.user.username,
                actor_role=session.user.role.value,
                action="auth_denied",
                resource_type="csrf",
                resource_id=request.url.path,
                status="denied",
                detail={"reason": "csrf_mismatch"},
            )
            raise _error_response("CSRF_TOKEN_REQUIRED", 403)
    return session


def require_roles(
    request: Request,
    allowed_roles: set[UserRole],
    *,
    require_csrf: bool = False,
) -> SessionRecord:
    session = require_authenticated_session(request, require_csrf=require_csrf)
    if session.user.role not in allowed_roles:
        deps = get_dependencies(request)
        deps.auth_store.record_audit(
            actor_user_id=session.user.user_id,
            actor_username=session.user.username,
            actor_role=session.user.role.value,
            action="auth_denied",
            resource_type="rbac",
            resource_id=request.url.path,
            status="denied",
            detail={"required_roles": sorted(r.value for r in allowed_roles)},
        )
        raise _error_response("FORBIDDEN", 403)
    return session


@router.get("/status")
def auth_status(request: Request) -> dict[str, Any]:
    """Publicly report deploy mode and current authenticated session without leaking secrets."""
    deps = get_dependencies(request)
    session = deps.auth_store.resolve_session(request.cookies.get(SESSION_COOKIE_NAME))
    return {
        "deploy_mode": deps.settings.deploy_mode,
        "authenticated": session is not None,
        "user": session.user.to_dict() if session is not None else None,
        "csrf_token": session.csrf_token if session is not None else None,
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    deps = get_dependencies(request)
    try:
        session = deps.auth_store.authenticate(
            payload.username,
            payload.password,
            ttl_seconds=deps.settings.session_ttl_seconds,
        )
    except AuthError as exc:
        raise _error_response(str(exc), 401) from exc
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session.session_id,
        httponly=True,
        samesite="lax",
        secure=deps.settings.cookie_secure,
        max_age=deps.settings.session_ttl_seconds,
        path="/",
    )
    return {
        "user": session.user.to_dict(),
        "csrf_token": session.csrf_token,
        "expires_at": session.expires_at,
    }


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    deps = get_dependencies(request)
    session_id = request.cookies.get(SESSION_COOKIE_NAME)
    if session_id:
        deps.auth_store.revoke_session(session_id)
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    session = require_authenticated_session(request, require_csrf=False)
    return {
        "user": session.user.to_dict(),
        "csrf_token": session.csrf_token,
        "expires_at": session.expires_at,
    }


@router.post("/users", status_code=201)
def create_user(payload: CreateUserRequest, request: Request) -> dict[str, Any]:
    session = require_roles(request, {UserRole.ADMIN}, require_csrf=True)
    deps = get_dependencies(request)
    try:
        user = deps.auth_store.create_user(
            payload.username,
            payload.password,
            payload.role,
            actor_user_id=session.user.user_id,
            actor_username=session.user.username,
            actor_role=session.user.role.value,
        )
    except AuthError as exc:
        code = str(exc)
        status = 409 if code == "USERNAME_EXISTS" else 422
        raise _error_response(code, status) from exc
    return {"user": user.to_dict()}


@router.get("/users")
def list_users(request: Request) -> dict[str, Any]:
    require_roles(request, {UserRole.ADMIN}, require_csrf=False)
    deps = get_dependencies(request)
    return {"users": [user.to_dict() for user in deps.auth_store.list_users()]}


@router.patch("/users/{user_id}/role")
def update_user_role(
    user_id: str,
    payload: UpdateRoleRequest,
    request: Request,
) -> dict[str, Any]:
    session = require_roles(request, {UserRole.ADMIN}, require_csrf=True)
    deps = get_dependencies(request)
    try:
        updated = deps.auth_store.update_user_role(
            user_id,
            payload.role,
            actor_user_id=session.user.user_id,
            actor_username=session.user.username,
            actor_role=session.user.role.value,
        )
    except AuthError as exc:
        raise _error_response(str(exc), 404) from exc
    return {"user": updated.to_dict()}


@router.get("/audit-logs")
def list_audit_logs(
    request: Request,
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    require_roles(request, {UserRole.ADMIN}, require_csrf=False)
    deps = get_dependencies(request)
    return {"events": deps.auth_store.list_audit_events(limit=limit)}
