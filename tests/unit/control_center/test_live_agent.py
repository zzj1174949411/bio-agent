import asyncio
import json
from unittest.mock import Mock
from uuid import uuid4

import httpx
import pytest
from langchain_openai import ChatOpenAI as RealChatOpenAI

from bioagent.control_center.live_agent import run_agent_question
from bioagent.control_center.live_evaluations import LiveRequest
from bioagent.control_center.usage import UsageStore
from bioagent.models.adapters import ModelAdapter
from bioagent.models.profiles import ModelProfile
from bioagent.models.usage import usage_scope


def test_actual_agent_payload_limits_proposals_and_usage(monkeypatch, tmp_path):
    async def exercise():
        captured = []
        dataset_id = str(uuid4())

        def transport(request):
            body = json.loads(request.content)
            captured.append(body)
            call = {
                "index": 0,
                "id": "call-fixture",
                "type": "function",
                "function": {
                    "name": "plan_analysis",
                    "arguments": json.dumps(
                        {"dataset_id": dataset_id, "goal": "Compare AD with Control"}
                    ),
                },
            }
            chunks = [
                {
                    "id": "fixture",
                    "object": "chat.completion.chunk",
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"role": "assistant", "tool_calls": [call]},
                            "finish_reason": None,
                        }
                    ],
                },
                {
                    "id": "fixture",
                    "object": "chat.completion.chunk",
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
                },
            ]
            data = (
                "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks)
                + "data: [DONE]\n\n"
            )
            return httpx.Response(200, headers={"Content-Type": "text/event-stream"}, content=data)

        def construct(**kwargs):
            return RealChatOpenAI(
                **kwargs,
                http_client=httpx.Client(transport=httpx.MockTransport(transport)),
                http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(transport)),
            )

        monkeypatch.setattr("bioagent.models.adapters.ChatOpenAI", construct)
        profile = ModelProfile(
            id=uuid4(),
            label="fixture",
            provider="deepseek",
            model="deepseek-v4-flash",
            base_url="https://api.deepseek.com",
            revision=1,
            thinking="disabled",
            structured_method="function_calling",
        )
        store = Mock()
        store.request_config.return_value = (profile, "synthetic-placeholder")
        request = LiveRequest(
            target="agent",
            model_profile_id=profile.id,
            expected_revision=1,
            dataset={},
            max_calls=1,
            input_max_bytes=32000,
            output_max_tokens=200,
        )
        row = {
            "question": "Plan AD vs Control",
            "dataset_ids": [dataset_id],
            "expected_action": "plan_analysis",
            "reference_claims": ["REFERENCE_MUST_NOT_SEND"],
        }
        with UsageStore(tmp_path / "usage.sqlite") as usage:
            evaluation_id = str(uuid4())
            with usage_scope("evaluation", evaluation_id=evaluation_id):
                result = await run_agent_question(
                    store, ModelAdapter(store, usage), request, profile.snapshot().model_dump(), row
                )
            assert result["automatic_passed"] is True
            assert '"executed": false' in result["answer"]
            assert len(captured) == 1 and captured[0]["max_tokens"] == 200
            assert "max_completion_tokens" not in captured[0]
            assert captured[0]["thinking"] == {"type": "disabled"}
            assert "REFERENCE_MUST_NOT_SEND" not in json.dumps(captured)
            entry = usage.query()["items"][0]
            assert entry["source"] == "evaluation" and entry["task_id"] == evaluation_id
            assert entry["total_tokens"] == 120
            # Oversize prompts are rejected before HTTP and before a billable usage entry.
            with (
                usage_scope("evaluation", evaluation_id=evaluation_id),
                pytest.raises(Exception, match="EVALUATION_INPUT_LIMIT"),
            ):
                await run_agent_question(
                    store,
                    ModelAdapter(store, usage),
                    request.model_copy(update={"input_max_bytes": 1024}),
                    profile.snapshot().model_dump(),
                    {**row, "question": "x" * 4000},
                )
            assert len(captured) == 1 and usage.query()["total"] == 1

    asyncio.run(exercise())


def test_ollama_wire_limits_and_usage(monkeypatch, tmp_path):
    from langchain_ollama import ChatOllama

    captured = []

    def transport(request):
        body = json.loads(request.content)
        captured.append(body)
        return httpx.Response(
            200,
            content=json.dumps(
                {
                    "model": "fixture",
                    "created_at": "2026-11-17T00:00:00Z",
                    "message": {"role": "assistant", "content": "hello"},
                    "done": True,
                    "prompt_eval_count": 30,
                    "eval_count": 5,
                }
            )
            + "\n",
        )

    def construct(**kwargs):
        kwargs["client_kwargs"]["transport"] = httpx.MockTransport(transport)
        return ChatOllama(**kwargs)

    monkeypatch.setattr("bioagent.models.adapters.ChatOllama", construct)
    profile = ModelProfile(
        id=uuid4(),
        label="fixture",
        provider="ollama",
        model="fixture",
        base_url="http://localhost:11434",
        revision=1,
        thinking="default",
        structured_method="function_calling",
    )
    store = Mock()
    store.request_config.return_value = (profile, None)
    request = LiveRequest(
        target="agent",
        model_profile_id=profile.id,
        expected_revision=1,
        dataset={},
        max_calls=1,
        output_max_tokens=200,
    )

    async def exercise():
        with UsageStore(tmp_path / "usage.sqlite") as usage:
            with usage_scope("evaluation", evaluation_id=str(uuid4())):
                result = await run_agent_question(
                    store,
                    ModelAdapter(store, usage),
                    request,
                    profile.snapshot().model_dump(),
                    {"question": "hello"},
                )
            assert result["answer"] == "hello"
            assert captured[0]["think"] is False
            assert captured[0]["options"]["num_predict"] == 200
            assert len(captured) == 1 and usage.query()["summary"]["total_tokens"] == 35

    asyncio.run(exercise())
