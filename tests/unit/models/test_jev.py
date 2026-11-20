import asyncio
import json

import httpx
import pytest
from pydantic import SecretStr


def request_result(response):
    from bioagent.models.jev import JevClient

    captured = []

    async def mock(request):
        captured.append(request)
        return response

    client = JevClient(httpx.MockTransport(mock))
    result = asyncio.run(client.evaluate(
        "jev-1.14.0", SecretStr("fixture-secret"), {"user_message": "比较论文方法"},
    ))
    return result, captured


def reply():
    return {
        "model": "jev-1.14.0",
        "answers": {
            "needs_literature": {"type": "noul", "noul": 0.99},
            "needs_personal_memory": {"type": "noul", "noul": 0},
            "requests_execution": {"type": "noul", "noul": 1},
        },
        "usage": {"input_tokens": 53, "output_tokens": 8},
    }


def test_system_one_contract_and_usage():
    result, (request,) = request_result(httpx.Response(200, json=reply()))
    assert request.method == "POST"
    assert str(request.url) == "https://api.typesafe.ai/v1/systemone"
    assert request.headers["authorization"] == "Bearer fixture-secret"
    payload = json.loads(request.content)
    assert set(payload) == {"model", "state", "questions"}
    assert payload["state"] == {"user_message": "比较论文方法"}
    assert set(payload["questions"]) == set(reply()["answers"])
    assert all(question["type"] == "noul" for question in payload["questions"].values())
    assert result.model == reply()["model"]
    assert result.probabilities.needs_literature == 0.99
    assert result.usage == reply()["usage"]


@pytest.mark.parametrize("bad", [True, False, "0.9", None, 1.1, -0.1, float("nan"), float("inf")])
def test_invalid_probabilities_are_failures_with_observed_usage(bad):
    from bioagent.models.jev import JevError

    payload = reply()
    payload["answers"]["needs_literature"]["noul"] = bad
    with pytest.raises(JevError, match="JEV_INVALID_RESPONSE") as caught:
        request_result(httpx.Response(200, content=json.dumps(payload)))
    assert caught.value.usage == payload["usage"]


@pytest.mark.parametrize("field", ["missing", "extra", "model", "bad_type", "bad_usage"])
def test_rejects_an_invalid_system_one_contract(field):
    from bioagent.models.jev import JevError

    payload = reply()
    if field == "missing":
        payload["answers"].pop("needs_literature")
    if field == "extra":
        payload["answers"]["user_intent"] = {"type": "noul", "noul": 1}
    if field == "model":
        payload["model"] = "jev-latest"
    if field == "bad_type":
        payload["answers"]["needs_literature"]["type"] = "score"
    if field == "bad_usage":
        payload["usage"]["input_tokens"] = True
    with pytest.raises(JevError, match="JEV_INVALID_RESPONSE"):
        request_result(httpx.Response(200, json=payload))


@pytest.mark.parametrize(("status", "code"), [
    (401, "JEV_AUTH"), (403, "JEV_AUTH"), (429, "JEV_RATE_LIMIT"),
    (529, "JEV_UNAVAILABLE"), (422, "JEV_REQUEST_REJECTED"),
])
def test_failures_are_classified_without_echoing_or_retrying(status, code):
    from bioagent.models.jev import JevError

    with pytest.raises(JevError, match=f"^{code}$"):
        request_result(httpx.Response(status, text="synthetic sensitive provider error"))


def test_duplicate_keys_and_overlarge_responses_are_rejected():
    from bioagent.models.jev import JevError

    duplicate = json.dumps(reply()).replace('"noul": 0.99', '"noul": 0.99, "noul": 0.0')
    for content in (duplicate, "x" * 16_385):
        with pytest.raises(JevError, match="JEV_INVALID_RESPONSE"):
            request_result(httpx.Response(200, content=content))


def test_total_timeout_cancels_the_single_request(monkeypatch):
    import bioagent.models.jev as jev

    monkeypatch.setattr(jev, "REQUEST_SECONDS", 0.02)
    attempts = []

    async def stalled(request):
        attempts.append(request)
        await asyncio.Event().wait()

    adapter = jev.JevClient(httpx.MockTransport(stalled))
    with pytest.raises(jev.JevError, match="JEV_TIMEOUT"):
        asyncio.run(adapter.evaluate("jev-1.14.0", SecretStr("fixture"), {}))
    assert len(attempts) == 1
