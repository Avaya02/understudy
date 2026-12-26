import json

import pytest

from understudy.jobs.gst_invoice.job import JOB
from understudy.messages import readable_messages, tool_names, trained_step

SYSTEM = {"role": "system", "content": JOB.system_prompt()}
USER = {"role": "user", "content": JOB.user_prompt("INVOICE 1")}
OTHER = {"messages": [{"role": "user", "content": "Write a polite reminder."}]}
TOOL = {"type": "function", "function": {"name": "pay", "parameters": {"type": "object"}}}


@pytest.mark.parametrize(
    "body",
    [
        {"messages": [USER]},
        {"messages": [SYSTEM, USER]},
        {
            "messages": [
                SYSTEM,
                {"role": "user", "content": [{"type": "text", "text": USER["content"]}]},
            ]
        },
    ],
)
def test_calls_with_the_trained_prompt_are_the_trained_step(body: dict) -> None:
    prompts = trained_step(JOB, body["messages"], body.get("tools"))
    assert prompts is not None
    assert prompts.user == USER["content"]


@pytest.mark.parametrize(
    "body",
    [
        OTHER,
        {"messages": [{"role": "system", "content": "Write emails."}, USER]},
        {"messages": [SYSTEM, {"role": "user", "content": "And the total?"}]},
        {"messages": [SYSTEM, USER, {"role": "assistant", "content": "{}"}, USER]},
        {"messages": [SYSTEM, USER], "tools": [TOOL]},
        {"messages": [SYSTEM]},
        {"messages": [SYSTEM, {"role": "user", "content": [{"type": "image_url"}]}]},
    ],
)
def test_every_other_call_is_another_step(body: dict) -> None:
    assert trained_step(JOB, body["messages"], body.get("tools")) is None


def test_the_log_names_images_but_does_not_copy_them() -> None:
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}
    messages = [
        {"role": "user", "content": [{"type": "text", "text": "What is this?"}, image]},
        {"role": "assistant", "tool_calls": [{"function": {"name": "look", "arguments": "{}"}}]},
    ]
    rows = json.loads(readable_messages(messages))
    assert rows[0]["content"] == "What is this?\n[image_url]"
    assert rows[1]["tool_calls"] == [{"name": "look", "arguments": "{}"}]


def test_a_call_without_messages_is_not_the_trained_step() -> None:
    assert trained_step(JOB, []) is None


def test_tools_are_logged_by_name() -> None:
    assert tool_names([TOOL, TOOL]) == "pay, pay"
    assert tool_names(None) == ""
