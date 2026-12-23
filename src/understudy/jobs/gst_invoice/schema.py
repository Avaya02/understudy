"""The answer's shape: the fields to pull out of one GST invoice."""

from datetime import date
from decimal import Decimal

from pydantic import Field

from understudy.schemas import Example, StrictModel


class LineItem(StrictModel):
    """One row of goods or services on an invoice."""

    description: str
    hsn_code: str  # a string, not a number: codes can start with 0
    quantity: Decimal
    unit_price: Decimal
    gst_rate: Decimal = Field(description="GST rate as a percentage, e.g. 18 for 18%")
    taxable_value: Decimal


class Extraction(StrictModel):
    """The fields pulled out of one GST invoice. Money is Decimal, never float."""

    invoice_number: str
    invoice_date: date
    seller_gstin: str
    buyer_gstin: str | None = Field(description="null when the invoice shows no buyer GSTIN")
    place_of_supply: str = Field(description="Two-digit GST state code, e.g. 27 for Maharashtra")
    line_items: list[LineItem]
    taxable_total: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    grand_total: Decimal


# One invoice and its answer key.
Invoice = Example[Extraction]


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


def same_value(field_name: str, predicted: object, expected: object) -> bool:
    """Compare one field with the answer key. Line items are compared one by one, in order."""
    if field_name != "line_items":
        return predicted == expected
    if len(predicted) != len(expected):
        return False
    return all(same_line_item(p, e) for p, e in zip(predicted, expected, strict=True))
