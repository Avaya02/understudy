from decimal import Decimal

from understudy.evaluate import check_traces
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.schemas import Trace

ANSWER = generate_invoices(1, seed=2)[0].answer


def test_perfect_extraction_scores_every_field() -> None:
    assert all(JOB.score(ANSWER, ANSWER).values())


def test_one_wrong_field_is_marked_wrong() -> None:
    predicted = ANSWER.model_copy(update={"grand_total": ANSWER.grand_total + Decimal("1")})
    scores = JOB.score(predicted, ANSWER)
    assert scores["grand_total"] is False
    assert sum(scores.values()) == len(JOB.fields) - 1


def test_missing_extraction_gets_everything_wrong() -> None:
    assert not any(JOB.score(None, ANSWER).values())


def test_missing_line_item_is_wrong() -> None:
    predicted = ANSWER.model_copy(update={"line_items": ANSWER.line_items[1:] or []})
    assert JOB.score(predicted, ANSWER)["line_items"] is False


def test_description_case_does_not_matter() -> None:
    items = [
        item.model_copy(update={"description": item.description.upper()})
        for item in ANSWER.line_items
    ]
    predicted = ANSWER.model_copy(update={"line_items": items})
    assert JOB.score(predicted, ANSWER)["line_items"] is True


def test_parse_or_none() -> None:
    assert JOB.parse_or_none(ANSWER.model_dump_json()) == ANSWER
    assert JOB.parse_or_none("not json") is None


def make_trace(invoice_id: str, output: str, text: str) -> Trace:
    metadata = {"invoice_id": invoice_id} if invoice_id else {}
    return Trace(
        model="gemini",
        input=text,
        output=output,
        latency_ms=1,
        input_tokens=1,
        output_tokens=1,
        cost_usd=0.0,
        metadata=metadata,
    )


def test_check_traces_grades_the_checker_when_an_answer_key_exists() -> None:
    invoice = generate_invoices(1, seed=2)[0]
    trace = make_trace(invoice.id, invoice.answer.model_dump_json(), invoice.text)
    checked, tally = check_traces(JOB, [trace], {invoice.id: invoice})
    assert checked[0].passed
    assert tally.graded == 1
    assert tally.graded_passes_fully_correct == 1
    assert tally.correct["grand_total"] == 1


def test_check_traces_needs_no_answer_key() -> None:
    invoice = generate_invoices(1, seed=2)[0]
    trace = make_trace("", invoice.answer.model_dump_json(), invoice.text)
    checked, tally = check_traces(JOB, [trace], {})
    assert checked[0].passed
    assert tally.checker_passes["grand_total"] == 1
    assert tally.graded == 0
