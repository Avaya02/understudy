from datetime import date
from decimal import Decimal

from understudy.jobs.gst_invoice.checker import (
    check_extraction,
    description_problems,
    numbers_in_text,
)
from understudy.jobs.gst_invoice.gstin import check_character
from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.schema import Extraction, LineItem

TODAY = date(2026, 12, 12)
SELLER = "27AAPFU0939F1ZV"
BUYER_SAME_STATE = "27ABCDE1234F1Z" + check_character("27ABCDE1234F1Z")
BUYER_OTHER_STATE = "29AAGCB7383J1Z4"
UNPRINTED_GSTIN = "07PQRST6789K1Z" + check_character("07PQRST6789K1Z")


def make_text(buyer_gstin: str, place: str, tax_lines: str) -> str:
    return f"""TAX INVOICE
Invoice No.: INV/2026-27/0042
Date: 15/06/2026
Seller GSTIN: {SELLER}
Buyer GSTIN: {buyer_gstin}
Place of Supply: {place}
1 | Steel bolts | 73181500 | 10 | 100.00 | 18% | 1,000.00
2 | Tea | 0902 | 4 | 50.00 | 5% | 200.00
Taxable Value: 1,200.00
{tax_lines}
Grand Total: 1,390.00"""


SAME_STATE_TEXT = make_text(BUYER_SAME_STATE, "27-Maharashtra", "CGST: 95.00\nSGST: 95.00")
OTHER_STATE_TEXT = make_text(BUYER_OTHER_STATE, "29-Karnataka", "IGST: 190.00")


def make_extraction(**changes: object) -> Extraction:
    values = {
        "invoice_number": "INV/2026-27/0042",
        "invoice_date": date(2026, 6, 15),
        "seller_gstin": SELLER,
        "buyer_gstin": BUYER_SAME_STATE,
        "place_of_supply": "27",
        "line_items": [
            LineItem(
                description="Steel bolts",
                hsn_code="73181500",
                quantity=Decimal("10"),
                unit_price=Decimal("100.00"),
                gst_rate=Decimal("18"),
                taxable_value=Decimal("1000.00"),
            ),
            LineItem(
                description="Tea",
                hsn_code="0902",
                quantity=Decimal("4"),
                unit_price=Decimal("50.00"),
                gst_rate=Decimal("5"),
                taxable_value=Decimal("200.00"),
            ),
        ],
        "taxable_total": Decimal("1200.00"),
        "cgst": Decimal("95.00"),
        "sgst": Decimal("95.00"),
        "igst": Decimal("0"),
        "grand_total": Decimal("1390.00"),
    }
    values.update(changes)
    return Extraction(**values)


def make_other_state_extraction(**changes: object) -> Extraction:
    values = {
        "buyer_gstin": BUYER_OTHER_STATE,
        "place_of_supply": "29",
        "cgst": Decimal("0"),
        "sgst": Decimal("0"),
        "igst": Decimal("190.00"),
    }
    values.update(changes)
    return make_extraction(**values)


def failed_fields(extraction: Extraction, text: str = SAME_STATE_TEXT) -> list[str]:
    results = check_extraction(extraction, text, TODAY)
    return [result.field for result in results if not result.passed]


def test_one_result_per_field_in_schema_order() -> None:
    results = check_extraction(make_extraction(), SAME_STATE_TEXT)
    assert [result.field for result in results] == JOB.fields


def test_correct_same_state_invoice_passes() -> None:
    assert failed_fields(make_extraction()) == []


def test_correct_other_state_invoice_passes() -> None:
    assert failed_fields(make_other_state_extraction(), OTHER_STATE_TEXT) == []


def test_invoice_number_empty_fails() -> None:
    assert failed_fields(make_extraction(invoice_number=" ")) == ["invoice_number"]


def test_invoice_number_not_printed_fails() -> None:
    assert failed_fields(make_extraction(invoice_number="INV-0042")) == ["invoice_number"]


def test_date_before_gst_fails() -> None:
    assert failed_fields(make_extraction(invoice_date=date(2016, 6, 15))) == ["invoice_date"]


def test_date_in_future_fails() -> None:
    assert failed_fields(make_extraction(invoice_date=date(2027, 6, 15))) == ["invoice_date"]


def test_date_not_printed_fails() -> None:
    # Day and month swapped: a classic extraction mistake.
    assert failed_fields(make_extraction(invoice_date=date(2026, 6, 16))) == ["invoice_date"]


def test_seller_gstin_bad_check_character_fails() -> None:
    text = SAME_STATE_TEXT.replace(SELLER, "27AAPFU0939F1ZW")
    assert "seller_gstin" in failed_fields(make_extraction(seller_gstin="27AAPFU0939F1ZW"), text)


def test_seller_gstin_not_printed_fails() -> None:
    extraction = make_extraction(seller_gstin="27" + UNPRINTED_GSTIN[2:14] + "X")
    assert "seller_gstin" in failed_fields(extraction)


def test_buyer_gstin_invalid_fails() -> None:
    wrong_character = "0" if BUYER_SAME_STATE[14] != "0" else "1"
    wrong_gstin = BUYER_SAME_STATE[:14] + wrong_character
    text = SAME_STATE_TEXT.replace(BUYER_SAME_STATE, wrong_gstin)
    assert failed_fields(make_extraction(buyer_gstin=wrong_gstin), text) == ["buyer_gstin"]


def test_invoice_number_with_label_symbol_fails() -> None:
    # Printed as "#INV/..."; the "#" is a label, and Rule 46 does not allow it in the number.
    text = SAME_STATE_TEXT.replace("No.: INV", "No.: #INV")
    extraction = make_extraction(invoice_number="#INV/2026-27/0042")
    assert failed_fields(extraction, text) == ["invoice_number"]


def test_invoice_number_after_label_symbol_passes() -> None:
    text = SAME_STATE_TEXT.replace("No.: INV", "No.: #INV")
    assert failed_fields(make_extraction(), text) == []


def test_invoice_number_longer_than_sixteen_characters_fails() -> None:
    text = SAME_STATE_TEXT.replace("INV/2026-27/0042", "INV/2026-27/00042")
    extraction = make_extraction(invoice_number="INV/2026-27/00042")
    assert failed_fields(extraction, text) == ["invoice_number"]


def test_invoice_number_that_is_a_gstin_fails() -> None:
    assert failed_fields(make_extraction(invoice_number=SELLER)) == ["invoice_number"]


def test_invoice_number_truncated_fails() -> None:
    assert failed_fields(make_extraction(invoice_number="2026-27/0042")) == ["invoice_number"]


def test_buyer_gstin_not_printed_fails() -> None:
    assert failed_fields(make_extraction(buyer_gstin=UNPRINTED_GSTIN)) == ["buyer_gstin"]


def test_buyer_gstin_same_as_seller_fails() -> None:
    assert failed_fields(make_extraction(buyer_gstin=SELLER)) == ["buyer_gstin"]


def test_buyer_gstin_null_when_one_is_printed_fails() -> None:
    assert failed_fields(make_extraction(buyer_gstin=None)) == ["buyer_gstin"]


def test_buyer_gstin_null_for_unregistered_buyer_passes() -> None:
    text = SAME_STATE_TEXT.replace(BUYER_SAME_STATE, "Unregistered")
    assert failed_fields(make_extraction(buyer_gstin=None), text) == []


def test_place_of_supply_not_a_state_fails() -> None:
    assert "place_of_supply" in failed_fields(make_extraction(place_of_supply="99"))


def test_place_of_supply_state_not_printed_fails() -> None:
    # Gujarat (24) appears nowhere on this other-state invoice, so 24 must be a guess.
    extraction = make_other_state_extraction(place_of_supply="24")
    assert failed_fields(extraction, OTHER_STATE_TEXT) == ["place_of_supply"]


def test_place_of_supply_name_only_passes() -> None:
    text = OTHER_STATE_TEXT.replace("29-Karnataka", "Karnataka")
    assert failed_fields(make_other_state_extraction(), text) == []


def test_place_of_supply_wrong_state_breaks_tax_type() -> None:
    # Saying "other state" while the invoice charges CGST + SGST fails the tax fields.
    expected = ["place_of_supply", "cgst", "sgst", "igst"]
    assert failed_fields(make_extraction(place_of_supply="29")) == expected


def test_line_items_empty_fails() -> None:
    assert "line_items" in failed_fields(make_extraction(line_items=[]))


def test_line_item_hsn_not_printed_fails() -> None:
    items = make_extraction().line_items
    items[1] = items[1].model_copy(update={"hsn_code": "902"})
    assert failed_fields(make_extraction(line_items=items)) == ["line_items"]


def test_line_item_hsn_leading_zero_kept_passes() -> None:
    assert make_extraction().line_items[1].hsn_code == "0902"
    assert failed_fields(make_extraction()) == []


def test_line_item_description_with_hsn_code_fails() -> None:
    items = make_extraction().line_items
    items[0] = items[0].model_copy(update={"description": "Steel bolts (HSN 73181500)"})
    assert failed_fields(make_extraction(line_items=items)) == ["line_items"]


def test_line_item_description_not_printed_fails() -> None:
    items = make_extraction().line_items
    items[0] = items[0].model_copy(update={"description": "Imaginary product"})
    assert failed_fields(make_extraction(line_items=items)) == ["line_items"]


def test_description_cut_short_fails() -> None:
    text = "1) Basmati rice 25 kg bag\n   HSN 10063020"
    assert description_problems("Basmati rice", "10063020", text) == ["description is cut short"]
    assert description_problems("Basmati rice 25 kg bag", "10063020", text) == []


def test_description_followed_by_its_hsn_code_or_a_column_gap_passes() -> None:
    assert description_problems("Copper wire", "7408", "Copper wire 7408 12") == []
    assert description_problems("Copper wire", "7408", "COPPER WIRE     12  7408") == []


def test_description_empty_fails() -> None:
    assert description_problems(" ", "7408", "Copper wire 7408") == ["description is empty"]


def test_line_item_impossible_rate_fails() -> None:
    items = make_extraction().line_items
    items[0] = items[0].model_copy(update={"gst_rate": Decimal("17")})
    assert "line_items" in failed_fields(make_extraction(line_items=items))


def test_line_item_quantity_times_price_mismatch_fails() -> None:
    items = make_extraction().line_items
    items[0] = items[0].model_copy(update={"quantity": Decimal("11")})
    assert failed_fields(make_extraction(line_items=items)) == ["line_items"]


def test_line_item_value_not_printed_fails() -> None:
    items = make_extraction().line_items
    changed = {"quantity": Decimal("5"), "unit_price": Decimal("40.00")}
    items[1] = items[1].model_copy(update=changed | {"taxable_value": Decimal("200.00")})
    assert failed_fields(make_extraction(line_items=items)) == []
    items[1] = items[1].model_copy(update={"taxable_value": Decimal("200.01")})
    assert "line_items" in failed_fields(make_extraction(line_items=items))


def test_taxable_total_not_sum_of_lines_fails() -> None:
    extraction = make_extraction(taxable_total=Decimal("1000.00"))
    assert "taxable_total" in failed_fields(extraction)


def test_cgst_wrong_amount_fails() -> None:
    extraction = make_extraction(cgst=Decimal("90.00"), sgst=Decimal("90.00"))
    assert {"cgst", "sgst"} <= set(failed_fields(extraction))


def test_sgst_differs_from_cgst_fails() -> None:
    assert "sgst" in failed_fields(make_extraction(sgst=Decimal("94.00")))


def test_igst_charged_inside_one_state_fails() -> None:
    assert "igst" in failed_fields(make_extraction(igst=Decimal("190.00")))


def test_igst_wrong_amount_across_states_fails() -> None:
    extraction = make_other_state_extraction(igst=Decimal("180.00"))
    assert "igst" in failed_fields(extraction, OTHER_STATE_TEXT)


def test_cgst_charged_across_states_fails() -> None:
    extraction = make_other_state_extraction(cgst=Decimal("95.00"), sgst=Decimal("95.00"))
    assert {"cgst", "sgst"} <= set(failed_fields(extraction, OTHER_STATE_TEXT))


def test_grand_total_not_sum_fails() -> None:
    assert "grand_total" in failed_fields(make_extraction(grand_total=Decimal("1300.00")))


def test_amount_right_by_rules_but_not_printed_fails() -> None:
    text = SAME_STATE_TEXT.replace("Grand Total: 1,390.00", "Grand Total: see attached")
    assert failed_fields(make_extraction(), text) == ["grand_total"]


def test_small_rounding_difference_passes() -> None:
    text = SAME_STATE_TEXT.replace("CGST: 95.00\nSGST: 95.00", "CGST: 95.40\nSGST: 95.40")
    text = text.replace("1,390.00", "1,390.80")
    extraction = make_extraction(
        cgst=Decimal("95.40"), sgst=Decimal("95.40"), grand_total=Decimal("1390.80")
    )
    assert failed_fields(extraction, text) == []


def test_unparseable_reply_fails_every_field() -> None:
    results = JOB.check_reply("Sorry, I cannot read this invoice.", SAME_STATE_TEXT)
    assert len(results) == len(JOB.fields)
    assert not any(result.passed for result in results)
    assert "no JSON object" in results[0].reason


def test_valid_reply_is_checked() -> None:
    reply = make_extraction().model_dump_json()
    results = JOB.check_reply(f"```json\n{reply}\n```", SAME_STATE_TEXT)
    assert all(result.passed for result in results)


def test_numbers_in_text_reads_indian_grouping_and_csv() -> None:
    numbers = numbers_in_text("Total ₹1,18,000.00; row: tea,0902,4,18,4500.00")
    assert Decimal("118000.00") in numbers
    assert Decimal("4500.00") in numbers
    assert Decimal("18") in numbers
