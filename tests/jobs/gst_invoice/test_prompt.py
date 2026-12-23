from decimal import Decimal

import pytest

from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.schema import Extraction, LineItem
from understudy.models.base import ModelError

VALID_REPLY = """{
  "invoice_number": "INV-0001",
  "invoice_date": "2026-11-28",
  "seller_gstin": "27ABCDE1234F1Z5",
  "buyer_gstin": null,
  "place_of_supply": "27",
  "line_items": [
    {"description": "Steel bolts", "hsn_code": "07318", "quantity": 2,
     "unit_price": 500.00, "gst_rate": 18, "taxable_value": 1000.00}
  ],
  "taxable_total": 1000.00,
  "cgst": 90.00,
  "sgst": 90.00,
  "igst": 0,
  "grand_total": 1180.00
}"""


def test_system_prompt_names_every_field() -> None:
    prompt = JOB.system_prompt()
    for field_name in Extraction.model_fields:
        assert field_name in prompt
    for field_name in LineItem.model_fields:
        assert field_name in prompt


def test_system_prompt_includes_field_descriptions() -> None:
    assert "Two-digit GST state code" in JOB.system_prompt()


def test_user_prompt_carries_invoice_text() -> None:
    assert "TAX INVOICE No. 42" in JOB.user_prompt("TAX INVOICE No. 42")


def test_parses_plain_json() -> None:
    extraction = JOB.parse(VALID_REPLY)
    assert extraction.grand_total == Decimal("1180.00")
    assert extraction.buyer_gstin is None


def test_parses_json_inside_code_fences() -> None:
    reply = f"Here is the data:\n```json\n{VALID_REPLY}\n```"
    assert JOB.parse(reply).invoice_number == "INV-0001"


def test_parses_json_after_thinking_text() -> None:
    reply = f"<think>The seller is in state 27.</think>\n{VALID_REPLY}"
    assert JOB.parse(reply).place_of_supply == "27"


def test_reply_without_json_raises() -> None:
    with pytest.raises(ModelError, match="no JSON object"):
        JOB.parse("Sorry, I cannot read this invoice.")


def test_truncated_json_raises() -> None:
    with pytest.raises(ModelError, match="does not match"):
        JOB.parse(VALID_REPLY[:200] + "}")


def test_missing_field_raises() -> None:
    reply = VALID_REPLY.replace('"grand_total": 1180.00', '"total": 1180.00')
    with pytest.raises(ModelError, match="does not match"):
        JOB.parse(reply)


def test_invoice_text_from_prompt_undoes_build_user_prompt() -> None:
    assert JOB.input_text(JOB.user_prompt("TAX INVOICE\nNo: A-1")) == "TAX INVOICE\nNo: A-1"


def test_prompt_written_another_way_comes_back_whole() -> None:
    assert JOB.input_text("Read this: A-1") == "Read this: A-1"
