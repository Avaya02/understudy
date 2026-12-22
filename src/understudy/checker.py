"""Label-free checks: judge an extraction using only the invoice text and GST rules."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from understudy.invoices.gstin import STATE_CODES, find_gstins, is_valid_gstin
from understudy.models.base import ModelError
from understudy.models.prompts import parse_extraction
from understudy.schemas import CheckResult, Extraction

FIELDS = list(Extraction.model_fields)
FIRST_GST_DATE = date(2017, 7, 1)
TOTAL_TOLERANCE = Decimal("1.00")
LINE_TOLERANCE = Decimal("0.05")
VALID_GST_RATES = {Decimal(rate) for rate in ["0", "0.25", "3", "5", "12", "18", "28", "40"]}
DATE_FORMATS = ["%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d.%m.%Y", "%d %B %Y", "%d-%m-%Y"]
DATE_FORMATS += ["%d %b %Y", "%b %d, %Y", "%B %d, %Y"]
NUMBER_PATTERN = re.compile(r"\d[\d,]*(?:\.\d+)?")
# CGST Rule 46(b): at most 16 characters, only letters, digits, hyphen and slash.
INVOICE_NUMBER_PATTERN = re.compile(r"[A-Za-z0-9/-]{1,16}")


def make_result(field: str, problems: list[str]) -> CheckResult:
    """Pass when there are no problems; otherwise list them as the reason."""
    return CheckResult(field=field, passed=not problems, reason="; ".join(problems))


def printed_as_token(value: str, text: str) -> bool:
    """True when value appears whole, so a dropped leading zero ("902" for "0902") is caught."""
    pattern = r"(?<![0-9A-Za-z/-])" + re.escape(value) + r"(?![0-9A-Za-z/-])"
    return re.search(pattern, text) is not None


def numbers_in_text(text: str) -> set[Decimal]:
    """Every number printed in the text, with grouping commas removed."""
    numbers = set()
    for match in NUMBER_PATTERN.findall(text):
        # "1,18,000.00" is one number, but in CSV "18,4500.00" is two, so keep both readings.
        pieces = [match.replace(",", "")] + match.split(",")
        for piece in pieces:
            try:
                numbers.add(Decimal(piece))
            except InvalidOperation:
                continue
    return numbers


def date_in_text(value: date, text: str) -> bool:
    """True when the date is printed in the text in any common format."""
    lowered = text.lower()
    candidates = [value.strftime(pattern).lower() for pattern in DATE_FORMATS]
    candidates.append(f"{value.day} {value:%B %Y}".lower())
    return any(candidate in lowered for candidate in candidates)


def close_to(actual: Decimal, expected: Decimal, tolerance: Decimal) -> bool:
    """True when two amounts differ by no more than the tolerance."""
    return abs(actual - expected) <= tolerance


def check_invoice_number(extraction: Extraction, text: str) -> CheckResult:
    """The invoice number must follow CGST Rule 46, must not be a GSTIN, and must be printed."""
    number = extraction.invoice_number
    if not number.strip():
        return make_result("invoice_number", ["empty"])
    problems = []
    if not INVOICE_NUMBER_PATTERN.fullmatch(number):
        problems.append("breaks CGST Rule 46: up to 16 letters, digits, '-' or '/'")
    if is_valid_gstin(number):
        problems.append("is a GSTIN, not an invoice number")
    if not printed_as_token(number, text):
        problems.append("not found in the text")
    return make_result("invoice_number", problems)


def check_invoice_date(extraction: Extraction, text: str, today: date) -> CheckResult:
    """The date must fall in the GST era, not be in the future, and be printed."""
    value = extraction.invoice_date
    problems = []
    if value < FIRST_GST_DATE:
        problems.append("before GST began on 2017-07-01")
    if value > today:
        problems.append("in the future")
    if not date_in_text(value, text):
        problems.append("not found in the text in any known format")
    return make_result("invoice_date", problems)


def check_seller_gstin(extraction: Extraction, text: str) -> CheckResult:
    """The seller GSTIN must be valid and printed."""
    problems = []
    if not is_valid_gstin(extraction.seller_gstin):
        problems.append("fails the GSTIN format or check character")
    if extraction.seller_gstin not in text:
        problems.append("not found in the text")
    return make_result("seller_gstin", problems)


def check_buyer_gstin(extraction: Extraction, text: str) -> CheckResult:
    """A buyer GSTIN must be valid, printed and differ from the seller; null needs none printed."""
    value = extraction.buyer_gstin
    problems = []
    if value is None:
        other_gstins = [gstin for gstin in find_gstins(text) if gstin != extraction.seller_gstin]
        if other_gstins:
            problems.append("null, but the text shows another GSTIN")
        return make_result("buyer_gstin", problems)
    if not is_valid_gstin(value):
        problems.append("fails the GSTIN format or check character")
    if value not in text:
        problems.append("not found in the text")
    if value == extraction.seller_gstin:
        problems.append("same as the seller GSTIN")
    return make_result("buyer_gstin", problems)


def check_place_of_supply(extraction: Extraction, text: str) -> CheckResult:
    """The place of supply must be a real state code whose name or code is printed."""
    code = extraction.place_of_supply
    problems = []
    if code not in STATE_CODES:
        problems.append(f"'{code}' is not a GST state code")
    elif STATE_CODES[code].lower() not in text.lower() and not printed_as_token(code, text):
        problems.append(f"neither {STATE_CODES[code]} nor code {code} is printed")
    return make_result("place_of_supply", problems)


def description_problems(description: str, hsn_code: str, text: str) -> list[str]:
    """A description must be printed, and printed in full: "Rice" fails for "Rice 25 kg bag"."""
    words = [re.escape(word) for word in description.split()]
    if not words:
        return ["description is empty"]
    # After the words, capture a next word that is only one space away.
    pattern = r"(?<![0-9A-Za-z])" + r"\s+".join(words) + r"(?![0-9A-Za-z])(?: ([0-9A-Za-z]+))?"
    next_words = re.findall(pattern, text, flags=re.IGNORECASE)
    if not next_words:
        return ["description not found"]
    if any(word in ("", hsn_code) for word in next_words):
        return []
    return ["description is cut short"]


def check_line_items(extraction: Extraction, text: str, numbers: set[Decimal]) -> CheckResult:
    """Each line needs a printed name and HSN code, a real rate, and quantity x price = value."""
    problems = []
    if not extraction.line_items:
        problems.append("no line items")
    for number, item in enumerate(extraction.line_items, start=1):
        if item.hsn_code in item.description:
            problems.append(f"line {number}: description contains the HSN code")
        for problem in description_problems(item.description, item.hsn_code, text):
            problems.append(f"line {number}: {problem}")
        if not printed_as_token(item.hsn_code, text):
            problems.append(f"line {number}: HSN {item.hsn_code} not found")
        if item.gst_rate not in VALID_GST_RATES:
            problems.append(f"line {number}: {item.gst_rate}% is not a GST rate")
        if not close_to(item.quantity * item.unit_price, item.taxable_value, LINE_TOLERANCE):
            problems.append(f"line {number}: quantity x price does not equal taxable value")
        if item.taxable_value not in numbers:
            problems.append(f"line {number}: taxable value not found in the text")
    return make_result("line_items", problems)


def expected_taxes(extraction: Extraction) -> tuple[Decimal, Decimal]:
    """Return (half tax for CGST and SGST each, full tax for IGST) from the line items."""
    full_tax = sum(
        (item.taxable_value * item.gst_rate / 100 for item in extraction.line_items),
        Decimal("0"),
    )
    return full_tax / 2, full_tax


def is_same_state(extraction: Extraction) -> bool:
    """Supply inside the seller's state means CGST + SGST; across states means IGST."""
    return extraction.seller_gstin[:2] == extraction.place_of_supply


def check_amount(
    field: str, actual: Decimal, expected: Decimal, numbers: set[Decimal]
) -> CheckResult:
    """An amount must match what the rules expect, and be printed when it is not zero."""
    problems = []
    if not close_to(actual, expected, TOTAL_TOLERANCE):
        problems.append(f"expected about {expected:.2f} from the rules, got {actual}")
    if actual != 0 and actual not in numbers:
        problems.append("not found in the text")
    return make_result(field, problems)


def check_taxes(extraction: Extraction, numbers: set[Decimal]) -> list[CheckResult]:
    """CGST = SGST = half the tax inside a state; IGST = the full tax across states."""
    half_tax, full_tax = expected_taxes(extraction)
    zero = Decimal("0")
    if is_same_state(extraction):
        expected_cgst, expected_igst = half_tax, zero
    else:
        expected_cgst, expected_igst = zero, full_tax
    cgst_result = check_amount("cgst", extraction.cgst, expected_cgst, numbers)
    sgst_result = check_amount("sgst", extraction.sgst, expected_cgst, numbers)
    if extraction.cgst != extraction.sgst:
        problems = [sgst_result.reason] if sgst_result.reason else []
        sgst_result = make_result("sgst", problems + ["differs from CGST"])
    igst_result = check_amount("igst", extraction.igst, expected_igst, numbers)
    return [cgst_result, sgst_result, igst_result]


def check_extraction(extraction: Extraction, text: str, today: date) -> list[CheckResult]:
    """Run every rule and return one result per field, in schema order."""
    numbers = numbers_in_text(text)
    line_total = sum((item.taxable_value for item in extraction.line_items), Decimal("0"))
    taxes_total = extraction.cgst + extraction.sgst + extraction.igst
    return [
        check_invoice_number(extraction, text),
        check_invoice_date(extraction, text, today),
        check_seller_gstin(extraction, text),
        check_buyer_gstin(extraction, text),
        check_place_of_supply(extraction, text),
        check_line_items(extraction, text, numbers),
        check_amount("taxable_total", extraction.taxable_total, line_total, numbers),
        *check_taxes(extraction, numbers),
        check_amount(
            "grand_total", extraction.grand_total, extraction.taxable_total + taxes_total, numbers
        ),
    ]


def check_reply(reply_text: str, text: str, today: date | None = None) -> list[CheckResult]:
    """Parse a model's reply and check it. An unparseable reply fails every field."""
    try:
        extraction = parse_extraction(reply_text)
    except ModelError as error:
        reason = str(error).splitlines()[0]
        return [CheckResult(field=field, passed=False, reason=reason) for field in FIELDS]
    return check_extraction(extraction, text, today or date.today())
