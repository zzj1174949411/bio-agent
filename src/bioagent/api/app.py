from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator, Mapping
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path
from secrets import token_urlsafe

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from bioagent.api.aidd_routes import router as aidd_router
from bioagent.api.auth_routes import router as auth_router
from bioagent.api.compute_routes import router as compute_router
from bioagent.api.control_center_routes import router as control_center_router
from bioagent.api.dependencies import build_dependencies
from bioagent.api.extension_routes import router as extension_router
from bioagent.api.geo_routes import router as geo_router
from bioagent.api.knowledge_article_routes import router as knowledge_article_router
from bioagent.api.knowledge_assessment_routes import router as knowledge_assessment_router
from bioagent.api.knowledge_retrieval_routes import router as retrieval_router
from bioagent.api.knowledge_routes import router as knowledge_router
from bioagent.api.local_access import LocalAccessMiddleware, is_workbench_path
from bioagent.api.matrix_routes import router as matrix_router
from bioagent.api.model_routes import router as model_router
from bioagent.api.research_routes import router as research_router
from bioagent.api.routes import router
from bioagent.api.step_artifact_routes import router as step_artifact_router
from bioagent.api.wiki_routes import router as wiki_router
from bioagent.api.workbench_evidence_routes import router as evidence_router
from bioagent.api.workbench_routes import router as workbench_router
from bioagent.api.workflow_routes import router as workflow_router
from bioagent.config import Settings
from bioagent.control_center.evaluations import EvaluationError
from bioagent.extensions.policy import ExtensionError
from bioagent.knowledge.store import KnowledgeError
from bioagent.models.profiles import ModelError
from bioagent.services.datasets import DatasetImportError
from bioagent.services.matrices import MatrixService
from bioagent.services.research import ResearchError
from bioagent.workflows.constraints import ToolConstraintError
from bioagent.workflows.models import WorkflowConflict


class RequestSizeLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self._app = app
        self._max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] == "http"
            and scope.get("method") == "POST"
            and (
                scope.get("path") == "/api/v1/datasets"
                or (
                    str(scope.get("path", "")).startswith("/api/v1/workbench/conversations/")
                    and str(scope.get("path", "")).endswith("/matrices")
                )
            )
        ):
            headers = dict(scope.get("headers", []))
            raw_length = headers.get(b"content-length")
            try:
                content_length = int(raw_length) if raw_length is not None else None
            except ValueError:
                content_length = -1
            if content_length is None:
                await self._reject(scope, receive, send, 411, "CONTENT_LENGTH_REQUIRED")
                return
            if content_length < 0:
                await self._reject(scope, receive, send, 400, "INVALID_CONTENT_LENGTH")
                return
            if content_length > self._max_bytes:
                await self._reject(scope, receive, send, 413, "UPLOAD_TOO_LARGE")
                return
        await self._app(scope, receive, send)

    @staticmethod
    async def _reject(
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        code: str,
    ) -> None:
        body = json.dumps({"detail": {"code": code}}, separators=(",", ":")).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class FrontendStaticFiles(StaticFiles):
    """Serve the built SPA with cache policy that cannot retain an old index."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or "." in Path(path).name:
                raise
            entry = "index.html"
            application_path = path.replace("\\", "/").lstrip("/")
            for application in ("agent", "knowledge", "control-center"):
                if application_path.startswith(application + "/"):
                    entry = application + "/index.html"
                    break
            response = await super().get_response(entry, scope)
        if response.status_code == 200:
            if Path(path).suffix.lower() in {".js", ".mjs"}:
                # Windows may register JavaScript as text/plain. ES modules are
                # blocked by browsers unless they have a JavaScript MIME type.
                response.headers["Content-Type"] = "application/javascript; charset=utf-8"
            content_type = response.headers.get("content-type", "")
            if content_type.startswith("text/html"):
                response.headers["Cache-Control"] = "no-store"
            elif re.search(r"-[0-9a-f]{6,}\.", path, flags=re.IGNORECASE):
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            else:
                response.headers["Cache-Control"] = "no-store"
        return response


def create_app(
    settings: Settings | None = None,
    overrides: Mapping[str, object] | None = None,
) -> FastAPI:
    configured_settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with ExitStack() as stack:
            app.state.dependencies = build_dependencies(
                configured_settings,
                overrides=overrides,
                stack=stack,
            )
            MatrixService(configured_settings.data_dir / "matrices.sqlite").recover(
                app.state.dependencies.workbench
            )
            stack.enter_context(app.state.dependencies.workflows.scheduler())
            await app.state.dependencies.turn_service.start()
            await app.state.dependencies.answer_service.start()
            await app.state.dependencies.wiki_service.start()
            await app.state.dependencies.knowledge_assessment.start()
            try:
                yield
            finally:
                try:
                    await app.state.dependencies.knowledge_assessment.close()
                    await app.state.dependencies.live_evaluations.close()
                    await app.state.dependencies.wiki_service.close()
                    await app.state.dependencies.answer_service.close()
                    await app.state.dependencies.turn_service.close()
                finally:
                    await app.state.dependencies.mcp_client.close()

    app = FastAPI(title="Bio-Agent API", version="0.1.0", lifespan=lifespan)
    app.state.csrf_token = token_urlsafe(32)

    @app.exception_handler(EvaluationError)
    async def evaluation_error(request: Request, error: EvaluationError) -> JSONResponse:
        code = str(error)
        codes = {
            "EVALUATION_JOB_NOT_FOUND": 404,
            "EVALUATION_MODEL_CHANGED": 409,
            "EVALUATION_PREFLIGHT_CHANGED": 409,
            "EVALUATION_REQUEST_CONFLICT": 409,
            "EVALUATION_QUEUE_FULL": 429,
            "EVALUATION_SERVICE_CLOSED": 503,
            "EVALUATION_QUESTION_SET_INVALID": 422,
            "EVALUATION_LIMITS_UNSUPPORTED": 422,
            "EVALUATION_WIKI_SNAPSHOT_REQUIRED": 409,
            "EVALUATION_SNAPSHOT_MISMATCH": 409,
            "EVALUATION_NO_READY_DOCUMENTS": 409,
            "EVIDENCE_STALE": 409,
            "EVALUATION_NOT_FOUND": 404,
            "EVALUATION_QUESTION_NOT_FOUND": 404,
            "EVALUATION_REVISION_CONFLICT": 409,
            "EVALUATION_PROTOCOL_MISMATCH": 409,
            "EVALUATION_REPORT_INVALID": 422,
            "EVALUATION_SCORE_INVALID": 422,
            "EVALUATION_PROTOCOL_INVALID": 422,
            "EVALUATION_SPLIT_INVALID": 422,
            "UNRUN_CANNOT_BE_SCORED": 422,
            "FAILED_CANNOT_BE_CORRECT": 422,
            "EVALUATION_FIXTURE_UNAVAILABLE": 503,
        }
        return JSONResponse(
            {"detail": {"code": code if code in codes else "EVALUATION_UNAVAILABLE"}},
            status_code=codes.get(code, 503),
        )

    @app.exception_handler(KnowledgeError)
    async def knowledge_error(request: Request, error: KnowledgeError) -> JSONResponse:
        codes = {
            "REVISION_CONFLICT": 409,
            "NOTE_NOT_FOUND": 404,
            "NOTE_KIND_UNSUPPORTED": 422,
            "REQUEST_INVALID": 422,
            "BASE_NOT_FOUND": 404,
            "DOCUMENT_NOT_FOUND": 404,
            "JOB_NOT_FOUND": 404,
            "ASSET_NOT_FOUND": 404,
            "REVISION_NOT_PUBLISHED": 409,
            "JOB_CONFLICT": 409,
            "PDF_TOO_LARGE": 413,
            "PDF_INVALID": 422,
            "PDF_BATCH_LIMIT": 422,
            "BASE_NAME_INVALID": 422,
            "INVALID_ID": 422,
            "RESOURCE_INTEGRITY_FAILED": 503,
            "PARSE_OUTPUT_INVALID": 503,
            "RAG_DEPENDENCY_MISSING": 503,
            "RAG_DEPENDENCY_VERSION": 503,
            "RAG_MODELS_MISSING": 503,
            "RAG_MODELS_INVALID": 503,
            "RAG_NOT_READY": 503,
            "INDEX_NOT_FOUND": 404,
            "INDEX_CONFLICT": 409,
            "INDEX_MODEL_MISMATCH": 409,
            "INDEX_OWNER_CONFLICT": 409,
            "INDEX_INTEGRITY_FAILED": 503,
            "EVIDENCE_INVALID": 422,
            "EVIDENCE_LIMIT": 422,
            "EVIDENCE_NOT_FOUND": 404,
            "EVIDENCE_STALE": 409,
            "ASSESSMENT_NOT_FOUND": 404,
            "ASSESSMENT_DATASET_NOT_FOUND": 404,
            "ASSESSMENT_REQUEST_CONFLICT": 409,
            "ASSESSMENT_RESUME_UNAVAILABLE": 409,
            "ASSESSMENT_DOCUMENT_NOT_READY": 409,
            "ASK_NOT_FOUND": 404,
            "ASK_QUEUE_FULL": 429,
            "EVALUATION_LIMITS_UNSUPPORTED": 422,
            "EVALUATION_SNAPSHOT_MISMATCH": 409,
            "EVALUATION_MODEL_MISMATCH": 409,
            "PREVIEW_UNAVAILABLE": 503,
            "WIKI_PAGE_NOT_FOUND": 404,
            "WIKI_JOB_NOT_FOUND": 404,
            "WIKI_PAGE_STALE": 409,
            "WIKI_BUILD_CONFLICT": 409,
            "WIKI_PREFLIGHT_CHANGED": 409,
            "WIKI_NO_EVIDENCE": 409,
            "WIKI_QUEUE_FULL": 429,
            "WIKI_CITATION_INVALID": 422,
            "WIKI_INPUT_LIMIT": 413,
        }
        code = error.code if error.code in codes else "KNOWLEDGE_UNAVAILABLE"
        return JSONResponse({"detail": {"code": code}}, status_code=codes.get(code, 503))

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        if request.url.path == "/api/v1/knowledge/assessment-datasets":
            fields = {
                "schema_version", "name", "questions", "id", "question", "answerable",
                "reference_answer", "reference_claims", "category", "evidence",
                "source_sha256", "page", "quote",
            }
            issues = [
                {"field": ".".join(str(part) for part in item["loc"]
                                   if type(part) is int or part in fields) or "dataset",
                 "issue": item["type"]}
                for item in error.errors()[:10]
            ]
            return JSONResponse(
                {"detail": {"code": "ASSESSMENT_DATASET_INVALID", "issues": issues}},
                status_code=422,
            )
        if is_workbench_path(request.url.path):
            # Pydantic errors include raw inputs by default, including malformed keys.
            return JSONResponse({"detail": {"code": "REQUEST_INVALID"}}, status_code=422)
        return await request_validation_exception_handler(request, error)

    @app.exception_handler(ValidationError)
    async def profile_validation_error(request: Request, error: ValidationError) -> JSONResponse:
        return JSONResponse({"detail": {"code": "PROFILE_INVALID"}}, status_code=422)

    @app.exception_handler(ModelError)
    async def model_error(request: Request, error: ModelError) -> JSONResponse:
        codes = {
            "PROFILE_READ_ONLY": 409,
            "CONNECTION_NOT_FOUND": 404,
            "CONNECTION_REVISION_CONFLICT": 409,
            "CONNECTION_IN_USE": 409,
            "CONNECTION_EDIT_REQUIRED": 409,
            "MODEL_CONNECTION_CHANGED": 409,
            "MODEL_CATALOG_REDIRECT": 502,
            "MODEL_CATALOG_INVALID": 502,
            "MODEL_CATALOG_TOO_LARGE": 502,
            "MODEL_CATALOG_UNSUPPORTED": 422,
            "MODEL_CATALOG_UNAVAILABLE": 502,
            "MODEL_CATALOG_TIMEOUT": 504,
            "MODEL_AUTH_FAILED": 401,
            "PROFILE_REVISION_CONFLICT": 409,
            "PROFILE_INVALID": 422,
            "INVALID_LIMIT": 422,
            "INVALID_CURSOR": 422,
            "CREDENTIAL_INVALID": 422,
            "MODEL_NOT_CONFIGURED": 404,
            "SECRET_STORE_UNAVAILABLE": 503,
        }
        code = error.code if error.code in codes else "MODEL_UNAVAILABLE"
        return JSONResponse({"detail": {"code": code}}, status_code=codes.get(code, 503))

    @app.exception_handler(ExtensionError)
    async def extension_error(request: Request, error: ExtensionError) -> JSONResponse:
        codes = {
            "MCP_SERVER_NOT_FOUND": 404,
            "TOOL_NOT_FOUND": 404,
            "APPROVAL_NOT_FOUND": 404,
            "MCP_NOT_CONNECTED": 409,
            "MCP_SERVER_DISABLED": 409,
            "MCP_SERVER_REVISION_CONFLICT": 409,
            "CAPABILITY_REVISION_CONFLICT": 409,
            "APPROVAL_CONFLICT": 409,
            "APPROVAL_ALREADY_USED": 409,
            "TOOL_NAME_COLLISION": 409,
            "APPROVAL_EXPIRED": 410,
            "APPROVAL_REVOKED": 410,
            "TOOL_DENIED": 403,
            "SCHEMA_INVALID": 422,
            "SCHEMA_REMOTE_REF": 422,
            "SCHEMA_TOO_LARGE": 422,
            "TOOL_ARGUMENTS_INVALID": 422,
            "TOOL_OUTPUT_INVALID": 422,
            "ARGUMENTS_INVALID": 422,
            "APPROVAL_DECISION_INVALID": 422,
            "SKILL_HASH_REQUIRED": 422,
            "SKILL_HASH_CONFLICT": 409,
            "SKILL_ROOT_INVALID": 422,
            "SECRET_STORE_UNAVAILABLE": 503,
            "TOOL_OUTCOME_UNKNOWN": 503,
            "TOOL_IS_ERROR": 502,
            "TOOL_CANCELLED": 499,
        }
        code = error.code if error.code in codes else "EXTENSION_UNAVAILABLE"
        return JSONResponse({"detail": {"code": code}}, status_code=codes.get(code, 503))

    @app.exception_handler(ResearchError)
    async def research_error(request: Request, error: ResearchError) -> JSONResponse:
        return JSONResponse({"detail": {"code": error.code}}, status_code=error.status)

    @app.exception_handler(WorkflowConflict)
    async def workflow_error(request: Request, error: WorkflowConflict) -> JSONResponse:
        status = 404 if error.code == "WORKFLOW_NOT_FOUND" else 409
        return JSONResponse({"detail": {"code": error.code}}, status_code=status)

    @app.exception_handler(ToolConstraintError)
    async def tool_constraint_error(request: Request, error: ToolConstraintError) -> JSONResponse:
        return JSONResponse({"detail": {"code": error.code}}, status_code=422)

    @app.exception_handler(DatasetImportError)
    async def matrix_error(request: Request, error: DatasetImportError) -> JSONResponse:
        return JSONResponse({"detail": {"code": error.code}}, status_code=error.status_code)

    @app.exception_handler(ValueError)
    async def workbench_error(request: Request, error: ValueError) -> JSONResponse:
        protected_prefixes = ("/api/v1/workbench/", "/api/v1/extensions/", "/api/v1/workflows/")
        protected_error_path = (
            request.url.path == "/api/v1/extensions"
            or request.url.path.startswith(protected_prefixes)
        )
        if not protected_error_path:
            raise error
        codes = {
            "TURN_BUSY": 409,
            "INSTRUCTIONS_REVISION_CONFLICT": 409,
            "TOOL_RESULTS_PENDING": 409,
            "HARNESS_COMPACTION_UNAVAILABLE": 409,
            "DELETE_ACTIVE_TURN": 409,
            "WORKBENCH_DELETED": 409,
            "KNOWLEDGE_TURN_MISMATCH": 403,
            "EVIDENCE_ASSET_UNAVAILABLE": 404,
            "REQUEST_ID_CONFLICT": 409,
            "INPUT_RESPONSE_CONFLICT": 409,
            "RESUME_REVISION_CONFLICT": 409,
            "TURN_NOT_RESUMABLE": 409,
            "OUTCOME_UNKNOWN": 409,
            "APPROVAL_REQUIRED": 409,
            "BACKGROUND_TASK_REQUIRES_RECONCILIATION": 409,
            "MODEL_REQUEST_BUDGET_EXCEEDED": 409,
            "TURN_BUDGET_EXCEEDED": 409,
            "NO_PROGRESS": 409,
            "TURN_QUEUE_FULL": 429,
            "TURN_SERVICE_UNAVAILABLE": 503,
            "CONTEXT_UNAVAILABLE": 503,
            "CONTEXT_BUDGET_EXCEEDED": 409,
            "CONTEXT_HISTORY_TOO_LARGE": 409,
            "COMPACTION_BUSY": 409,
            "COMPACTION_CAPACITY_UNKNOWN": 409,
            "COMPACTION_NOTHING_TO_COMPACT": 409,
            "COMPACTION_CONFLICT": 409,
            "COMPACTION_SOURCE_CHANGED": 409,
            "COMPACTION_CANNOT_REDUCE": 409,
            "COMPACTION_INPUT_TOO_LARGE": 409,
            "COMPACTION_FAILED": 502,
            "COMPACTION_OUTPUT_INVALID": 502,
            "COMPACTION_OUTPUT_TOO_LARGE": 502,
            "COMPACTION_OUTPUT_INCOMPLETE": 502,
            "COMPACTION_SOURCE_INVALID": 502,
            "CONTEXT_RECORD_NOT_FOUND": 404,
            "MODEL_NOT_CONFIGURED": 409,
            "TURN_NOT_FOUND": 404,
            "CONVERSATION_NOT_FOUND": 404,
            "PROJECT_NOT_FOUND": 404,
            "DATASET_NOT_FOUND": 404,
            "INVALID_CURSOR": 422,
            "INVALID_LIMIT": 422,
            "MESSAGE_REQUIRED": 422,
            "MESSAGE_TOO_LARGE": 422,
        }
        code = error.args[0] if error.args and isinstance(error.args[0], str) else "REQUEST_INVALID"
        code = code if code in codes else "REQUEST_INVALID"
        return JSONResponse({"detail": {"code": code}}, status_code=codes.get(code, 422))

    max_upload_bytes = _positive_override(
        overrides,
        "max_upload_bytes",
        10 * 1024 * 1024,
    )
    max_request_bytes = _positive_override(
        overrides,
        "max_request_bytes",
        2 * max_upload_bytes + 64 * 1024,
    )
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=max_request_bytes)
    app.add_middleware(
        LocalAccessMiddleware,
        allowed_hosts=configured_settings.effective_allowed_hosts,
        dev_origin=configured_settings.local_dev_origin,
        csrf_token=app.state.csrf_token,
        matrix_request_bytes=max_request_bytes,
        deploy_mode=configured_settings.deploy_mode,
        trust_proxy_headers=configured_settings.trust_proxy_headers,
    )
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(compute_router)
    app.include_router(control_center_router)
    app.include_router(aidd_router)
    app.include_router(model_router)
    app.include_router(workbench_router)
    app.include_router(workflow_router)
    app.include_router(research_router)
    app.include_router(step_artifact_router)
    app.include_router(matrix_router)
    app.include_router(matrix_router)
    app.include_router(geo_router)
    app.include_router(extension_router)
    app.include_router(knowledge_router)
    app.include_router(knowledge_assessment_router)
    app.include_router(knowledge_article_router)
    app.include_router(evidence_router)
    app.include_router(retrieval_router)
    app.include_router(wiki_router)

    @app.api_route(
        "/api",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    async def unknown_api_path() -> JSONResponse:
        return JSONResponse({"detail": {"code": "NOT_FOUND"}}, status_code=404)

    static_value = dict(overrides or {}).get("static_dir")
    project_root = Path(__file__).resolve().parents[3]
    static_dir = (
        Path(static_value)
        if isinstance(static_value, (str, Path))
        else project_root / "frontend" / "dist"
    )
    if static_dir.is_dir():
        app.mount("/", FrontendStaticFiles(directory=static_dir, html=True), name="frontend")
    else:

        @app.get("/{path:path}", include_in_schema=False)
        async def missing_frontend(path: str) -> HTMLResponse:
            return HTMLResponse(
                "<h1>Frontend build is missing</h1>"
                "<p>Run <code>npm run build</code> in frontend.</p>",
                status_code=503,
            )

    return app


def _positive_override(
    overrides: Mapping[str, object] | None,
    name: str,
    default: int,
) -> int:
    value = dict(overrides or {}).get(name, default)
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value
