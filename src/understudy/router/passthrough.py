"""The agent's other steps: sent to the big model as they came, with tools and streaming."""

import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any

import httpx

from understudy.config import ConfigError, ModelSettings
from understudy.models.base import estimate_cost
from understudy.router.schemas import ChatRequest

STREAM_PREFIX = "data:"


@dataclass(frozen=True)
class PassedReply:
    """What the log keeps of a reply that was passed on: its text or tool calls, and its cost."""

    text: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


class Passthrough:
    """Forwards a chat request to the big model's own OpenAI-style address."""

    def __init__(
        self,
        name: str,
        settings: ModelSettings,
        api_key: str = "",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if settings.base_url is None:
            raise ConfigError(f"Model '{name}' needs a base_url in understudy.toml.")
        self.name = name
        self.settings = settings
        self.url = f"{settings.base_url}/chat/completions"
        self.headers = {"authorization": f"Bearer {api_key}"} if api_key else {}
        # Tests pass in a client with a fake transport, so no real server is needed.
        self.http_client = http_client or httpx.AsyncClient(timeout=settings.timeout_seconds)

    def build_payload(self, body: ChatRequest) -> dict[str, Any]:
        """The request exactly as it came, except for the model's name."""
        payload = body.model_dump(exclude_unset=True)
        payload["model"] = self.settings.model_id
        if body.stream:
            # Without this a stream never says how many tokens it used, so its cost is unknown.
            payload["stream_options"] = {**(body.stream_options or {}), "include_usage": True}
        return payload

    async def send(self, body: ChatRequest) -> httpx.Response:
        """Send the request and return as soon as the reply starts. The caller must close it."""
        request = self.http_client.build_request(
            "POST", self.url, json=self.build_payload(body), headers=self.headers
        )
        return await self.http_client.send(request, stream=True)

    def read_reply(self, parts: list[dict[str, Any]]) -> PassedReply:
        """Put a reply together from one whole completion, or from the chunks of a stream."""
        text = ""
        tool_calls: list[dict[str, str]] = []
        usage: dict[str, int] = {}
        for part in parts:
            usage = part.get("usage") or usage
            for choice in part.get("choices") or []:
                message = choice.get("message") or choice.get("delta") or {}
                text += message.get("content") or ""
                add_tool_calls(tool_calls, message.get("tool_calls") or [])
        input_tokens = usage.get("prompt_tokens", 0)
        # The total also counts thinking tokens, which are billed as output.
        output_tokens = max(usage.get("total_tokens", 0) - input_tokens, 0)
        return PassedReply(
            text=text or (json.dumps(tool_calls) if tool_calls else ""),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=estimate_cost(self.settings, input_tokens, output_tokens),
        )


def add_tool_calls(calls: list[dict[str, str]], pieces: list[dict[str, Any]]) -> None:
    """Add tool calls to the list. A stream may send one call's arguments in several pieces."""
    for piece in pieces:
        function = piece.get("function") or {}
        arguments = function.get("arguments") or ""
        if function.get("name") or not calls:
            calls.append({"name": function.get("name") or "", "arguments": arguments})
        else:
            calls[-1]["arguments"] += arguments


def read_chunk(line: str) -> dict[str, Any] | None:
    """The JSON in one line of a stream, or None for blank lines and the closing [DONE]."""
    if not line.startswith(STREAM_PREFIX):
        return None
    try:
        chunk = json.loads(line.removeprefix(STREAM_PREFIX))
    except ValueError:
        return None
    return chunk if isinstance(chunk, dict) else None


async def relay(
    upstream: httpx.Response,
    client_wants_usage: bool,
    on_finished: Callable[[list[dict[str, Any]]], None],
) -> AsyncIterator[str]:
    """Hand on each line of a stream as it arrives, then report all of its chunks.

    An async generator: FastAPI needs one to send a reply piece by piece.
    """
    chunks = []
    try:
        async for line in upstream.aiter_lines():
            chunk = read_chunk(line)
            if chunk is not None:
                chunks.append(chunk)
                # Some servers add a chunk with only the token counts, because we asked for it.
                if not chunk.get("choices") and "usage" in chunk and not client_wants_usage:
                    continue
            yield line + "\n"
        on_finished(chunks)
    finally:
        await upstream.aclose()


def plain_text(content: object) -> str | None:
    """A message's text, whether sent as a string or as text parts. None if it holds more."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    texts = []
    for part in content:
        if not isinstance(part, dict) or part.get("type") != "text":
            return None
        texts.append(str(part.get("text", "")))
    return "".join(texts)


def readable_messages(messages: list[dict[str, Any]]) -> str:
    """The conversation as JSON for the log, with images and files named but not copied."""
    rows = []
    for message in messages:
        row = {"role": message.get("role")}
        content = message.get("content")
        if isinstance(content, list):
            parts = []
            for part in content:
                parts.append(plain_text([part]) or f"[{part.get('type', 'unknown')}]")
            row["content"] = "\n".join(parts)
        elif content:
            row["content"] = content
        if message.get("tool_calls"):
            calls: list[dict[str, str]] = []
            add_tool_calls(calls, message["tool_calls"])
            row["tool_calls"] = calls
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False)
