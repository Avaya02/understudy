import json

import pytest

from understudy.config import ConfigError, ModelSettings
from understudy.router.passthrough import Passthrough, readable_messages

SETTINGS = ModelSettings(provider="openai_compat", model_id="m", base_url="http://big/v1")


def test_a_big_model_without_an_address_is_refused() -> None:
    with pytest.raises(ConfigError, match="base_url"):
        Passthrough("gemini", SETTINGS.model_copy(update={"base_url": None}))


def test_streamed_tool_calls_are_joined() -> None:
    def chunk(function: dict) -> dict:
        return {"choices": [{"delta": {"tool_calls": [{"function": function}]}}]}

    parts = [
        chunk({"name": "pay", "arguments": '{"amount"'}),
        chunk({"arguments": ": 5}"}),
        chunk({"name": "email", "arguments": "{}"}),
    ]
    reply = Passthrough("big", SETTINGS).read_reply(parts)
    assert json.loads(reply.text) == [
        {"name": "pay", "arguments": '{"amount": 5}'},
        {"name": "email", "arguments": "{}"},
    ]


def test_the_log_names_images_but_does_not_copy_them() -> None:
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    messages = [
        {"role": "user", "content": [{"type": "text", "text": "What is this?"}, image]},
        {"role": "assistant", "tool_calls": [{"function": {"name": "look", "arguments": "{}"}}]},
    ]
    rows = json.loads(readable_messages(messages))
    assert rows[0]["content"] == "What is this?\n[image_url]"
    assert rows[1]["tool_calls"] == [{"name": "look", "arguments": "{}"}]
