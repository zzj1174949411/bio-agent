from uuid import NAMESPACE_URL, uuid5

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

from bioagent.config import Settings
from bioagent.control_center.usage import UsageStore
from bioagent.models.adapters import deepseek_body
from bioagent.models.usage import UsageCallback


def create_chat_model(settings: Settings, *, usage: UsageStore | None = None) -> BaseChatModel:
    """Create the configured chat model without exposing provider credentials."""
    if settings.llm_provider == "deepseek":
        if (
            settings.deepseek_api_key is None
            or not settings.deepseek_api_key.get_secret_value().strip()
        ):
            raise ValueError("DeepSeek API key is required")
        model: BaseChatModel = ChatOpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            timeout=60,
            max_retries=2,
            # The planner forces one schema tool; DeepSeek thinking mode does
            # not support forced tool_choice. Keep schema validation local.
            extra_body=deepseek_body(),
        )
    else:
        model = ChatOllama(base_url=settings.ollama_base_url, model=settings.ollama_model)
    if usage is not None:
        provider = settings.llm_provider
        model.callbacks = [
            UsageCallback(
                usage,
                {
                    "profile_id": str(uuid5(NAMESPACE_URL, f"bioagent:environment:{provider}")),
                    "provider": provider,
                    "revision": 1,
                    "model": settings.deepseek_model
                    if provider == "deepseek"
                    else settings.ollama_model,
                    "base_url": (
                        settings.deepseek_base_url
                        if provider == "deepseek"
                        else settings.ollama_base_url
                    ),
                },
                default_source="agent_planner",
                sdk_max_retries=2 if provider == "deepseek" else 0,
            )
        ]
    return model
