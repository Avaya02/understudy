"""Turn the agent's OpenTelemetry spans into Trace rows, so check, curate and eval can read them."""

import json
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from understudy.jobs.base import Job
from understudy.schemas import Trace

AttributeValue = str | bool | int | float | list[str] | list[bool] | list[int] | list[float]


class SpanContextRecord(BaseModel):
    """The ids that place a span: which trace it belongs to, and its own id."""

    model_config = ConfigDict(extra="ignore")
    trace_id: str
    span_id: str


class SpanStatusRecord(BaseModel):
    """Whether the span's work succeeded: UNSET, OK or ERROR."""

    model_config = ConfigDict(extra="ignore")
    status_code: str


class SpanRecord(BaseModel):
    """One span as the OpenTelemetry SDK writes it to JSON. Keys we don't use are ignored."""

    model_config = ConfigDict(extra="ignore")
    name: str
    context: SpanContextRecord
    parent_id: str | None = None
    start_time: datetime
    end_time: datetime
    status: SpanStatusRecord
    attributes: dict[str, AttributeValue] = Field(default_factory=dict)


@dataclass
class IngestSummary:
    """Counts for the CLI's closing summary."""

    spans: int = 0
    model_calls: int = 0
    failed_calls: int = 0
    without_content: int = 0
    other_steps: int = 0


def message_text(messages_json: str) -> str:
    """The text of the first message, from the GenAI conventions' JSON shape."""
    messages = json.loads(messages_json)
    texts = [part["content"] for part in messages[0]["parts"] if part["type"] == "text"]
    return "".join(texts)


def invoice_ids_by_trace(spans: list[SpanRecord]) -> dict[str, str]:
    """Map each OpenTelemetry trace to the invoice its root span was about."""
    invoice_ids = {}
    for span in spans:
        invoice_id = span.attributes.get("understudy.invoice_id")
        if invoice_id:
            invoice_ids[span.context.trace_id] = str(invoice_id)
    return invoice_ids


def span_to_trace(job: Job, span: SpanRecord, invoice_id: str) -> Trace:
    """One model-call span becomes one Trace. The model is who answered, not who was asked."""
    attributes = span.attributes
    requested_model = str(attributes["gen_ai.request.model"])
    metadata = {
        "source": "agent",
        "otel_trace_id": span.context.trace_id,
        "requested_model": requested_model,
    }
    if invoice_id:
        metadata["invoice_id"] = invoice_id
    user_prompt = message_text(str(attributes["gen_ai.input.messages"]))
    return Trace(
        trace_id=span.context.span_id.removeprefix("0x"),
        created_at=span.start_time,
        model=str(attributes.get("gen_ai.response.model", requested_model)),
        input=job.input_text(user_prompt),
        output=message_text(str(attributes["gen_ai.output.messages"])),
        latency_ms=round((span.end_time - span.start_time).total_seconds() * 1000),
        input_tokens=int(attributes.get("gen_ai.usage.input_tokens", 0)),
        output_tokens=int(attributes.get("gen_ai.usage.output_tokens", 0)),
        cost_usd=float(attributes.get("understudy.cost_usd", 0.0)),
        metadata=metadata,
    )


def is_trained_step(job: Job, span: SpanRecord) -> bool:
    """True when a call used the job's own instructions, or did not record any."""
    recorded = span.attributes.get("gen_ai.system_instructions")
    return recorded is None or json.loads(str(recorded))[0]["content"] == job.system_prompt()


def ingest_spans(job: Job, spans: list[SpanRecord]) -> tuple[list[Trace], IngestSummary]:
    """Keep the trained step's successful calls that recorded their messages, oldest first."""
    summary = IngestSummary(spans=len(spans))
    invoice_ids = invoice_ids_by_trace(spans)
    traces = []
    for span in spans:
        if span.attributes.get("gen_ai.operation.name") != "chat":
            continue
        summary.model_calls += 1
        has_content = "gen_ai.input.messages" in span.attributes
        has_content = has_content and "gen_ai.output.messages" in span.attributes
        if span.status.status_code == "ERROR":
            summary.failed_calls += 1
        elif not has_content:
            summary.without_content += 1
        elif not is_trained_step(job, span):
            summary.other_steps += 1
        else:
            invoice_id = invoice_ids.get(span.context.trace_id, "")
            traces.append(span_to_trace(job, span, invoice_id))
    traces.sort(key=lambda trace: trace.created_at)
    return traces, summary
