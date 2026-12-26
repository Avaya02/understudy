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


def total(calls: list[SpanRecord], name: str) -> float:
    """One number added up over a run's model calls."""
    return sum(float(call.attributes.get(name, 0)) for call in calls)


def build_run(job: Job, spans: list[SpanRecord]) -> AgentRun | None:
    """One run from its spans, or None when it never finished or never called a model."""
    root = next((span for span in spans if span.parent_id is None), None)
    calls = [span for span in spans if "gen_ai.output.messages" in span.attributes]
    # Reading the invoice always comes first, and is what the console shows.
    call = calls[0] if calls else None
    if root is None or call is None:
        return None
    problems = []
    steps = []
    category = ""
    note = ""
    for span in spans:
        problems += span.attributes.get("understudy.problems", [])
        category = str(span.attributes.get("understudy.category", category))
        note = str(span.attributes.get("understudy.review_note", note))
        if span is not root:
            step = RunStep(
                name=span.name,
                offset_ms=milliseconds(root.start_time, span.start_time),
                duration_ms=milliseconds(span.start_time, span.end_time),
                is_model_call=span in calls,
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
        category=category,
        review_note=note,
        answered_by=str(attributes.get("gen_ai.response.model", "")),
        input_tokens=int(total(calls, "gen_ai.usage.input_tokens")),
        output_tokens=int(total(calls, "gen_ai.usage.output_tokens")),
        cost_usd=total(calls, "understudy.cost_usd"),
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
