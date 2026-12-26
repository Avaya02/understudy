from datetime import date
from decimal import Decimal

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from understudy.agent.graph import (
    AgentState,
    Decision,
    PayablesAgent,
    build_graph,
    run_agent,
)
from understudy.agent.tracing import TracedClient
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelError, ModelResponse

INVOICE = generate_invoices(1, seed=3)[0]
GOOD_REPLY = INVOICE.answer.model_dump_json()
WRONG_NUMBER_REPLY = INVOICE.answer.model_copy(update={"invoice_number": "X-1"}).model_dump_json()
TODAY = date(2026, 12, 20)
HIGH_LIMIT = Decimal("1000000000")


class FakeClient:
    """Gives the same reply to every prompt, or fails, and keeps the prompts it was sent."""

    def __init__(self, reply: str = GOOD_REPLY, fail: bool = False) -> None:
        self.name = "fake"
        self.reply = reply
        self.fail = fail
        self.user_prompts: list[str] = []

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        self.user_prompts.append(user_prompt)
        if self.fail:
            raise ModelError("fake is down")
        return ModelResponse(self.reply, 100, 50, 10, 0.0, answered_by="fake")


def make_agent(client: FakeClient, limit: Decimal = HIGH_LIMIT) -> PayablesAgent:
    return PayablesAgent(client, approval_limit=limit, today=TODAY)


def run(reply: str, limit: Decimal = HIGH_LIMIT) -> AgentState:
    graph = build_graph(make_agent(FakeClient(reply), limit))
    return run_agent(graph, INVOICE.text)


def test_correct_reply_is_approved() -> None:
    state = run(GOOD_REPLY)
    assert state["decision"] == Decision.APPROVED
    assert state["problems"] == []
    assert state["extraction"] == INVOICE.answer
    assert state["response"].answered_by == "fake"


def test_asks_the_model_with_the_prompt_the_student_was_trained_on() -> None:
    client = FakeClient()
    run_agent(build_graph(make_agent(client)), INVOICE.text)
    assert client.user_prompts[0] == JOB.user_prompt(INVOICE.text)


def test_field_the_checker_rejects_goes_to_review() -> None:
    state = run(WRONG_NUMBER_REPLY)
    assert state["decision"] == Decision.NEEDS_REVIEW
    assert len(state["problems"]) == 1
    assert state["problems"][0].startswith("invoice_number:")


def test_unreadable_reply_goes_to_review() -> None:
    state = run("Sorry, I cannot read this invoice.")
    assert state["decision"] == Decision.NEEDS_REVIEW
    assert state["extraction"] is None
    assert state["problems"] == ["The reply could not be read: The reply contains no JSON object."]


def test_invoice_above_the_approval_limit_goes_to_review() -> None:
    state = run(GOOD_REPLY, limit=INVOICE.answer.grand_total - Decimal("0.01"))
    assert state["decision"] == Decision.NEEDS_REVIEW
    assert "limit" in state["problems"][0]


def test_invoice_exactly_at_the_approval_limit_is_approved() -> None:
    state = run(GOOD_REPLY, limit=INVOICE.answer.grand_total)
    assert state["decision"] == Decision.APPROVED


def test_same_invoice_twice_is_caught_as_a_duplicate() -> None:
    graph = build_graph(make_agent(FakeClient()))
    first = run_agent(graph, INVOICE.text)
    second = run_agent(graph, INVOICE.text)
    assert first["decision"] == Decision.APPROVED
    assert second["decision"] == Decision.NEEDS_REVIEW
    assert "already paid" in second["problems"][0]


def test_invoice_sent_to_review_is_not_recorded_as_paid() -> None:
    agent = make_agent(FakeClient(), limit=Decimal("1"))
    run_agent(build_graph(agent), INVOICE.text)
    assert agent.paid == set()


def test_model_that_cannot_be_reached_stops_the_run() -> None:
    graph = build_graph(make_agent(FakeClient(fail=True)))
    with pytest.raises(ModelError, match="down"):
        run_agent(graph, INVOICE.text)


def test_each_invoice_is_one_span_tree_with_the_model_call_inside_extract() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    tracer = provider.get_tracer("test")
    client = TracedClient(FakeClient(), tracer, "fake-model", "openai")
    agent = PayablesAgent(client, approval_limit=HIGH_LIMIT, today=TODAY, tracer=tracer)
    run_agent(build_graph(agent), INVOICE.text, INVOICE.id, tracer)
    spans = {span.name: span for span in exporter.get_finished_spans()}
    root = spans["invoke_agent payables-agent"]
    steps = {"extract", "validate", "categorize", "approve"}
    assert set(spans) == {root.name, "chat fake-model", *steps}
    assert root.parent is None
    assert root.attributes["understudy.invoice_id"] == INVOICE.id
    assert root.attributes["understudy.decision"] == "approved"
    assert spans["extract"].parent.span_id == root.context.span_id
    chats = [span for span in exporter.get_finished_spans() if span.name == "chat fake-model"]
    parents = [chat.parent.span_id for chat in chats]
    assert parents == [spans[step].context.span_id for step in ["extract", "categorize"]]
    assert spans["validate"].attributes["understudy.problems"] == ()
