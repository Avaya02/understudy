from datetime import UTC, date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from understudy.jobs.gst_invoice.schema import Extraction, Invoice
from understudy.schemas import CheckedTrace, CheckResult, ModelScore, Report, Trace


def make_extraction_data() -> dict:
    """A small intra-state invoice: 2 items at 500, 18% GST split into CGST and SGST."""
    line_item = {
        "description": "Steel bolts",
        "hsn_code": "07318",
        "quantity": "2",
        "unit_price": "500.00",
        "gst_rate": "18",
        "taxable_value": "1000.00",
    }
    return {
        "invoice_number": "INV-0001",
        "invoice_date": "2026-11-28",
        "seller_gstin": "27ABCDE1234F1Z5",
        "buyer_gstin": "27FGHIJ5678K1Z2",
        "place_of_supply": "27",
        "line_items": [line_item],
        "taxable_total": "1000.00",
        "cgst": "90.00",
        "sgst": "90.00",
        "igst": "0",
        "grand_total": 1180.00,
    }


def make_trace() -> Trace:
    return Trace(
        model="qwen-2b",
        input="invoice text",
        output="{}",
        latency_ms=850,
        input_tokens=600,
        output_tokens=250,
        cost_usd=0.0,
    )


def test_extraction_parses_types() -> None:
    extraction = Extraction.model_validate(make_extraction_data())
    assert extraction.invoice_date == date(2026, 11, 28)
    assert extraction.line_items[0].hsn_code == "07318"
    assert extraction.grand_total == Decimal("1180.00")


def test_money_adds_up_exactly() -> None:
    extraction = Extraction.model_validate(make_extraction_data())
    computed_total = extraction.taxable_total + extraction.cgst + extraction.sgst + extraction.igst
    assert computed_total == extraction.grand_total


def test_non_iso_date_rejected() -> None:
    data = make_extraction_data()
    data["invoice_date"] = "28/11/2026"
    with pytest.raises(ValidationError):
        Extraction.model_validate(data)


def test_unknown_key_rejected() -> None:
    data = make_extraction_data()
    data["discount"] = "0"
    with pytest.raises(ValidationError):
        Extraction.model_validate(data)


def test_buyer_gstin_may_be_null() -> None:
    data = make_extraction_data()
    data["buyer_gstin"] = None
    assert Extraction.model_validate(data).buyer_gstin is None


def test_buyer_gstin_must_be_present() -> None:
    data = make_extraction_data()
    del data["buyer_gstin"]
    with pytest.raises(ValidationError):
        Extraction.model_validate(data)


def test_invoice_round_trips_through_json() -> None:
    invoice = Invoice(
        id="inv-1",
        layout_id="classic",
        text="TAX INVOICE ...",
        answer=Extraction.model_validate(make_extraction_data()),
    )
    assert Invoice.model_validate_json(invoice.model_dump_json()) == invoice


def test_trace_fills_id_and_utc_time() -> None:
    first_trace = make_trace()
    second_trace = make_trace()
    assert first_trace.trace_id != second_trace.trace_id
    assert first_trace.created_at.tzinfo == UTC
    assert first_trace.metadata == {}


def test_trace_rejects_negative_tokens() -> None:
    with pytest.raises(ValidationError):
        Trace(
            model="qwen-2b",
            input="x",
            output="y",
            latency_ms=1,
            input_tokens=-5,
            output_tokens=1,
            cost_usd=0.0,
        )


def test_checked_trace_round_trips_through_json() -> None:
    checked_trace = CheckedTrace(
        trace=make_trace(),
        checks=[
            CheckResult(field="seller_gstin", passed=True),
            CheckResult(field="grand_total", passed=False, reason="items do not add up"),
        ],
        passed=False,
    )
    assert CheckedTrace.model_validate_json(checked_trace.model_dump_json()) == checked_trace


def test_report_rejects_accuracy_above_one() -> None:
    with pytest.raises(ValidationError):
        ModelScore(
            model="regex",
            invoices_scored=10,
            overall_accuracy=1.5,
            field_accuracy={},
            mean_latency_ms=1.0,
            cost_usd=0.0,
        )


def test_report_round_trips_through_json() -> None:
    score = ModelScore(
        model="regex",
        invoices_scored=10,
        overall_accuracy=0.6,
        field_accuracy={"grand_total": 0.9},
        mean_latency_ms=1.0,
        cost_usd=0.0,
    )
    report = Report(run_id="run-1", scores=[score], total_cost_usd=0.0)
    assert Report.model_validate_json(report.model_dump_json()) == report
