"""Chat messages: read their text, and tell the trained step from an agent's other steps."""

import json
from dataclasses import dataclass
from typing import Any

from understudy.jobs.base import Job

STREAM_PREFIX = "data:"


@dataclass(frozen=True)
class Prompts:
    """The two messages of a call to the trained step."""

    system: str
    user: str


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


def trained_step(
    job: Job, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None
) -> Prompts | None:
    """The prompts if this call is the step the student learned, or None for any other step.

    It must be one question with the trained prompt. A small model cannot do anything else.
    """
    if tools or not messages:
        return None
    questions = list(messages)
    system = job.system_prompt()
    if questions[0].get("role") == "system":
        sent = plain_text(questions.pop(0).get("content"))
        if sent is None or sent.strip() != system.strip():
            return None
    elif not job.request:
        return None
    if len(questions) != 1 or questions[0].get("role") != "user":
        return None
    user = plain_text(questions[0].get("content"))
    if user is None or not user.startswith(job.request):
        return None
    return Prompts(system=system, user=user)


def add_tool_calls(calls: list[dict[str, str]], pieces: list[dict[str, Any]]) -> None:
    """Add tool calls to the list. A stream may send one call's arguments in several pieces."""
    for piece in pieces:
        function = piece.get("function") or {}
        arguments = function.get("arguments") or ""
        if function.get("name") or not calls:
            calls.append({"name": function.get("name") or "", "arguments": arguments})
        else:
            calls[-1]["arguments"] += arguments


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


def tool_names(tools: list[dict[str, Any]] | None) -> str:
    """The names of the tools a call offered, for the log."""
    names = []
    for tool in tools or []:
        names.append(str((tool.get("function") or {}).get("name", "unknown")))
    return ", ".join(names)


def read_chunk(line: str) -> dict[str, Any] | None:
    """The JSON in one line of a stream, or None for blank lines and the closing [DONE]."""
    if not line.startswith(STREAM_PREFIX):
        return None
    try:
        chunk = json.loads(line.removeprefix(STREAM_PREFIX))
    except ValueError:
        return None
    return chunk if isinstance(chunk, dict) else None
