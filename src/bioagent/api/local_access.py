"""Local browser request boundary, including credential request redaction."""

from http.cookies import SimpleCookie
from secrets import compare_digest
from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bioagent.auth.store import UserRole
from bioagent.knowledge.limits import MAX_REQUEST_BYTES
from bioagent.services.research import UPLOAD_BYTES


def is_workbench_path(path: str) -> bool:
    return any(
        path == prefix or path.startswith(prefix + "/")
        for prefix in (
            "/api/v1/model-profiles",
            "/api/v1/model-connections",
            "/api/v1/workbench",
            "/api/v1/workflows",
            "/api/v1/geo",
            "/api/v1/extensions",
            "/api/v1/knowledge",
            "/api/v1/control-center",
        )
    )


class LocalAccessMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        allowed_hosts: tuple[str, ...],
        dev_origin: str | None,
        csrf_token: str,
        matrix_request_bytes: int = 10 * 1024 * 1024 + 64 * 1024,
        deploy_mode: str = "local",
        trust_proxy_headers: bool = False,
    ) -> None:
        self._app = app
        self._hosts = allowed_hosts
        self._dev_origin = dev_origin
        self._csrf = csrf_token
        self._matrix_request_bytes = matrix_request_bytes
        self._deploy_mode = deploy_mode
        self._trust_proxy_headers = trust_proxy_headers

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers: dict[bytes, list[bytes]] = {}
        for key, value in scope.get("headers", []):
            headers.setdefault(key.lower(), []).append(value)
        protected = is_workbench_path(scope.get("path", ""))
        # Preserve existing non-browser HTTP clients. All new endpoints and
        # browser-origin requests pass the local Host/Origin boundary below.
        if not protected and b"origin" not in headers:
            await self._app(scope, receive, send)
            return

        def one(key: bytes) -> str:
            values = headers.get(key, [])
            return values[0].decode("latin-1") if len(values) == 1 else ""

        async def reject(code: str, status: int = 403) -> None:
            await JSONResponse({"detail": {"code": code}}, status_code=status)(scope, receive, send)

        host = one(b"host")
        try:
            url = urlsplit("//" + host)
            if (
                not host
                or url.hostname not in self._hosts
                or url.username is not None
                or url.path
                or url.query
                or url.fragment
                or any(c.isspace() for c in host)
            ):
                raise ValueError
            _ = url.port
        except ValueError:
            await reject("LOCAL_HOST_REJECTED")
            return
        origin = one(b"origin")
        forwarded_proto = one(b"x-forwarded-proto").split(",", 1)[0].strip().lower()
        effective_scheme = (
            forwarded_proto
            if self._trust_proxy_headers and forwarded_proto in {"http", "https"}
            else str(scope.get("scheme", "http"))
        )
        same_origin = f"{effective_scheme}://{host}"
        if b"origin" in headers and (not origin or origin not in {same_origin, self._dev_origin}):
            await reject("LOCAL_ORIGIN_REJECTED")
            return
        path_str = str(scope.get("path", ""))
        if path_str.startswith(("/api/v1/auth/", "/api/v1/compute/")):
            # Auth and Compute routes enforce per-session HttpOnly cookies, RBAC, and session CSRF.
            await self._app(scope, receive, send)
            return
        if not is_workbench_path(path_str):
            await self._app(scope, receive, send)
            return
        if one(b"sec-fetch-site") == "cross-site":
            await reject("LOCAL_ORIGIN_REJECTED")
            return
        expected_csrf = self._csrf
        if self._deploy_mode == "server":
            cookie_header = one(b"cookie")
            jar: SimpleCookie = SimpleCookie()
            if cookie_header:
                jar.load(cookie_header)
            morsel = jar.get("bioagent_session")
            session_id = morsel.value if morsel is not None else None
            app_obj = scope.get("app")
            deps = getattr(getattr(app_obj, "state", None), "dependencies", None)
            session = (
                deps.auth_store.resolve_session(session_id)
                if deps is not None and hasattr(deps, "auth_store")
                else None
            )
            if session is None:
                await reject("AUTH_REQUIRED", 401)
                return
            if (
                scope.get("method") not in {"GET", "HEAD", "OPTIONS"}
                and session.user.role is UserRole.VIEWER
            ):
                await reject("FORBIDDEN", 403)
                return
            expected_csrf = session.csrf_token

        if scope.get("method") not in {"GET", "HEAD", "OPTIONS"}:
            token = one(b"x-csrf-token")
            if not compare_digest(token.encode(), expected_csrf.encode()):
                await reject("CSRF_TOKEN_REQUIRED")
                return
            # Bound the actual body, including chunked requests. Never log it.
            body = bytearray()
            path = scope.get("path", "")
            if path == "/api/v1/knowledge/assessment-datasets":
                body_limit = 256 * 1024
            elif path == "/api/v1/knowledge/assessments" or (
                path.startswith("/api/v1/knowledge/bases/") and path.endswith("/documents")
            ):
                body_limit = MAX_REQUEST_BYTES
            elif (
                scope.get("method") == "POST"
                and one(b"content-type").split(";", 1)[0].strip().lower() == "multipart/form-data"
                and path.startswith("/api/v1/workbench/conversations/")
                and path.endswith(("/matrices", "/research"))
            ):
                body_limit = (
                    UPLOAD_BYTES + 256 * 1024
                    if path.endswith("/research") else self._matrix_request_bytes
                )
            elif path == "/api/v1/geo" or path.startswith("/api/v1/geo/"):
                body_limit = 2 * 1024 * 1024
            elif path.startswith("/api/v1/control-center/aidd/"):
                body_limit = 64 * 1024 * 1024 + 256 * 1024
            else:
                body_limit = 32 * 1024
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                fragment = message.get("body", b"")
                if len(body) + len(fragment) > body_limit:
                    await reject("REQUEST_TOO_LARGE", 413)
                    return
                body.extend(fragment)
                if not message.get("more_body", False):
                    break
            consumed = False

            async def bounded_receive() -> Message:
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self._app(scope, bounded_receive, send)
            return
        await self._app(scope, receive, send)
