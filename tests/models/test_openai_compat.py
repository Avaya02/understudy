import asyncio
import json

import httpx
import pytest

from understudy.config import ModelSettings
from understudy.models.base import ModelError
from understudy.models.openai_compat import OpenAICompatClient

SETTINGS = ModelSettings(
    provider="openai_compat", model_id="qwen-test", base_url="http://localhost:11434/v1"
)
GOOD_BODY = {
    "choices": [{"message": {"role": "assistant", "content": '{"invoice_number": "A1"}'}}],
    "usage": {"prompt_tokens": 120, "completion_tokens": 30},
}


def make_client(transport: httpx.MockTransport) -> OpenAICompatClient:
    return OpenAICompatClient("qwen-test", SETTINGS, httpx.Client(transport=transport))


def reply_with(status_code: int, body: object) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json=body)

    return httpx.MockTransport(handler)


def test_sends_prompts_model_and_thinking_off() -> None:
    sent_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_requests.append(request)
        return httpx.Response(200, json=GOOD_BODY)

    make_client(httpx.MockTransport(handler)).complete("system text", "user text")

    request = sent_requests[0]
    payload = json.loads(request.content)
    assert str(request.url) == "http://localhost:11434/v1/chat/completions"
    assert payload["model"] == "qwen-test"
    assert payload["messages"][0] == {"role": "system", "content": "system text"}
    assert payload["messages"][1] == {"role": "user", "content": "user text"}
    assert payload["reasoning_effort"] == "none"
    assert payload["temperature"] == 0
    assert payload["presence_penalty"] == 0


def test_returns_text_tokens_and_zero_cost_for_local_model() -> None:
    response = make_client(reply_with(200, GOOD_BODY)).complete("s", "u")

    assert response.text == '{"invoice_number": "A1"}'
    assert response.input_tokens == 120
    assert response.output_tokens == 30
    assert response.cost_usd == 0.0
    assert response.latency_ms >= 0


def test_reads_which_model_answered() -> None:
    body = {**GOOD_BODY, "model": "understudy-student"}

    response = make_client(reply_with(200, body)).complete("s", "u")

    assert response.answered_by == "understudy-student"


def test_uses_the_cost_the_router_reports() -> None:
    # Through the router, the big model may have answered, so the local price of 0 is wrong.
    body = {**GOOD_BODY, "model": "gemini", "understudy": {"cost_usd": 0.0012}}

    response = make_client(reply_with(200, body)).complete("s", "u")

    assert response.cost_usd == 0.0012
    assert response.answered_by == "gemini"


def test_reads_the_cost_of_a_call_the_router_passed_on() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=GOOD_BODY, headers={"x-understudy-cost-usd": "0.002"})

    response = make_client(httpx.MockTransport(handler)).complete("system", "user")
    assert response.cost_usd == 0.002


def test_server_error_raises_model_error() -> None:
    client = make_client(reply_with(500, {"error": "boom"}))

    with pytest.raises(ModelError, match="failed"):
        client.complete("s", "u")


def test_server_not_running_raises_model_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    client = make_client(httpx.MockTransport(handler))

    with pytest.raises(ModelError, match="Is the server running"):
        client.complete("s", "u")


def test_empty_answer_raises_model_error() -> None:
    body = {"choices": [{"message": {"content": ""}}], "usage": GOOD_BODY["usage"]}
    client = make_client(reply_with(200, body))

    with pytest.raises(ModelError, match="no text"):
        client.complete("s", "u")


def test_missing_usage_raises_model_error() -> None:
    body = {"choices": GOOD_BODY["choices"]}
    client = make_client(reply_with(200, body))

    with pytest.raises(ModelError, match="Unexpected response shape"):
        client.complete("s", "u")


def test_missing_base_url_raises_model_error() -> None:
    settings = ModelSettings(provider="openai_compat", model_id="qwen-test")

    with pytest.raises(ModelError, match="needs a base_url"):
        OpenAICompatClient("qwen-test", settings)


def test_waits_as_long_as_the_settings_say() -> None:
    settings = SETTINGS.model_copy(update={"timeout_seconds": 300.0})

    client = OpenAICompatClient("qwen-test", settings)

    assert client.http_client.timeout.read == 300.0


def make_async_client(transport: httpx.MockTransport) -> OpenAICompatClient:
    return OpenAICompatClient(
        "qwen-test", SETTINGS, async_http_client=httpx.AsyncClient(transport=transport)
    )


def test_async_call_returns_text_and_tokens() -> None:
    client = make_async_client(reply_with(200, GOOD_BODY))

    response = asyncio.run(client.acomplete("system", "user"))

    assert response.text == '{"invoice_number": "A1"}'
    assert response.input_tokens == 120


def test_async_server_error_raises_model_error() -> None:
    client = make_async_client(reply_with(500, {"error": "boom"}))

    with pytest.raises(ModelError, match="Is the server running"):
        asyncio.run(client.acomplete("system", "user"))


async def collect(client: OpenAICompatClient) -> list[str]:
    return [piece async for piece in client.astream("s", "u")]


def stream_of(status_code: int, text: str) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status_code, text=text))


def test_streaming_yields_only_the_written_pieces() -> None:
    lines = [
        'data: {"choices": [{"delta": {"role": "assistant"}}]}',
        'data: {"choices": [{"delta": {"content": "{\\"a\\""}}]}',
        'data: {"choices": [{"delta": {"content": ": 1}"}}]}',
        'data: {"choices": [], "usage": {"prompt_tokens": 1}}',
        "data: [DONE]",
    ]
    client = make_async_client(stream_of(200, "\n\n".join(lines)))
    assert asyncio.run(collect(client)) == ['{"a"', ": 1}"]


def test_a_refused_stream_raises_a_model_error() -> None:
    client = make_async_client(stream_of(500, "broken"))
    with pytest.raises(ModelError):
        asyncio.run(collect(client))
