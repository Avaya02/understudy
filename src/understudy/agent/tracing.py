"""OpenTelemetry for the example agent: spans named by the GenAI conventions, saved as JSONL."""

import json
from collections.abc import Sequence
from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import SpanKind, Tracer

from understudy.models.base import ModelClient, ModelResponse

SERVICE_NAME = "understudy-agent"
TRACER_NAME = "understudy.agent"
# The GenAI conventions' provider names. OpenAI-compatible servers report as "openai".
PROVIDER_NAMES = {"openai_compat": "openai", "gemini": "gcp.gemini"}


class JsonlSpanExporter(SpanExporter):
    """Append each finished span to a file as one line of JSON."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        """Write the spans; the OpenTelemetry SDK calls this as spans end."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as spans_file:
            for span in spans:
                spans_file.write(span.to_json(indent=None) + "\n")
        return SpanExportResult.SUCCESS


def start_tracing(spans_path: Path) -> TracerProvider:
    """Return a tracer provider that saves every span to spans_path."""
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
    # Simple, not batched: each span is written the moment it ends, so a crash loses nothing.
    provider.add_span_processor(SimpleSpanProcessor(JsonlSpanExporter(spans_path)))
    return provider


def default_tracer() -> Tracer:
    """The global tracer, which records nothing unless tracing was set up."""
    return trace.get_tracer(TRACER_NAME)


def messages_json(role: str, text: str) -> str:
    """One message in the GenAI conventions' shape, as JSON, because span attributes cannot nest."""
    return json.dumps([{"role": role, "parts": [{"type": "text", "content": text}]}])


class TracedClient:
    """Wraps any model client so each call becomes a GenAI "chat" span."""

    def __init__(self, client: ModelClient, tracer: Tracer, request_model: str, provider: str):
        self.name = client.name
        self.client = client
        self.tracer = tracer
        self.request_model = request_model
        self.provider = provider

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """Call the model inside a span that records the prompt, the reply and its cost."""
        span_name = f"chat {self.request_model}"
        with self.tracer.start_as_current_span(span_name, kind=SpanKind.CLIENT) as span:
            # Message content is opt-in in the conventions. We record it: ingest needs it,
            # and every invoice here is synthetic.
            span.set_attributes(
                {
                    "gen_ai.operation.name": "chat",
                    "gen_ai.provider.name": self.provider,
                    "gen_ai.request.model": self.request_model,
                    "gen_ai.system_instructions": json.dumps(
                        [{"type": "text", "content": system_prompt}]
                    ),
                    "gen_ai.input.messages": messages_json("user", user_prompt),
                }
            )
            response = self.client.complete(system_prompt, user_prompt)
            span.set_attributes(
                {
                    "gen_ai.response.model": response.answered_by or self.name,
                    "gen_ai.usage.input_tokens": response.input_tokens,
                    "gen_ai.usage.output_tokens": response.output_tokens,
                    "gen_ai.output.messages": messages_json("assistant", response.text),
                    "understudy.cost_usd": response.cost_usd,
                }
            )
            return response
