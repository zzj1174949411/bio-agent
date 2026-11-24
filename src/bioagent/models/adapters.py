"""Provider differences and an explicit, bounded, non-user-data probe."""

import asyncio
from typing import Any, Literal, TypedDict
from uuid import UUID

import httpx
from langchain_core.language_models import LanguageModelInput
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.outputs import ChatGenerationChunk
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from ollama import ResponseError
from openai import APIConnectionError, APIStatusError, APITimeoutError
from pydantic import BaseModel, ConfigDict, ValidationError

from bioagent.control_center.usage import UsageStore
from bioagent.models.call_budget import BudgetCallback
from bioagent.models.diagnostics import ModelDiagnostic, diagnose
from bioagent.models.profiles import ModelError, ModelSnapshot
from bioagent.models.store import ModelProfileStore
from bioagent.models.usage import UsageCallback, usage_scope


def deepseek_body() -> dict[str, object]:
    return {"thinking": {"type": "disabled"}}


def structured_options(provider: str, method: str) -> dict[str, object]:
    if provider == "deepseek":
        return {"method": "function_calling", "extra_body": deepseek_body()}
    if provider == "ollama":
        return {"method": "function_calling"}
    return {"method": method}


def ensure_harness_protocol(provider: str, *, has_tools: bool) -> None:
    # The installed Ollama SDK's Message/ToolCall models discard call IDs.
    # Text-only requests and the legacy engine remain available.
    if has_tools and provider not in {"deepseek", "openai_compatible"}:
        raise ModelError("HARNESS_PROTOCOL_UNSUPPORTED")


class ProbeOK(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    ok: Literal[True]


class ProbeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    ok: bool
    code: str
    capabilities: tuple[str, ...] = ()
    diagnostic: ModelDiagnostic | None = None


def error_code(error: Exception) -> str:
    if isinstance(error, ValueError) and str(error) in {
        "MODEL_REQUEST_BUDGET_EXCEEDED", "TURN_BUDGET_EXCEEDED", "NO_PROGRESS",
        "HARNESS_TURN_NOT_RUNNING",
    }:
        return str(error)
    if type(error) is ValueError and error.args in (
        ("MODEL_ACTION_INVALID",),
        ("MODEL_OUTPUT_INVALID",),
        ("TOOL_NOT_AVAILABLE",),
    ):
        return str(error.args[0])
    if isinstance(error, ModelError):
        return (
            error.code
            if error.code in {"MODEL_NOT_CONFIGURED", "SECRET_STORE_UNAVAILABLE"}
            else "MODEL_INTERNAL_ERROR"
        )
    if isinstance(error, (TimeoutError, httpx.TimeoutException, APITimeoutError)):
        return "MODEL_TIMEOUT"
    if isinstance(error, (httpx.NetworkError, APIConnectionError, ConnectionError)):
        return "MODEL_CONNECTION_FAILED"
    if isinstance(error, ValidationError):
        return "MODEL_OUTPUT_INVALID"
    if isinstance(error, NotImplementedError):
        return "MODEL_PROTOCOL_UNSUPPORTED"
    if isinstance(error, (APIStatusError, ResponseError, httpx.HTTPStatusError)):
        status = (
            error.response.status_code
            if isinstance(error, httpx.HTTPStatusError)
            else error.status_code
        )
        return {
            401: "MODEL_AUTH_FAILED",
            403: "MODEL_AUTH_FAILED",
            402: "MODEL_PAYMENT_REQUIRED",
            404: "MODEL_NOT_FOUND",
            429: "MODEL_RATE_LIMITED",
            400: "MODEL_PROTOCOL_UNSUPPORTED",
            422: "MODEL_PROTOCOL_UNSUPPORTED",
        }.get(status, "MODEL_SERVER_ERROR" if 500 <= status <= 599 else "MODEL_HTTP_ERROR")
    return "MODEL_INTERNAL_ERROR"


class _OpenAIOptions(TypedDict, total=False):
    extra_body: dict[str, object]


class DeepSeekProtocolChat(ChatOpenAI):
    """Preserve DeepSeek's documented continuation field across ChatOpenAI conversion.

    These two adapter seams are pinned by local wire-level regression tests.
    No provider state is copied into public text or usage logs.
    """

    def _get_request_payload(
        self, input_: LanguageModelInput, *, stop: list[str] | None = None, **kwargs: Any,
    ) -> dict[str, Any]:
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        for original, wire in zip(self._convert_input(input_).to_messages(),
                                  payload.get("messages", []), strict=True):
            if original.type == "ai" and "reasoning_content" in original.additional_kwargs:
                wire["reasoning_content"] = original.additional_kwargs["reasoning_content"]
        if "max_completion_tokens" in payload:
            payload["max_tokens"] = payload.pop("max_completion_tokens")
        return payload

    def _convert_chunk_to_generation_chunk(
        self, chunk: dict[str, Any], default_chunk_class: type,
        base_generation_info: dict[str, Any] | None,
    ) -> ChatGenerationChunk | None:
        result = super()._convert_chunk_to_generation_chunk(
            chunk, default_chunk_class, base_generation_info,
        )
        choices = chunk.get("choices", [])
        if result is not None and choices:
            state = (choices[0].get("delta") or {}).get("reasoning_content")
            if state is not None:
                result.message.additional_kwargs["reasoning_content"] = state
        return result


class ModelAdapter:
    def __init__(self, store: ModelProfileStore, usage: UsageStore | None = None) -> None:
        self._store = store
        self._usage = usage

    def create(
        self, identity: UUID, fixed: ModelSnapshot | None = None
    ) -> tuple[BaseChatModel, str]:
        model, snapshot = self.prepare(identity, fixed)
        options = structured_options(snapshot.provider, snapshot.structured_method)
        return model, str(options["method"])

    def prepare(
        self, identity: UUID, fixed: ModelSnapshot | None = None, *, protocol: bool = False,
    ) -> tuple[BaseChatModel, ModelSnapshot]:
        current, secret = self._store.request_config(identity, fixed)
        profile = fixed or current.snapshot()
        if profile.provider == "ollama":
            model: BaseChatModel = ChatOllama(
                base_url=profile.base_url, model=profile.model, client_kwargs={"timeout": 60}
            )
        else:
            extra: _OpenAIOptions = (
                {"extra_body": deepseek_body()} if profile.provider == "deepseek" else {}
            )
            cls = (
                DeepSeekProtocolChat if profile.provider == "deepseek" and protocol else ChatOpenAI
            )
            model = cls(
                api_key=secret,
                base_url=profile.base_url,
                model=profile.model,
                timeout=60,
                max_retries=0,
                stream_usage=True,
                **extra,
            )
        model.callbacks = [BudgetCallback()]
        if self._usage is not None:
            model.callbacks += [
                UsageCallback(
                    self._usage, {**profile.model_dump(mode="json"), "profile_id": str(identity)}
                )
            ]
        return model, profile

    async def probe(self, identity: UUID) -> ProbeResult:
        try:
            async with asyncio.timeout(60):
                # Keyring/client construction is synchronous and never holds up the event loop.
                model, method = await asyncio.to_thread(self.create, identity)
                structured = model.with_structured_output(ProbeOK, method=method)
                with usage_scope("probe"):
                    output = await structured.ainvoke(
                        'Return exactly the structured object {"ok":true}.'
                    )
                if isinstance(output, BaseModel):
                    output = output.model_dump()
                ProbeOK.model_validate(output)
            return ProbeResult(ok=True, code="OK", capabilities=("structured_output",))
        except Exception as error:
            return ProbeResult(
                ok=False, code=error_code(error), diagnostic=diagnose(error, "probe")
            )
