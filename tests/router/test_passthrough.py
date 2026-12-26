import json

import pytest

from understudy.config import ConfigError, ModelSettings
from understudy.router.passthrough import Passthrough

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
