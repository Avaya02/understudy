"""The rules-only baseline: regular expressions written for the training layouts.

It answers through the same interface as a model, so eval treats it like any other row.
"""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from understudy.invoices.gstin import STATE_CODES, find_gstins
from understudy.models.base import ModelResponse
from understudy.schemas import Extraction, LineItem

NUMBER = r"([\d,]+\.\d{2})"
INVOICE_NUMBER_PATTERN = re.compile(
    r"(?:Invoice No\.|Invoice Number|INV NO|Bill No|Invoice Ref|invoice_no|Invoice #|Invoice)"
    r"\s*[:|]?\s*([A-Z0-9][A-Z0-9/\-]*)",
    re.IGNORECASE,
)
DATE_PATTERNS = [
    (re.compile(r"\b(\d{2}/\d{2}/\d{4})\b"), "%d/%m/%Y"),
    (re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"), "%Y-%m-%d"),
    (re.compile(r"\b(\d{2}-[A-Za-z]{3}-\d{4})\b"), "%d-%b-%Y"),
    (re.compile(r"\b(\d{2}\.\d{2}\.\d{4})\b"), "%d.%m.%Y"),
    (re.compile(r"\b(\d{2}-\d{2}-\d{4})\b"), "%d-%m-%Y"),
    (re.compile(r"\b(\d{1,2} [A-Z][a-z]+ \d{4})\b"), "%d %B %Y"),
    (re.compile(r"\b(\d{2} [A-Z][a-z]{2} \d{4})\b"), "%d %b %Y"),
]
TOTAL_LABELS = r"(?:Grand Total|Total Payable|NET AMOUNT|Invoice total|grand_total|Amount due"
TOTAL_LABELS += r"|Invoice Value|TOTAL)"
TAXABLE_LABELS = r"(?:Taxable Value|Taxable Total|TAXABLE AMT|Sub Total|Value of supply"
TAXABLE_LABELS += r"|taxable_total|Taxable|Total Taxable)"
PIPE_ROW = re.compile(
    r"^\d+ \| (.+?) \| (\d{4,8}) \| ([\d.]+) \| ([\d,.]+) \| (\d+)% \| ([\d,.]+)$"
)
EMPTY_DATE = date(1970, 1, 1)


def to_decimal(text: str) -> Decimal:
    """Parse '1,18,000.00' as a number; anything unreadable becomes 0."""
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return Decimal("0")


def find_amount(label_pattern: str, text: str) -> Decimal:
    """Return the first amount printed after a label, or 0."""
    match = re.search(label_pattern + r"\W*(?:Rs\.?|INR|₹)?\s*" + NUMBER, text, re.IGNORECASE)
    return to_decimal(match.group(1)) if match else Decimal("0")


def find_date(text: str) -> date:
    """Return the first date in a known format, or 1970-01-01."""
    for pattern, date_format in DATE_PATTERNS:
        for match in pattern.findall(text):
            try:
                return datetime.strptime(match, date_format).date()
            except ValueError:
                continue
    return EMPTY_DATE


def find_place_of_supply(text: str, seller_gstin: str) -> str:
    """Look for a state code after a supply label, then for a state name, else the seller's."""
    match = re.search(r"(?:Place of Supply|POS|pos_state_code|State Code)\D{0,25}(\d{2})", text)
    if match and match.group(1) in STATE_CODES:
        return match.group(1)
    supply_line = re.search(r"(?:Place of Supply|Supply State)\s*:\s*(.+)", text)
    if supply_line:
        for code, name in STATE_CODES.items():
            if name.lower() in supply_line.group(1).lower():
                return code
    return seller_gstin[:2]


def find_line_items(text: str) -> list[LineItem]:
    """Read pipe-table rows like the classic layout's; other layouts get no lines."""
    items = []
    for line in text.splitlines():
        match = PIPE_ROW.match(line.strip())
        if match:
            items.append(
                LineItem(
                    description=match.group(1),
                    hsn_code=match.group(2),
                    quantity=to_decimal(match.group(3)),
                    unit_price=to_decimal(match.group(4)),
                    gst_rate=to_decimal(match.group(5)),
                    taxable_value=to_decimal(match.group(6)),
                )
            )
    return items


def extract_with_rules(text: str) -> Extraction:
    """Fill every field the rules can find; the rest get empty values and score as wrong."""
    gstins = find_gstins(text)
    seller_gstin = gstins[0] if gstins else ""
    number_match = INVOICE_NUMBER_PATTERN.search(text)
    return Extraction(
        invoice_number=number_match.group(1) if number_match else "",
        invoice_date=find_date(text),
        seller_gstin=seller_gstin,
        buyer_gstin=gstins[1] if len(gstins) > 1 else None,
        place_of_supply=find_place_of_supply(text, seller_gstin),
        line_items=find_line_items(text),
        taxable_total=find_amount(TAXABLE_LABELS, text),
        cgst=find_amount(r"CGST", text),
        sgst=find_amount(r"SGST", text),
        igst=find_amount(r"IGST", text),
        grand_total=find_amount(TOTAL_LABELS, text),
    )


class RegexClient:
    """Wraps the rules in the ModelClient interface."""

    def __init__(self, name: str) -> None:
        self.name = name

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """Ignore the system prompt and run the rules on the invoice text."""
        invoice_text = user_prompt.split("\n\n", 1)[-1]
        extraction = extract_with_rules(invoice_text)
        return ModelResponse(
            text=extraction.model_dump_json(),
            input_tokens=0,
            output_tokens=0,
            latency_ms=0,
            cost_usd=0.0,
        )
