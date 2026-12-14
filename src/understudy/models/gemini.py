"""Client for Gemini, the big model used as the baseline and the fallback."""

import time
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from understudy.config import ModelSettings
from understudy.models.base import ModelError, ModelResponse, estimate_cost

# The free tier answers "too many requests" under load; the SDK waits and retries.
RETRY_OPTIONS = types.HttpRetryOptions(attempts=5, initial_delay=2.0, max_delay=60.0)


class GeminiClient:
    """Sends prompts to Gemini with thinking at its lowest level, and tracks cost."""

    def __init__(
        self, name: str, settings: ModelSettings, api_key: str, sdk_client: Any = None
    ) -> None:
        self.name = name
        self.settings = settings
        # Tests pass in a fake SDK client, so no key or network is needed.
        self.sdk_client = sdk_client or genai.Client(
            api_key=api_key, http_options=types.HttpOptions(retry_options=RETRY_OPTIONS)
        )

    def build_config(self, system_prompt: str) -> types.GenerateContentConfig:
        """JSON output at temperature 0, with the least thinking the model allows."""
        # Gemini 3.1 Flash-Lite cannot switch thinking fully off; minimal is the lowest level.
        return types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0,
            response_mime_type="application/json",
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
        )

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """Send one prompt and return the model's reply."""
        started = time.perf_counter()
        try:
            response = self.sdk_client.models.generate_content(
                model=self.settings.model_id,
                contents=user_prompt,
                config=self.build_config(system_prompt),
            )
        except (errors.APIError, httpx.HTTPError) as error:
            raise ModelError(f"Call to {self.name} failed: {error}") from error
        return self.to_response(response, started)

    async def acomplete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """The same call as complete(), without blocking other requests. Used by the router."""
        started = time.perf_counter()
        try:
            response = await self.sdk_client.aio.models.generate_content(
                model=self.settings.model_id,
                contents=user_prompt,
                config=self.build_config(system_prompt),
            )
        except (errors.APIError, httpx.HTTPError) as error:
            raise ModelError(f"Call to {self.name} failed: {error}") from error
        return self.to_response(response, started)

    def to_response(self, response: Any, started: float) -> ModelResponse:
        """Turn the SDK's reply into a ModelResponse with tokens and cost."""
        latency_ms = round((time.perf_counter() - started) * 1000)
        if not response.text:
            raise ModelError(f"{self.name} returned no text.")
        usage = response.usage_metadata
        input_tokens = usage.prompt_token_count or 0
        # Thinking tokens are billed at the output price.
        output_tokens = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        return ModelResponse(
            text=response.text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            cost_usd=estimate_cost(self.settings, input_tokens, output_tokens),
        )
