import asyncio
import json

import httpx
import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI

from bioagent.models.adapters import DeepSeekProtocolChat, ensure_harness_protocol
from bioagent.workbench.harness.budget import output_options
from bioagent.workbench.models import TurnModelSnapshot


def test_native_options_honor_frozen_deepseek_thinking_mode():
    snapshot = TurnModelSnapshot(provider="deepseek", model="fixture",
        base_url="https://fixture.invalid/v1", revision=1,
        structured_method="function_calling", thinking="default")
    enabled = output_options(snapshot, 100, native=True)
    assert enabled["extra_body"]["thinking"]["type"] == "enabled"
    assert enabled["extra_body"]["max_tokens"] == 100
    disabled = output_options(snapshot.model_copy(update={"thinking": "disabled"}),
                              100, native=True)
    assert disabled["extra_body"]["thinking"]["type"] == "disabled"


@pytest.mark.parametrize("thinking", ["default", "disabled"])
def test_deepseek_real_sdk_payload_retains_protocol_state_and_output_limit(thinking):
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        chunks = [
            {"id": "fixture", "object": "chat.completion.chunk", "model": "fixture",
             "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            for delta, finish in [
                ({"role": "assistant", "reasoning_content": "opaque-state"}, None),
                ({"content": "done"}, "stop"),
            ]
        ]
        body = "".join("data: " + json.dumps(chunk) + "\n\n" for chunk in chunks)
        return httpx.Response(200, text=body + "data: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            model = DeepSeekProtocolChat(model="fixture", api_key="fixture-value",
                base_url="https://fixture.invalid/v1", http_async_client=http, max_retries=0)
            messages = [HumanMessage(content="goal"), AIMessage(content="", tool_calls=[{
                "id": "a", "name": "lookup", "args": {}, "type": "tool_call"}],
                additional_kwargs={"reasoning_content": "prior-state"}),
                ToolMessage(content="evidence", tool_call_id="a")]
            snapshot = TurnModelSnapshot(provider="deepseek", model="fixture",
                base_url="https://fixture.invalid/v1", revision=1,
                structured_method="function_calling", thinking=thinking)
            return [chunk async for chunk in model.astream(
                messages, **output_options(snapshot, 100, native=True))]

    chunks = asyncio.run(run())
    assert requests[0]["messages"][1]["reasoning_content"] == "prior-state"
    assert requests[0]["messages"][2]["tool_call_id"] == "a"
    assert requests[0]["max_tokens"] == 100
    assert "max_completion_tokens" not in requests[0]
    assert requests[0]["thinking"]["type"] == (
        "enabled" if thinking == "default" else "disabled")
    assert any(chunk.additional_kwargs.get("reasoning_content") == "opaque-state"
               for chunk in chunks)


@pytest.mark.parametrize("provider", ["openai_compatible", "ollama"])
def test_other_providers_send_native_assistant_and_tool_messages(provider):
    requests = []

    def handle(request):
        requests.append(json.loads(request.content))
        if provider == "ollama":
            return httpx.Response(200, json={"model": "fixture", "done": True,
                "done_reason": "stop", "message": {"role": "assistant", "content": "done"}})
        chunk = {"id": "fixture", "object": "chat.completion.chunk", "model": "fixture",
            "choices": [{"index": 0, "delta": {"role": "assistant", "content": "done"},
                         "finish_reason": "stop"}]}
        return httpx.Response(200, text="data: " + json.dumps(chunk) + "\n\ndata: [DONE]\n\n",
                              headers={"content-type": "text/event-stream"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            model = ChatOllama(model="fixture", base_url="http://fixture.invalid",
                async_client_kwargs={"transport": httpx.MockTransport(handle)}) if (
                    provider == "ollama") else ChatOpenAI(model="fixture", api_key="fixture-value",
                    base_url="https://fixture.invalid/v1", http_async_client=http, max_retries=0)
            messages = [HumanMessage(content="goal"), AIMessage(content="", tool_calls=[{
                "id": "a", "name": "lookup", "args": {}, "type": "tool_call"}]),
                ToolMessage(content="evidence", tool_call_id="a")]
            return [chunk async for chunk in model.astream(messages)]

    chunks = asyncio.run(run())
    assert chunks
    if provider == "ollama":
        # Installed Ollama SDK drops IDs. Never advertise this as lossless support.
        assert "id" not in requests[0]["messages"][1]["tool_calls"][0]
        assert "tool_call_id" not in requests[0]["messages"][2]
        with pytest.raises(ValueError, match="HARNESS_PROTOCOL_UNSUPPORTED"):
            ensure_harness_protocol(provider, has_tools=True)
    else:
        ensure_harness_protocol(provider, has_tools=True)
        assert requests[0]["messages"][1]["tool_calls"][0]["id"] == "a"
        assert requests[0]["messages"][2]["tool_call_id"] == "a"
