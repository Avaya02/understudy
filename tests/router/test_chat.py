import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from understudy.config import Config, ModelSettings, PipelineSettings, RouterSettings
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelResponse
from understudy.paths import calls_path
from understudy.router.app import create_app
from understudy.router.chat import trained_step
from understudy.router.modes import Router
from understudy.router.passthrough import Passthrough
from understudy.router.safety import SafetySwitch
from understudy.router.schemas import ChatRequest, Mode, RoutingInfo
from understudy.schemas import Trace
from understudy.traces import read_jsonl

INVOICE = generate_invoices(1, seed=4)[0]
GOOD_REPLY = INVOICE.answer.model_dump_json()
SYSTEM = {"role": "system", "content": JOB.system_prompt()}
USER = {"role": "user", "content": JOB.user_prompt(INVOICE.text)}
OTHER = {"messages": [{"role": "user", "content": "Write a polite reminder."}]}
TOOL = {"type": "function", "function": {"name": "pay", "parameters": {"type": "object"}}}
BIG = ModelSettings(
    provider="openai_compat",
    model_id="big-id",
    base_url="http://big/v1",
    input_usd_per_million=1.0,
    output_usd_per_million=2.0,
)


class FakeClient:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls = 0

    async def acomplete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        self.calls += 1
        return ModelResponse(GOOD_REPLY, 100, 50, 10, 0.0)


class FakeBigServer:
    """Stands in for the big model's own address, and remembers what it was sent."""

    def __init__(self, reply: httpx.Response) -> None:
        self.reply = reply
        self.sent: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.sent.append(request)
        return self.reply


def completion(message: dict) -> httpx.Response:
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 20}
    return httpx.Response(200, json={"choices": [{"message": message}], "usage": usage})


class Setup:
    """A router in full mode with a fake student and a fake big model."""

    def __init__(self, tmp_path: Path, reply: httpx.Response, save_calls: bool = True) -> None:
        self.config = Config(
            models={"student": BIG, "gemini": BIG},
            pipeline=PipelineSettings(data_dir=tmp_path / "data", runs_dir=tmp_path / "runs"),
            router=RouterSettings(save_calls=save_calls),
        )
        self.student = FakeClient("student")
        self.server = FakeBigServer(reply)
        self.safety = SafetySwitch("student", 0.75, 2, tmp_path / "alerts.jsonl")
        big_http = httpx.AsyncClient(transport=httpx.MockTransport(self.server))
        router = Router(JOB, self.student, FakeClient("gemini"), Mode.FULL, 0.1, self.safety)
        passthrough = Passthrough("gemini", BIG, "secret", big_http)
        self.client = TestClient(create_app(self.config, self.student, router, passthrough))

    def post(self, body: dict, run_id: str = "live") -> httpx.Response:
        return self.client.post(
            "/v1/chat/completions", json=body, headers={"x-understudy-run": run_id}
        )

    def saved(self) -> list[Trace]:
        return read_jsonl(calls_path(self.config), Trace)


def test_the_trained_step_is_answered_and_saved(tmp_path: Path) -> None:
    setup = Setup(tmp_path, completion({}))
    body = setup.post({"model": "any", "messages": [SYSTEM, USER]}).json()
    assert body["choices"][0]["message"]["content"] == GOOD_REPLY
    assert body["understudy"]["served_by"] == "student"
    [trace] = setup.saved()
    assert (trace.model, trace.input, trace.output) == ("student", INVOICE.text, GOOD_REPLY)
    assert trace.metadata == {"step": "trained"}
    assert setup.server.sent == []


def test_a_replay_is_logged_but_not_saved_as_a_real_call(tmp_path: Path) -> None:
    setup = Setup(tmp_path, completion({}))
    setup.post({"messages": [SYSTEM, USER]}, run_id="replay-1")
    log = read_jsonl(tmp_path / "runs" / "router" / "requests.jsonl", RoutingInfo)
    assert [info.run_id for info in log] == ["replay-1"]
    assert setup.saved() == []


def test_saving_calls_can_be_turned_off(tmp_path: Path) -> None:
    setup = Setup(tmp_path, completion({"content": "ok"}), save_calls=False)
    setup.post({"messages": [SYSTEM, USER]})
    setup.post(OTHER)
    assert setup.saved() == []


@pytest.mark.parametrize(
    "body",
    [
        {"messages": [USER]},
        {"messages": [SYSTEM, USER]},
        {"messages": [SYSTEM, {"role": "user", "content": [{"type": "text", **{"text": "X"}}]}]},
    ],
)
def test_calls_with_the_trained_prompt_are_the_trained_step(body: dict) -> None:
    content = body["messages"][-1]["content"]
    if isinstance(content, list):
        content[0]["text"] = USER["content"]
    prompts = trained_step(JOB, ChatRequest.model_validate(body))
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
    assert trained_step(JOB, ChatRequest.model_validate(body)) is None


def test_other_steps_reach_the_big_model_unchanged(tmp_path: Path) -> None:
    reply = {"role": "assistant", "tool_calls": [{"function": {"name": "pay", "arguments": "{}"}}]}
    setup = Setup(tmp_path, completion(reply))
    body = {**OTHER, "model": "mine", "tools": [TOOL], "tool_choice": "auto", "temperature": 0.3}
    response = setup.post(body)
    assert response.json()["choices"][0]["message"] == reply
    [request] = setup.server.sent
    assert json.loads(request.content) == {**body, "model": "big-id"}
    assert request.headers["authorization"] == "Bearer secret"
    assert setup.student.calls == 0
    [trace] = setup.saved()
    assert json.loads(trace.output) == [{"name": "pay", "arguments": "{}"}]
    assert (trace.input_tokens, trace.output_tokens) == (10, 10)
    assert trace.cost_usd == pytest.approx(30 / 1_000_000)


def test_other_steps_never_trip_the_safety_switch(tmp_path: Path) -> None:
    setup = Setup(tmp_path, completion({"content": "Dear customer"}))
    for _ in range(5):
        setup.post(OTHER)
    assert setup.safety.recent == []
    assert not setup.safety.tripped


def test_the_big_models_errors_reach_the_caller(tmp_path: Path) -> None:
    reply = httpx.Response(429, json={"error": "slow down"}, headers={"retry-after": "7"})
    setup = Setup(tmp_path, reply)
    response = setup.post({**OTHER, "stream": True})
    assert (response.status_code, response.json()) == (429, {"error": "slow down"})
    assert response.headers["retry-after"] == "7"
    assert setup.saved() == []


def test_an_unreachable_big_model_is_a_502(tmp_path: Path) -> None:
    setup = Setup(tmp_path, completion({}))

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    passthrough = setup.client.app.state.understudy.passthrough
    passthrough.http_client = httpx.AsyncClient(transport=httpx.MockTransport(refuse))
    assert setup.post(OTHER).status_code == 502


def stream_of(*chunks: dict) -> httpx.Response:
    lines = [f"data: {json.dumps(chunk)}\n\n" for chunk in chunks]
    text = "".join(lines) + "data: [DONE]\n\n"
    return httpx.Response(200, text=text, headers={"content-type": "text/event-stream"})


def test_a_stream_is_handed_on_and_saved_whole(tmp_path: Path) -> None:
    first = {"choices": [{"delta": {"content": "Dear "}}]}
    second = {"choices": [{"delta": {"content": "customer"}}]}
    usage = {"choices": [], "usage": {"prompt_tokens": 3, "total_tokens": 7}}
    setup = Setup(tmp_path, stream_of(first, second, usage))
    response = setup.post({**OTHER, "stream": True})
    assert response.headers["content-type"].startswith("text/event-stream")
    assert json.dumps(first) in response.text
    assert response.text.rstrip().endswith("data: [DONE]")
    # The caller did not ask for token counts, so the chunk that holds only those is kept back.
    assert "usage" not in response.text
    assert json.loads(setup.server.sent[0].content)["stream_options"] == {"include_usage": True}
    [trace] = setup.saved()
    assert (trace.output, trace.input_tokens, trace.output_tokens) == ("Dear customer", 3, 4)


def test_a_caller_who_asks_for_token_counts_gets_them(tmp_path: Path) -> None:
    usage = {"choices": [], "usage": {"prompt_tokens": 3, "total_tokens": 7}}
    setup = Setup(tmp_path, stream_of(usage))
    body = {**OTHER, "stream": True, "stream_options": {"include_usage": True}}
    assert "total_tokens" in setup.post(body).text


def test_the_trained_step_can_be_streamed(tmp_path: Path) -> None:
    setup = Setup(tmp_path, completion({}))
    response = setup.post({"messages": [SYSTEM, USER], "stream": True})
    assert response.headers["content-type"].startswith("text/event-stream")
    events = response.text.strip().split("\n\n")
    assert events[-1] == "data: [DONE]"
    chunks = [json.loads(event.removeprefix("data: ")) for event in events[:-1]]
    assert chunks[0]["choices"][0]["delta"]["content"] == GOOD_REPLY
    assert chunks[1]["choices"][0]["finish_reason"] == "stop"
    assert chunks[1]["understudy"]["served_by"] == "student"
