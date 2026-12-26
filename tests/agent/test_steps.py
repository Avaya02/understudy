from understudy.agent.steps import (
    CATEGORY_PROMPT,
    UNCATEGORISED,
    category_question,
    note_question,
    read_category,
    read_note,
)
from understudy.jobs.gst_invoice.generator import generate_invoices

ANSWER = generate_invoices(1, seed=3)[0].answer


def test_a_category_must_come_from_the_list() -> None:
    assert read_category('```json\n{"category": "Furniture"}\n```') == "Furniture"
    assert read_category('{"category": "Yachts"}') == UNCATEGORISED
    assert read_category("Furniture, I think") == UNCATEGORISED
    assert "- Furniture" in CATEGORY_PROMPT


def test_the_category_question_lists_every_item() -> None:
    question = category_question(ANSWER)
    assert all(item.description in question for item in ANSWER.line_items)


def test_a_note_can_be_asked_for_when_nothing_could_be_read() -> None:
    assert note_question(None, ["The reply could not be read"]).endswith(
        "- The reply could not be read"
    )
    assert ANSWER.invoice_number in note_question(ANSWER, ["too high"])


def test_an_unreadable_note_falls_back_to_the_problems() -> None:
    assert read_note('{"subject": "Held", "note": "Check the tax."}', []) == "Held\nCheck the tax."
    assert read_note("no json", ["too high", "duplicate"]) == "too high\nduplicate"
