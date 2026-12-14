import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors

from understudy.config import ModelSettings
from understudy.models.base import ModelError
from understudy.models.gemini import GeminiClient

SETTINGS = ModelSettings(
    provider="gemini",
    model_id="gemini-test",
    input_usd_per_million=0.25,
    output_usd_per_million=1.50,
)


class FakeModels:
    def __init__(self, response: object = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def generate_content(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


def make_response(text: str, thoughts: int | None = None) -> SimpleNamespace:
    usage = SimpleNamespace(
        prompt_token_count=1000, candidates_token_count=400, thoughts_token_count=thoughts
    )
    return SimpleNamespace(text=text, usage_metadata=usage)


def make_client(fake_models: FakeModels) -> GeminiClient:
    return GeminiClient("gemini", SETTINGS, "fake-key", SimpleNamespace(models=fake_models))


def test_returns_text_tokens_and_cost() -> None:
    fake_models = FakeModels(make_response('{"a": 1}'))

    response = make_client(fake_models).complete("system text", "user text")

    assert response.text == '{"a": 1}'
    assert response.input_tokens == 1000
    assert response.output_tokens == 400
    assert response.cost_usd == pytest.approx(0.00085)


def test_sends_system_prompt_model_and_minimal_thinking() -> None:
    fake_models = FakeModels(make_response("{}"))

    make_client(fake_models).complete("system text", "user text")

    call = fake_models.calls[0]
    assert call["model"] == "gemini-test"
    assert call["contents"] == "user text"
    assert call["config"].system_instruction == "system text"
    assert call["config"].thinking_config.thinking_level.value == "MINIMAL"


def test_thinking_tokens_count_as_output() -> None:
    fake_models = FakeModels(make_response("{}", thoughts=100))

    response = make_client(fake_models).complete("s", "u")

    assert response.output_tokens == 500


def test_api_error_raises_model_error() -> None:
    error = errors.APIError(429, {"error": {"message": "quota exceeded"}})
    client = make_client(FakeModels(error=error))

    with pytest.raises(ModelError, match="failed"):
        client.complete("s", "u")


def test_empty_text_raises_model_error() -> None:
    client = make_client(FakeModels(make_response("")))

    with pytest.raises(ModelError, match="no text"):
        client.complete("s", "u")


class FakeAsyncModels:
    def __init__(self, response: object) -> None:
        self.response = response

    async def generate_content(self, **kwargs: object) -> object:
        return self.response


def test_async_call_returns_the_same_response_shape() -> None:
    sdk = SimpleNamespace(aio=SimpleNamespace(models=FakeAsyncModels(make_response('{"a": 1}'))))
    client = GeminiClient("gemini", SETTINGS, "fake-key", sdk)

    response = asyncio.run(client.acomplete("system text", "user text"))

    assert response.text == '{"a": 1}'
    assert response.cost_usd == pytest.approx(0.00085)
