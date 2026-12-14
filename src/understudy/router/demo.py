"""Pieces of the public demo: sample invoices with saved answers, answer cards, a rate limiter."""

import time
from pathlib import Path

from understudy.checker import check_reply
from understudy.evaluate import parse_or_none, score_fields
from understudy.models.base import ModelResponse
from understudy.router.schemas import FieldResult, ModelAnswer, Sample
from understudy.schemas import Extraction, Invoice, Trace
from understudy.traces import read_jsonl

SAMPLES_FILE = "samples.jsonl"


def make_answer(
    label: str,
    model: str,
    response: ModelResponse,
    invoice_text: str,
    expected: Extraction | None,
    cached: bool,
) -> ModelAnswer:
    """Run the checker on one answer, and mark each field right or wrong when the key is known."""
    extraction = parse_or_none(response.text)
    checks = check_reply(response.text, invoice_text)
    correct = score_fields(extraction, expected) if expected else {}
    fields = [
        FieldResult(
            field=check.field,
            checker_passed=check.passed,
            reason=check.reason,
            correct=correct.get(check.field),
        )
        for check in checks
    ]
    return ModelAnswer(
        label=label,
        model=model,
        output=response.text,
        extraction=extraction,
        fields=fields,
        passed=all(check.passed for check in checks),
        latency_ms=response.latency_ms,
        cost_usd=response.cost_usd,
        cached=cached,
    )


def trace_to_response(trace: Trace) -> ModelResponse:
    """A saved trace in the shape of a live reply."""
    return ModelResponse(
        trace.output, trace.input_tokens, trace.output_tokens, trace.latency_ms, trace.cost_usd
    )


def latest_traces_by_invoice(path: Path) -> dict[str, Trace]:
    """Index a model's traces by invoice id; a later trace replaces an earlier one."""
    traces = {}
    for trace in read_jsonl(path, Trace):
        traces[trace.metadata.get("invoice_id", "")] = trace
    return traces


def build_samples(
    invoices: list[Invoice], traces_dir: Path, models: dict[str, str]
) -> list[Sample]:
    """Attach each compared model's saved answer to each sample invoice. models: name -> label."""
    traces_by_model = {
        name: latest_traces_by_invoice(traces_dir / f"{name}.jsonl") for name in models
    }
    samples = []
    for invoice in invoices:
        saved_answers = []
        for name, label in models.items():
            trace = traces_by_model[name].get(invoice.id)
            if trace is not None:
                response = trace_to_response(trace)
                answer = make_answer(label, name, response, invoice.text, invoice.answer, True)
                saved_answers.append(answer)
        samples.append(
            Sample(
                id=invoice.id,
                layout_id=invoice.layout_id,
                text=invoice.text,
                answer=invoice.answer,
                saved_answers=saved_answers,
            )
        )
    return samples


def load_samples(demo_dir: Path) -> dict[str, Sample]:
    """Read the exported samples, keyed by id. None exported yet reads as empty."""
    return {sample.id: sample for sample in read_jsonl(demo_dir / SAMPLES_FILE, Sample)}


class RateLimiter:
    """Allows each caller a fixed number of tries per rolling window."""

    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.tries: dict[str, list[float]] = {}

    def allow(self, caller: str, now: float | None = None) -> bool:
        """Record a try and say whether it is within the limit."""
        current = time.monotonic() if now is None else now
        recent = [
            moment
            for moment in self.tries.get(caller, [])
            if current - moment < self.window_seconds
        ]
        if len(recent) >= self.limit:
            self.tries[caller] = recent
            return False
        recent.append(current)
        self.tries[caller] = recent
        return True
