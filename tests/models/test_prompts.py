from decimal import Decimal

import pytest

from understudy.models.base import ModelError
from understudy.models.prompts import (
    build_system_prompt,
    build_user_prompt,
    invoice_text_from_prompt,
    parse_extraction,
)
from understudy.schemas import Extraction, LineItem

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
    prompt = build_system_prompt()
    for field_name in Extraction.model_fields:
        assert field_name in prompt
    for field_name in LineItem.model_fields:
        assert field_name in prompt


def test_system_prompt_includes_field_descriptions() -> None:
    assert "Two-digit GST state code" in build_system_prompt()


def test_user_prompt_carries_invoice_text() -> None:
    assert "TAX INVOICE No. 42" in build_user_prompt("TAX INVOICE No. 42")


def test_parses_plain_json() -> None:
    extraction = parse_extraction(VALID_REPLY)
    assert extraction.grand_total == Decimal("1180.00")
    assert extraction.buyer_gstin is None


def test_parses_json_inside_code_fences() -> None:
    reply = f"Here is the data:\n```json\n{VALID_REPLY}\n```"
    assert parse_extraction(reply).invoice_number == "INV-0001"


def test_parses_json_after_thinking_text() -> None:
    reply = f"<think>The seller is in state 27.</think>\n{VALID_REPLY}"
    assert parse_extraction(reply).place_of_supply == "27"


def test_reply_without_json_raises() -> None:
    with pytest.raises(ModelError, match="no JSON object"):
        parse_extraction("Sorry, I cannot read this invoice.")


def test_truncated_json_raises() -> None:
    with pytest.raises(ModelError, match="does not match"):
        parse_extraction(VALID_REPLY[:200] + "}")


def test_missing_field_raises() -> None:
    reply = VALID_REPLY.replace('"grand_total": 1180.00', '"total": 1180.00')
    with pytest.raises(ModelError, match="does not match"):
        parse_extraction(reply)


def test_invoice_text_from_prompt_undoes_build_user_prompt() -> None:
    assert (
        invoice_text_from_prompt(build_user_prompt("TAX INVOICE\nNo: A-1"))
        == "TAX INVOICE\nNo: A-1"
    )


def test_prompt_written_another_way_comes_back_whole() -> None:
    assert invoice_text_from_prompt("Read this: A-1") == "Read this: A-1"
