"""The interface every model client follows, plus shared helpers."""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

from understudy.config import ModelSettings

TOKENS_PER_MILLION = 1_000_000
# How the router tells a caller what a passed-on call cost, since the reply itself is unchanged.
COST_HEADER = "x-understudy-cost-usd"


class ModelError(Exception):
    """Raised when a model call fails or returns something unusable."""


@dataclass(frozen=True)
class ModelResponse:
    """One reply from a model, with the numbers a trace needs."""

    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_usd: float
    # The model the server says answered. Through the router: the student or the big model.
    answered_by: str = ""


class ModelClient(Protocol):
    """Anything with a name and a complete() method counts as a model client."""

    name: str

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """Send one prompt and return the model's reply."""
        ...


class AsyncModelClient(Protocol):
    """A client the router can await: anything with a name and an acomplete() method."""

    name: str

    async def acomplete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """Send one prompt without blocking and return the model's reply."""
        ...


class StreamingModelClient(AsyncModelClient, Protocol):
    """A client that can also hand over its reply while it is still being written."""

    def astream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        """Yield the reply piece by piece."""
        ...


def estimate_cost(settings: ModelSettings, input_tokens: int, output_tokens: int) -> float:
    """Return the USD cost of one call, from the per-million-token prices in config."""
    input_cost = input_tokens * settings.input_usd_per_million / TOKENS_PER_MILLION
    output_cost = output_tokens * settings.output_usd_per_million / TOKENS_PER_MILLION
    return input_cost + output_cost
