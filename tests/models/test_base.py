from dataclasses import FrozenInstanceError

import pytest

from understudy.config import ModelSettings
from understudy.models.base import ModelClient, ModelResponse, estimate_cost

GEMINI_SETTINGS = ModelSettings(
    provider="gemini",
    model_id="gemini-3.1-flash-lite",
    input_usd_per_million=0.25,
    output_usd_per_million=1.50,
)
LOCAL_SETTINGS = ModelSettings(provider="openai_compat", model_id="qwen3.5:2b-q4_K_M")


class FakeClient:
    """A stand-in model: it matches ModelClient without inheriting from it."""

    name = "fake"

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        return ModelResponse(
            text=user_prompt.upper(),
            input_tokens=10,
            output_tokens=5,
            latency_ms=1,
            cost_usd=0.0,
        )


def ask(client: ModelClient, question: str) -> str:
    return client.complete("You are terse.", question).text


def test_local_model_costs_nothing() -> None:
    assert estimate_cost(LOCAL_SETTINGS, input_tokens=5000, output_tokens=2000) == 0.0


def test_typical_gemini_call_cost() -> None:
    # 1,000 tokens in at $0.25/M plus 400 out at $1.50/M
    cost = estimate_cost(GEMINI_SETTINGS, input_tokens=1000, output_tokens=400)
    assert cost == pytest.approx(0.00085)


def test_one_million_tokens_costs_the_listed_price() -> None:
    cost = estimate_cost(GEMINI_SETTINGS, input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost == pytest.approx(1.75)


def test_response_cannot_be_changed() -> None:
    response = FakeClient().complete("system", "hi")
    with pytest.raises(FrozenInstanceError):
        response.text = "edited"  # type: ignore[misc]


def test_any_matching_class_works_as_a_client() -> None:
    assert ask(FakeClient(), "hello") == "HELLO"
