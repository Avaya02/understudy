"""Invoice styles from "new suppliers", used to test the improve loop.

generate never mixes these in by itself. The agent meets them with: understudy agent --layout L16.
They were written before any model was run on them.
"""

import random
from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal

from understudy.jobs.gst_invoice.layouts import (
    InvoiceDraft,
    buyer_gstin_text,
    indian,
    quantity_text,
    state_name,
    tax_lines,
    western,
)

CENT = Decimal("0.01")


def format_bilingual(draft: InvoiceDraft, rng: random.Random) -> str:
    """Hindi labels first, with only some of them repeated in English."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = ["कर बीजक / TAX INVOICE", f"विक्रेता: {draft.seller.name}", draft.seller.address]
    lines += [f"जीएसटीआईएन: {draft.seller.gstin}", ""]
    lines += [f"बीजक संख्या: {answer.invoice_number}", f"दिनांक: {answer.invoice_date:%d.%m.%Y}"]
    lines += [f"आपूर्ति का स्थान: {state_name(code)} ({code})", ""]
    lines += [f"क्रेता: {draft.buyer.name}", draft.buyer.address]
    lines += [f"जीएसटीआईएन: {buyer_gstin_text(draft.buyer, 'अपंजीकृत')}", ""]
    lines.append("क्र. | विवरण | एचएसएन | मात्रा | दर | कर % | मूल्य")
    for number, item in enumerate(answer.line_items, start=1):
        lines.append(
            f"{number} | {item.description} | {item.hsn_code} | {quantity_text(item.quantity)}"
            f" | {indian(item.unit_price)} | {item.gst_rate} | {indian(item.taxable_value)}"
        )
    lines += ["", f"कर योग्य मूल्य: ₹{indian(answer.taxable_total)}"]
    lines += tax_lines(answer, indian, show_zero=False)
    lines.append(f"कुल देय राशि: ₹{indian(answer.grand_total)}")
    return "\n".join(lines)


def format_revised(draft: InvoiceDraft, rng: random.Random) -> str:
    """A revised invoice, which prints the number and date of the one it replaces first."""
    answer = draft.answer
    code = answer.place_of_supply
    old_date = answer.invoice_date - timedelta(days=rng.randint(5, 40))
    old_number = f"INV/{rng.randint(1000, 9999)}"
    lines = ["REVISED TAX INVOICE", f"Replaces invoice {old_number} dated {old_date:%d/%m/%Y}", ""]
    lines += [f"{draft.seller.name}, {draft.seller.address}", f"GSTIN {draft.seller.gstin}"]
    lines += [f"Revised invoice {answer.invoice_number} dated {answer.invoice_date:%d/%m/%Y}", ""]
    lines += [f"Buyer: {draft.buyer.name}, {draft.buyer.address}"]
    lines += [f"GSTIN {buyer_gstin_text(draft.buyer, 'not available')}"]
    lines += [f"Supply to {state_name(code)}, state code {code}", ""]
    for item in answer.line_items:
        lines.append(f"{item.description} (HSN {item.hsn_code})")
        lines.append(
            f"  Qty {quantity_text(item.quantity)}  Rate {indian(item.unit_price)}"
            f"  GST {item.gst_rate}%  Value {indian(item.taxable_value)}"
        )
    lines += ["", f"Revised taxable value {indian(answer.taxable_total)}"]
    lines += tax_lines(answer, indian, show_zero=False)
    lines.append(f"Revised total {indian(answer.grand_total)}")
    return "\n".join(lines)


def format_discount(draft: InvoiceDraft, rng: random.Random) -> str:
    """A wholesale bill: list price and discount come before the net price that was charged."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = [f"{draft.seller.name} (GSTIN {draft.seller.gstin})", draft.seller.address, ""]
    lines += [f"Wholesale invoice {answer.invoice_number}    {answer.invoice_date:%d %B %Y}"]
    lines += [f"Party: {draft.buyer.name}, {draft.buyer.address}"]
    lines += [f"Party GSTIN: {buyer_gstin_text(draft.buyer, 'unregistered')}"]
    lines += [f"Place of supply: {code} {state_name(code)}", ""]
    lines.append("Particulars | HSN | List price | Disc % | Net price | Qty | GST % | Amount")
    for item in answer.line_items:
        discount = rng.choice([5, 10, 15, 20, 25])
        list_price = (item.unit_price * 100 / (100 - discount)).quantize(CENT)
        lines.append(
            f"{item.description} | {item.hsn_code} | {western(list_price)} | {discount}"
            f" | {western(item.unit_price)} | {quantity_text(item.quantity)} | {item.gst_rate}"
            f" | {western(item.taxable_value)}"
        )
    lines += ["", f"Amount after discount: {western(answer.taxable_total)}"]
    lines += tax_lines(answer, western, show_zero=False)
    lines.append(f"Bill total: {western(answer.grand_total)}")
    return "\n".join(lines)


def format_batch(draft: InvoiceDraft, rng: random.Random) -> str:
    """A distributor's bill: every line carries a batch number, an expiry month and an MRP."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = [draft.seller.name.upper(), f"{draft.seller.address}  GSTIN:{draft.seller.gstin}"]
    lines += [f"D.L. No. {rng.randint(10, 99)}B/{rng.randint(10000, 99999)}", ""]
    lines += [f"INVOICE {answer.invoice_number}  DT {answer.invoice_date:%d-%m-%Y}"]
    lines += [f"M/s {draft.buyer.name}, {draft.buyer.address}"]
    lines += [f"GSTIN:{buyer_gstin_text(draft.buyer, 'NA')}  POS:{code} {state_name(code)}", ""]
    for number, item in enumerate(answer.line_items, start=1):
        batch = f"B{rng.randint(1000, 9999)}{rng.choice('ACEK')}"
        mrp = (item.unit_price * Decimal("1.4")).quantize(CENT)
        lines.append(
            f"{number}  {item.description}  Batch {batch}  Exp {rng.randint(1, 12):02d}/28"
        )
        lines.append(
            f"   HSN {item.hsn_code}  MRP {western(mrp)}  Rate {western(item.unit_price)}"
            f"  Qty {quantity_text(item.quantity)}  GST {item.gst_rate}%"
            f"  Amt {western(item.taxable_value)}"
        )
    lines += ["", f"TAXABLE {western(answer.taxable_total)}"]
    lines += tax_lines(answer, western, show_zero=True)
    lines.append(f"NET PAYABLE {western(answer.grand_total)}")
    return "\n".join(lines)


NEW_FORMATS: dict[str, Callable[[InvoiceDraft, random.Random], str]] = {
    "L16": format_bilingual,
    "L17": format_revised,
    "L18": format_discount,
    "L19": format_batch,
}
