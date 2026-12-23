"""Rebuild each agent run from its OpenTelemetry spans."""

from datetime import datetime

from understudy.console.schemas import AgentRun, RunStep
from understudy.ingest import SpanRecord, message_text
from understudy.jobs.base import Job


def milliseconds(start: datetime, end: datetime) -> int:
    """Whole milliseconds between two moments."""
    return round((end - start).total_seconds() * 1000)


def spans_by_trace(spans: list[SpanRecord]) -> dict[str, list[SpanRecord]]:
    """Group the spans of each run together, in the order they started."""
    groups: dict[str, list[SpanRecord]] = {}
    for span in sorted(spans, key=lambda span: span.start_time):
        groups.setdefault(span.context.trace_id, []).append(span)
    return groups


def build_run(job: Job, spans: list[SpanRecord]) -> AgentRun | None:
    """One run from its spans, or None when it never finished or never called a model."""
    root = next((span for span in spans if span.parent_id is None), None)
    call = next((span for span in spans if "gen_ai.output.messages" in span.attributes), None)
    if root is None or call is None:
        return None
    problems = []
    steps = []
    for span in spans:
        problems += span.attributes.get("understudy.problems", [])
        if span is not root:
            step = RunStep(
                name=span.name,
                offset_ms=milliseconds(root.start_time, span.start_time),
                duration_ms=milliseconds(span.start_time, span.end_time),
                is_model_call=span is call,
            )
            steps.append(step)
    attributes = call.attributes
    return AgentRun(
        id=root.context.trace_id.removeprefix("0x"),
        invoice_id=str(root.attributes.get("understudy.invoice_id", "")),
        started_at=root.start_time,
        duration_ms=milliseconds(root.start_time, root.end_time),
        decision=str(root.attributes.get("understudy.decision", "")),
        problems=problems,
        answered_by=str(attributes.get("gen_ai.response.model", "")),
        input_tokens=int(attributes.get("gen_ai.usage.input_tokens", 0)),
        output_tokens=int(attributes.get("gen_ai.usage.output_tokens", 0)),
        cost_usd=float(attributes.get("understudy.cost_usd", 0.0)),
        steps=steps,
        input_text=job.input_text(message_text(str(attributes["gen_ai.input.messages"]))),
        output=message_text(str(attributes["gen_ai.output.messages"])),
    )


def latest_runs(job: Job, spans: list[SpanRecord], limit: int) -> list[AgentRun]:
    """The newest finished runs, newest first."""
    runs = []
    for group in spans_by_trace(spans).values():
        run = build_run(job, group)
        if run is not None:
            runs.append(run)
    runs.sort(key=lambda run: run.started_at, reverse=True)
    return runs[:limit]
