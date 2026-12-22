"""Score extractions against the answer key, field by field. Never used by the checker."""

from dataclasses import dataclass
from dataclasses import field as dataclass_field

from understudy.checker import check_reply
from understudy.models.base import ModelError
from understudy.models.prompts import parse_extraction
from understudy.schemas import CheckedTrace, Extraction, Invoice, LineItem, ModelScore, Trace

FIELDS = list(Extraction.model_fields)


def same_line_item(predicted: LineItem, expected: LineItem) -> bool:
    """Two lines match when every number and code matches; descriptions may differ in case."""
    return (
        predicted.description.strip().lower() == expected.description.strip().lower()
        and predicted.hsn_code == expected.hsn_code
        and predicted.quantity == expected.quantity
        and predicted.unit_price == expected.unit_price
        and predicted.gst_rate == expected.gst_rate
        and predicted.taxable_value == expected.taxable_value
    )


def score_fields(predicted: Extraction | None, expected: Extraction) -> dict[str, bool]:
    """Return field name -> correct. A missing extraction gets every field wrong."""
    if predicted is None:
        return {field: False for field in FIELDS}
    scores = {}
    for field in FIELDS:
        if field == "line_items":
            pairs = zip(predicted.line_items, expected.line_items, strict=False)
            same_count = len(predicted.line_items) == len(expected.line_items)
            scores[field] = same_count and all(same_line_item(p, e) for p, e in pairs)
        else:
            scores[field] = getattr(predicted, field) == getattr(expected, field)
    return scores


def parse_or_none(reply_text: str) -> Extraction | None:
    """Parse a reply, or return None when it is not a valid extraction."""
    try:
        return parse_extraction(reply_text)
    except ModelError:
        return None


def score_model(
    model_name: str, traces: list[Trace], invoices_by_id: dict[str, Invoice]
) -> ModelScore:
    """Score one model's held-out traces against the answer keys."""
    correct = {field: 0 for field in FIELDS}
    fully_correct = 0
    checker_passes = 0
    passed_and_correct = 0
    right_by_layout: dict[str, list[bool]] = {}
    for trace in traces:
        invoice = invoices_by_id[trace.metadata["invoice_id"]]
        scores = score_fields(parse_or_none(trace.output), invoice.answer)
        for field, is_correct in scores.items():
            correct[field] += is_correct
        is_fully_correct = all(scores.values())
        is_passed = all(result.passed for result in check_reply(trace.output, invoice.text))
        fully_correct += is_fully_correct
        right_by_layout.setdefault(invoice.layout_id, []).append(is_fully_correct)
        checker_passes += is_passed
        passed_and_correct += is_passed and is_fully_correct
    count = len(traces)
    field_accuracy = {field: correct[field] / count for field in FIELDS}
    return ModelScore(
        model=model_name,
        invoices_scored=count,
        overall_accuracy=sum(field_accuracy.values()) / len(FIELDS),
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


def zero_per_field() -> dict[str, int]:
    """A count of zero for every field."""
    return dict.fromkeys(FIELDS, 0)


@dataclass
class CheckTally:
    """Check's counts. Grading needs an answer key, so traces without one only count as checked."""

    checker_passes: dict[str, int] = dataclass_field(default_factory=zero_per_field)
    correct: dict[str, int] = dataclass_field(default_factory=zero_per_field)
    graded: int = 0
    graded_passes: int = 0
    graded_passes_fully_correct: int = 0


def check_traces(
    traces: list[Trace], invoices_by_id: dict[str, Invoice]
) -> tuple[list[CheckedTrace], CheckTally]:
    """Run the checker on every trace, then grade the checker where an answer key exists."""
    checked_traces = []
    tally = CheckTally()
    for trace in traces:
        checks = check_reply(trace.output, trace.input)
        passed = all(result.passed for result in checks)
        checked_traces.append(CheckedTrace(trace=trace, checks=checks, passed=passed))
        for result in checks:
            tally.checker_passes[result.field] += result.passed
        invoice = invoices_by_id.get(trace.metadata.get("invoice_id", ""))
        if invoice is None:
            continue
        # The answer key is used only to grade the checker, never to decide a pass.
        scores = score_fields(parse_or_none(trace.output), invoice.answer)
        for field_name, is_correct in scores.items():
            tally.correct[field_name] += is_correct
        tally.graded += 1
        tally.graded_passes += passed
        tally.graded_passes_fully_correct += passed and all(scores.values())
    return checked_traces, tally
