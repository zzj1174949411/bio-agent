import asyncio
from uuid import uuid4

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_core.outputs import ChatGeneration, LLMResult

from bioagent.control_center.usage import UsageStore
from bioagent.models.usage import UsageCallback, usage_scope


def test_adapter_requests_final_stream_usage_and_observes_actual_model_lifecycle(tmp_path):
    from unittest.mock import Mock, patch

    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.outputs import ChatGenerationChunk, ChatResult

    from bioagent.models.adapters import ModelAdapter
    from bioagent.models.profiles import ModelProfile

    class FakeModel(BaseChatModel):
        @property
        def _llm_type(self):
            return "offline-fixture"

        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            "ok",
                            usage_metadata={
                                "input_tokens": 7,
                                "output_tokens": 3,
                                "total_tokens": 10,
                            },
                        )
                    )
                ]
            )

        def _stream(self, messages, stop=None, run_manager=None, **kwargs):
            yield ChatGenerationChunk(message=AIMessageChunk("a"))
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    "b", usage_metadata={"input_tokens": 7, "output_tokens": 2, "total_tokens": 9}
                )
            )

    with UsageStore(tmp_path / "actual.sqlite") as ledger:
        profile = ModelProfile(
            id=uuid4(),
            label="fixture",
            provider="deepseek",
            model="m",
            base_url="https://test.invalid",
            revision=1,
            structured_method="function_calling",
            thinking="default",
        )
        profiles = Mock()
        profiles.request_config.return_value = (profile, "synthetic-placeholder")
        with patch("bioagent.models.adapters.ChatOpenAI", return_value=FakeModel()) as constructor:
            model, _ = ModelAdapter(profiles, ledger).prepare(profile.id)
        assert constructor.call_args.kwargs["stream_usage"] is True
        model.invoke("fixture")

        async def stream():
            from bioagent.models.usage import tracked_stream

            async for _ in tracked_stream(model.astream("fixture"), source="agent_chat"):
                pass

        asyncio.run(stream())
        assert ledger.query()["summary"]["total_tokens"] == 19
        assert ledger.query()["total"] == 2


def test_callback_retains_no_content_and_context_does_not_leak(tmp_path):
    with UsageStore(tmp_path / "usage.sqlite") as store:
        snapshot = dict(
            profile_id=str(uuid4()),
            provider="ollama",
            model="test",
            base_url="http://localhost",
            revision=1,
        )
        handler = UsageCallback(store, snapshot)
        first, second, project, task = uuid4(), uuid4(), uuid4(), uuid4()
        with usage_scope("rag_ask", project_id=str(project), task_id=str(task)):
            handler.on_chat_model_start({}, [[HumanMessage("private question")]], run_id=first)
            handler.on_llm_end(
                LLMResult(
                    generations=[
                        [
                            ChatGeneration(
                                message=AIMessage(
                                    "private answer",
                                    usage_metadata={
                                        "input_tokens": 10,
                                        "output_tokens": 2,
                                        "total_tokens": 12,
                                    },
                                )
                            )
                        ]
                    ]
                ),
                run_id=first,
            )
        handler.on_chat_model_start({}, [[]], run_id=second)
        handler.on_llm_error(RuntimeError("private-key"), run_id=second)
        rows = store.query()["items"]
        assert rows[0]["source"] == "agent_chat" and rows[0]["project_id"] is None
        assert rows[1]["source"] == "rag_ask" and rows[1]["task_id"] == str(task)
        assert all(
            text not in str(rows) for text in ("private question", "private answer", "private-key")
        )


def test_callback_stream_result_counts_once_and_cancel_is_unknown(tmp_path):
    with UsageStore(tmp_path / "u.sqlite") as store:
        handler = UsageCallback(
            store,
            dict(
                profile_id=str(uuid4()),
                provider="ollama",
                model="m",
                base_url="http://localhost",
                revision=1,
            ),
        )
        identity = uuid4()
        handler.on_chat_model_start({}, [[]], run_id=identity)
        message = AIMessageChunk("a") + AIMessageChunk(
            "b", usage_metadata={"input_tokens": 3, "output_tokens": 2, "total_tokens": 5}
        )
        result = LLMResult(generations=[[ChatGeneration(message=message)]])
        handler.on_llm_end(result, run_id=identity)
        handler.on_llm_end(result, run_id=identity)
        cancelled = uuid4()
        handler.on_chat_model_start({}, [[]], run_id=cancelled)
        handler.on_llm_error(asyncio.CancelledError(), run_id=cancelled)
        page = store.query()
        assert page["total"] == 2 and page["summary"]["total_tokens"] == 5
        assert page["items"][0]["status"] == "CANCELLED"
