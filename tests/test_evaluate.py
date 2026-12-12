from decimal import Decimal

from understudy.evaluate import FIELDS, parse_or_none, score_fields
from understudy.invoices.generator import generate_invoices

ANSWER = generate_invoices(1, seed=2)[0].answer


def test_perfect_extraction_scores_every_field() -> None:
    assert all(score_fields(ANSWER, ANSWER).values())


def test_one_wrong_field_is_marked_wrong() -> None:
    predicted = ANSWER.model_copy(update={"grand_total": ANSWER.grand_total + Decimal("1")})
    scores = score_fields(predicted, ANSWER)
    assert scores["grand_total"] is False
    assert sum(scores.values()) == len(FIELDS) - 1


def test_missing_extraction_gets_everything_wrong() -> None:
    assert not any(score_fields(None, ANSWER).values())


def test_missing_line_item_is_wrong() -> None:
    predicted = ANSWER.model_copy(update={"line_items": ANSWER.line_items[1:] or []})
    assert score_fields(predicted, ANSWER)["line_items"] is False


def test_description_case_does_not_matter() -> None:
    items = [
        item.model_copy(update={"description": item.description.upper()})
        for item in ANSWER.line_items
    ]
    predicted = ANSWER.model_copy(update={"line_items": items})
    assert score_fields(predicted, ANSWER)["line_items"] is True


def test_parse_or_none() -> None:
    assert parse_or_none(ANSWER.model_dump_json()) == ANSWER
    assert parse_or_none("not json") is None
