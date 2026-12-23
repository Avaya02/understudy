"""Score extractions against the answer key, field by field. Never used by the checker."""

from dataclasses import dataclass

from understudy.jobs.base import Job
from understudy.schemas import CheckedTrace, Example, ModelScore, Trace


def score_model(
    job: Job, model_name: str, traces: list[Trace], invoices_by_id: dict[str, Example]
) -> ModelScore:
    """Score one model's held-out traces against the answer keys."""
    correct = dict.fromkeys(job.fields, 0)
    fully_correct = 0
    checker_passes = 0
    passed_and_correct = 0
    right_by_layout: dict[str, list[bool]] = {}
    for trace in traces:
        invoice = invoices_by_id[trace.metadata["invoice_id"]]
        scores = job.score(job.parse_or_none(trace.output), invoice.answer)
        for field, is_correct in scores.items():
            correct[field] += is_correct
        is_fully_correct = all(scores.values())
        is_passed = all(result.passed for result in job.check_reply(trace.output, invoice.text))
        fully_correct += is_fully_correct
        right_by_layout.setdefault(invoice.layout_id, []).append(is_fully_correct)
        checker_passes += is_passed
        passed_and_correct += is_passed and is_fully_correct
    count = len(traces)
    field_accuracy = {field: correct[field] / count for field in job.fields}
    return ModelScore(
        model=model_name,
        invoices_scored=count,
        overall_accuracy=sum(field_accuracy.values()) / len(job.fields),
        field_accuracy=field_accuracy,
        mean_latency_ms=sum(trace.latency_ms for trace in traces) / count,
        cost_usd=sum(trace.cost_usd for trace in traces),
        fully_correct_rate=fully_correct / count,
        checker_pass_rate=checker_passes / count,
        checker_precision=passed_and_correct / checker_passes if checker_passes else 0.0,
        layout_accuracy=share_right(right_by_layout),
    )


def share_right(results: dict[str, list[bool]]) -> dict[str, float]:
    """Turn each layout's right and wrong answers into the share that were right."""
    shares = {}
    for layout_id in sorted(results):
        shares[layout_id] = sum(results[layout_id]) / len(results[layout_id])
    return shares


@dataclass
class CheckTally:
    """Check's counts. Grading needs an answer key, so traces without one only count as checked."""

    checker_passes: dict[str, int]
    correct: dict[str, int]
    graded: int = 0
    graded_passes: int = 0
    graded_passes_fully_correct: int = 0


def check_traces(
    job: Job, traces: list[Trace], invoices_by_id: dict[str, Example]
) -> tuple[list[CheckedTrace], CheckTally]:
    """Run the checker on every trace, then grade the checker where an answer key exists."""
    checked_traces = []
    tally = CheckTally(dict.fromkeys(job.fields, 0), dict.fromkeys(job.fields, 0))
    for trace in traces:
        checks = job.check_reply(trace.output, trace.input)
        passed = all(result.passed for result in checks)
        checked_traces.append(CheckedTrace(trace=trace, checks=checks, passed=passed))
        for result in checks:
            tally.checker_passes[result.field] += result.passed
        invoice = invoices_by_id.get(trace.metadata.get("invoice_id", ""))
        if invoice is None:
            continue
        # The answer key is used only to grade the checker, never to decide a pass.
        scores = job.score(job.parse_or_none(trace.output), invoice.answer)
        for field_name, is_correct in scores.items():
            tally.correct[field_name] += is_correct
        tally.graded += 1
        tally.graded_passes += passed
        tally.graded_passes_fully_correct += passed and all(scores.values())
    return checked_traces, tally
