from collections import Counter
from datetime import date
from decimal import Decimal

from understudy.jobs.gst_invoice.checker import check_extraction
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.layouts import LAYOUTS, indian
from understudy.jobs.gst_invoice.new_formats import NEW_FORMATS

TODAY = date(2026, 12, 12)


def test_same_seed_gives_same_invoices() -> None:
    assert generate_invoices(10, seed=1) == generate_invoices(10, seed=1)


def test_different_seed_gives_different_invoices() -> None:
    assert generate_invoices(10, seed=1) != generate_invoices(10, seed=2)


def test_at_least_twelve_layouts_used_evenly() -> None:
    invoices = generate_invoices(4 * len(LAYOUTS), seed=1)
    counts = Counter(invoice.layout_id for invoice in invoices)
    assert len(LAYOUTS) >= 12
    assert set(counts.values()) == {4}


def test_every_answer_key_passes_the_checker() -> None:
    for invoice in generate_invoices(480, seed=11):
        results = check_extraction(invoice.answer, invoice.text, TODAY)
        failed = [result.field for result in results if not result.passed]
        assert failed == [], f"{invoice.id} ({invoice.layout_id}) failed {failed}"


def test_totals_add_up_and_tax_type_follows_the_states() -> None:
    for invoice in generate_invoices(120, seed=5):
        answer = invoice.answer
        taxes = answer.cgst + answer.sgst + answer.igst
        assert answer.grand_total == answer.taxable_total + taxes
        if answer.seller_gstin[:2] == answer.place_of_supply:
            assert answer.igst == 0 and answer.cgst == answer.sgst
        else:
            assert answer.cgst == 0 and answer.sgst == 0


def test_every_layout_prints_the_key_fields() -> None:
    for invoice in generate_invoices(len(LAYOUTS), seed=3):
        assert invoice.answer.invoice_number in invoice.text
        assert invoice.answer.seller_gstin in invoice.text


def test_one_layout_can_be_asked_for() -> None:
    invoices = generate_invoices(5, seed=1, layout="L13")
    assert {invoice.layout_id for invoice in invoices} == {"L13"}


def test_indian_number_format() -> None:
    assert indian(Decimal("118000")) == "1,18,000.00"
    assert indian(Decimal("999.5")) == "999.50"
    assert indian(Decimal("12345678.9")) == "1,23,45,678.90"


def test_new_formats_are_left_out_unless_asked_for() -> None:
    used = {invoice.layout_id for invoice in generate_invoices(100, seed=1)}
    assert used == set(LAYOUTS)


def test_every_new_format_answer_key_passes_the_checker() -> None:
    for layout_id in NEW_FORMATS:
        for invoice in generate_invoices(60, seed=12, layout=layout_id):
            results = check_extraction(invoice.answer, invoice.text, TODAY)
            failed = [(result.field, result.reason) for result in results if not result.passed]
            assert failed == [], f"{invoice.id} ({layout_id}) failed {failed}"
