from datetime import date
from decimal import Decimal
from pathlib import Path

from understudy.agent.graph import PayablesAgent, build_graph, run_agent
from understudy.agent.tracing import TracedClient, start_tracing
from understudy.ingest import SpanRecord, ingest_spans
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelError, ModelResponse
from understudy.traces import read_jsonl

INVOICES = generate_invoices(2, seed=3)


class FakeRouter:
    """Answers each invoice correctly, as the student; fails on request."""

    def __init__(self, fail: bool = False) -> None:
        self.name = "router"
        self.fail = fail

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        if self.fail:
            raise ModelError("router is down")
        for invoice in INVOICES:
            if user_prompt.endswith(invoice.text):
                reply = invoice.answer.model_dump_json()
                return ModelResponse(reply, 900, 300, 25, 0.0, answered_by="student")
        return ModelResponse('{"category": "Furniture"}', 90, 10, 5, 0.1, answered_by="gemini")


def write_spans(path: Path, fail: bool = False) -> list[SpanRecord]:
    """Run the real agent with tracing on, the way the agent command does."""
    provider = start_tracing(path)
    tracer = provider.get_tracer("test")
    client = TracedClient(FakeRouter(fail), tracer, "understudy-router", "openai")
    agent = PayablesAgent(client, Decimal("1000000000"), date(2026, 12, 20), tracer=tracer)
    graph = build_graph(agent)
    for invoice in INVOICES:
        try:
            run_agent(graph, invoice.text, invoice.id, tracer)
        except ModelError:
            pass
    provider.shutdown()
    return read_jsonl(path, SpanRecord)


def test_only_the_trained_step_becomes_traces(tmp_path: Path) -> None:
    spans = write_spans(tmp_path / "spans.jsonl")
    traces, summary = ingest_spans(JOB, spans)
    assert len(traces) == 2
    assert (summary.model_calls, summary.other_steps) == (4, 2)
    # Each invoice: the root, four steps and two model calls.
    assert summary.spans == 14


def test_trace_input_is_the_invoice_text_and_output_the_reply(tmp_path: Path) -> None:
    traces, _ = ingest_spans(JOB, write_spans(tmp_path / "spans.jsonl"))
    assert traces[0].input == INVOICES[0].text
    assert traces[0].output == INVOICES[0].answer.model_dump_json()


def test_trace_keeps_who_answered_and_the_invoice_id(tmp_path: Path) -> None:
    traces, _ = ingest_spans(JOB, write_spans(tmp_path / "spans.jsonl"))
    assert traces[0].model == "student"
    assert traces[0].metadata["invoice_id"] == INVOICES[0].id
    assert traces[0].metadata["requested_model"] == "understudy-router"
    assert traces[0].metadata["source"] == "agent"


def test_trace_numbers_come_from_the_span(tmp_path: Path) -> None:
    traces, _ = ingest_spans(JOB, write_spans(tmp_path / "spans.jsonl"))
    assert traces[0].input_tokens == 900
    assert traces[0].output_tokens == 300
    assert traces[0].cost_usd == 0.0
    assert traces[0].latency_ms >= 0


def test_failed_calls_are_counted_not_ingested(tmp_path: Path) -> None:
    traces, summary = ingest_spans(JOB, write_spans(tmp_path / "spans.jsonl", fail=True))
    assert traces == []
    assert summary.failed_calls == 2


def test_chat_span_without_messages_is_skipped() -> None:
    span = SpanRecord.model_validate(
        {
            "name": "chat some-model",
            "context": {"trace_id": "0x1", "span_id": "0x2"},
            "start_time": "2026-12-20T10:00:00Z",
            "end_time": "2026-12-20T10:00:01Z",
            "status": {"status_code": "UNSET"},
            "attributes": {"gen_ai.operation.name": "chat", "gen_ai.request.model": "m"},
        }
    )
    traces, summary = ingest_spans(JOB, [span])
    assert traces == []
    assert summary.without_content == 1
