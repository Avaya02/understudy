import json
from pathlib import Path

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind, StatusCode

from understudy.agent.tracing import TracedClient, messages_json, start_tracing
from understudy.models.base import ModelError, ModelResponse


class FakeClient:
    def __init__(self, fail: bool = False) -> None:
        self.name = "router"
        self.fail = fail

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        if self.fail:
            raise ModelError("router is down")
        return ModelResponse('{"a": 1}', 120, 40, 15, 0.0012, answered_by="gemini")


def in_memory_tracer() -> tuple[TracedClient, InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    client = TracedClient(FakeClient(), provider.get_tracer("test"), "understudy-router", "openai")
    return client, exporter


def test_each_call_is_one_chat_span_named_by_the_genai_conventions() -> None:
    client, exporter = in_memory_tracer()
    client.complete("system text", "user text")
    [span] = exporter.get_finished_spans()
    assert span.name == "chat understudy-router"
    assert span.kind == SpanKind.CLIENT
    assert span.attributes["gen_ai.operation.name"] == "chat"
    assert span.attributes["gen_ai.provider.name"] == "openai"
    assert span.attributes["gen_ai.request.model"] == "understudy-router"


def test_span_records_who_answered_tokens_and_cost() -> None:
    client, exporter = in_memory_tracer()
    client.complete("system text", "user text")
    [span] = exporter.get_finished_spans()
    assert span.attributes["gen_ai.response.model"] == "gemini"
    assert span.attributes["gen_ai.usage.input_tokens"] == 120
    assert span.attributes["gen_ai.usage.output_tokens"] == 40
    assert span.attributes["understudy.cost_usd"] == pytest.approx(0.0012)


def test_span_records_the_messages_as_json() -> None:
    client, exporter = in_memory_tracer()
    client.complete("system text", "user text")
    [span] = exporter.get_finished_spans()
    assert span.attributes["gen_ai.input.messages"] == messages_json("user", "user text")
    output = json.loads(span.attributes["gen_ai.output.messages"])
    assert output == [{"role": "assistant", "parts": [{"type": "text", "content": '{"a": 1}'}]}]


def test_failed_call_is_an_error_span_and_still_raises() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    client = TracedClient(FakeClient(fail=True), provider.get_tracer("test"), "m", "openai")
    with pytest.raises(ModelError, match="down"):
        client.complete("system text", "user text")
    [span] = exporter.get_finished_spans()
    assert span.status.status_code == StatusCode.ERROR


def test_start_tracing_appends_one_json_line_per_span(tmp_path: Path) -> None:
    path = tmp_path / "otel" / "spans.jsonl"
    provider = start_tracing(path)
    tracer = provider.get_tracer("test")
    with tracer.start_as_current_span("first"):
        pass
    with tracer.start_as_current_span("second"):
        pass
    provider.shutdown()
    lines = path.read_text().splitlines()
    assert [json.loads(line)["name"] for line in lines] == ["first", "second"]
    assert json.loads(lines[0])["resource"]["attributes"]["service.name"] == "understudy-agent"
