"""Text layouts: 15 ways to print the same invoice. understudy.toml says which are held out."""

import random
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from understudy.jobs.gst_invoice.gstin import STATE_CODES
from understudy.jobs.gst_invoice.schema import Extraction


@dataclass(frozen=True)
class Party:
    """A seller or buyer as printed on the invoice."""

    name: str
    address: str
    state_code: str
    gstin: str | None


@dataclass(frozen=True)
class InvoiceDraft:
    """Everything a layout needs to print one invoice."""

    seller: Party
    buyer: Party
    answer: Extraction


def indian(amount: Decimal) -> str:
    """Format with Indian digit grouping, e.g. 1,18,000.00."""
    whole, fraction = f"{amount:.2f}".split(".")
    if len(whole) <= 3:
        return f"{whole}.{fraction}"
    head = whole[:-3]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    groups.insert(0, head)
    return ",".join(groups) + "," + whole[-3:] + "." + fraction


def western(amount: Decimal) -> str:
    """Format with Western digit grouping, e.g. 118,000.00."""
    return f"{amount:,.2f}"


def plain(amount: Decimal) -> str:
    """Format with no grouping, e.g. 118000.00."""
    return f"{amount:.2f}"


def quantity_text(quantity: Decimal) -> str:
    """Print 12 as 12 and 12.50 as 12.5."""
    if quantity == quantity.to_integral_value():
        return str(int(quantity))
    return format(quantity.normalize(), "f")


def state_name(code: str) -> str:
    """Return the state's name for a two-digit code."""
    return STATE_CODES[code]


def tax_lines(answer: Extraction, money: Callable[[Decimal], str], show_zero: bool) -> list[str]:
    """Return 'CGST: 90.00' style lines, skipping taxes that are zero unless asked."""
    lines = []
    for label, amount in [("CGST", answer.cgst), ("SGST", answer.sgst), ("IGST", answer.igst)]:
        if amount != 0 or show_zero:
            lines.append(f"{label}: {money(amount)}")
    return lines


def buyer_gstin_text(party: Party, missing_text: str) -> str:
    """Return the buyer's GSTIN, or the layout's wording for an unregistered buyer."""
    return party.gstin if party.gstin else missing_text


def random_irn(rng: random.Random) -> str:
    """Return a made-up IRN: the 64-character code the tax portal gives every e-invoice."""
    return "".join(rng.choice("0123456789abcdef") for _ in range(64))


def layout_classic(draft: InvoiceDraft, rng: random.Random) -> str:
    """A classic tax invoice with a pipe table and rupee amounts."""
    answer = draft.answer
    lines = ["TAX INVOICE", draft.seller.name, draft.seller.address]
    lines += [f"GSTIN: {draft.seller.gstin}", ""]
    lines += [f"Invoice No.: {answer.invoice_number}", f"Date: {answer.invoice_date:%d/%m/%Y}"]
    code = answer.place_of_supply
    lines += [f"Place of Supply: {code}-{state_name(code)}", "", "Bill To:"]
    lines += [draft.buyer.name, draft.buyer.address]
    lines += [f"GSTIN: {buyer_gstin_text(draft.buyer, 'Unregistered')}", ""]
    lines.append("Sr | Description | HSN | Qty | Rate | GST % | Amount")
    for number, item in enumerate(answer.line_items, start=1):
        lines.append(
            f"{number} | {item.description} | {item.hsn_code} | {quantity_text(item.quantity)}"
            f" | {indian(item.unit_price)} | {item.gst_rate}% | {indian(item.taxable_value)}"
        )
    lines += ["", f"Taxable Value: ₹{indian(answer.taxable_total)}"]
    lines += tax_lines(answer, indian, show_zero=False)
    lines.append(f"Grand Total: ₹{indian(answer.grand_total)}")
    return "\n".join(lines)


def layout_key_value(draft: InvoiceDraft, rng: random.Random) -> str:
    """One field per line, ISO dates and plain numbers."""
    answer = draft.answer
    lines = [
        f"Invoice Number: {answer.invoice_number}",
        f"Invoice Date: {answer.invoice_date:%Y-%m-%d}",
        f"Seller: {draft.seller.name}, {draft.seller.address}",
        f"Seller GSTIN: {draft.seller.gstin}",
        f"Buyer: {draft.buyer.name}, {draft.buyer.address}",
        f"Buyer GSTIN: {buyer_gstin_text(draft.buyer, 'N/A')}",
        f"Place of Supply (State Code): {answer.place_of_supply}",
        "Items:",
    ]
    for number, item in enumerate(answer.line_items, start=1):
        lines.append(
            f"  {number}. {item.description} (HSN {item.hsn_code}) - "
            f"{quantity_text(item.quantity)} x {plain(item.unit_price)} @ {item.gst_rate}% "
            f"= {plain(item.taxable_value)}"
        )
    lines.append(f"Taxable Total: {plain(answer.taxable_total)}")
    lines += tax_lines(answer, plain, show_zero=True)
    lines.append(f"Total Payable: {plain(answer.grand_total)}")
    return "\n".join(lines)


def layout_erp(draft: InvoiceDraft, rng: random.Random) -> str:
    """An uppercase ERP printout with fixed-width columns."""
    answer = draft.answer
    code = answer.place_of_supply
    rule = "-" * 80
    lines = [draft.seller.name.upper(), draft.seller.address.upper()]
    lines += [f"GSTIN NO : {draft.seller.gstin}", rule]
    lines.append(f"INV NO : {answer.invoice_number:<20} INV DT : {answer.invoice_date:%d-%b-%Y}")
    lines += [f"PARTY  : {draft.buyer.name.upper()}", f"ADDR   : {draft.buyer.address.upper()}"]
    lines.append(f"PARTY GSTIN : {buyer_gstin_text(draft.buyer, 'NOT REGISTERED')}")
    lines += [f"PLACE OF SUPPLY : {code} - {state_name(code).upper()}", rule]
    lines.append(f"{'ITEM':<32}{'HSN':<10}{'QTY':>6}{'RATE':>12}{'GST%':>6}{'VALUE':>14}")
    for item in answer.line_items:
        lines.append(
            f"{item.description.upper():<32}{item.hsn_code:<10}"
            f"{quantity_text(item.quantity):>6}{western(item.unit_price):>12}"
            f"{str(item.gst_rate):>6}{western(item.taxable_value):>14}"
        )
    lines += [rule, f"{'TAXABLE AMT':<66}{western(answer.taxable_total):>14}"]
    for label, amount in [("CGST", answer.cgst), ("SGST", answer.sgst), ("IGST", answer.igst)]:
        lines.append(f"{label:<66}{western(amount):>14}")
    lines.append(f"{'NET AMOUNT':<66}{western(answer.grand_total):>14}")
    return "\n".join(lines)


def layout_receipt(draft: InvoiceDraft, rng: random.Random) -> str:
    """A narrow shop receipt with items over two lines."""
    answer = draft.answer
    lines = [f"*** {draft.seller.name} ***", draft.seller.address]
    lines += [f"GST No: {draft.seller.gstin}", "=" * 36]
    lines += [f"Bill No: {answer.invoice_number}", f"Dt: {answer.invoice_date:%d.%m.%Y}"]
    lines += [f"Customer: {draft.buyer.name}"]
    if draft.buyer.gstin:
        lines.append(f"Cust GST No: {draft.buyer.gstin}")
    lines += [f"Supply State: {state_name(answer.place_of_supply)}", "-" * 36]
    for item in answer.line_items:
        lines.append(f"{item.description} [{item.hsn_code}] GST {item.gst_rate}%")
        lines.append(
            f"   {quantity_text(item.quantity)} @ Rs.{plain(item.unit_price)}"
            f"   Rs.{plain(item.taxable_value)}"
        )
    lines += ["-" * 36, f"Sub Total   Rs.{plain(answer.taxable_total)}"]
    for line in tax_lines(answer, plain, show_zero=False):
        lines.append(line.replace(": ", "   Rs."))
    lines += [f"TOTAL       Rs.{plain(answer.grand_total)}", "Thank you! Visit again."]
    return "\n".join(lines)


def layout_service(draft: InvoiceDraft, rng: random.Random) -> str:
    """A services-style invoice with GSTIN/UIN labels and Rs. amounts."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = [
        "INVOICE",
        f"Supplier: {draft.seller.name}",
        f"Supplier GSTIN/UIN: {draft.seller.gstin}",
    ]
    lines += [f"Recipient: {draft.buyer.name}, {draft.buyer.address}"]
    lines.append(f"Recipient GSTIN/UIN: {buyer_gstin_text(draft.buyer, 'Not applicable (B2C)')}")
    lines += [f"Invoice Ref: {answer.invoice_number}"]
    lines.append(f"Issued on: {answer.invoice_date.day:02d} {answer.invoice_date:%B %Y}")
    lines += [f"Place of Supply: {state_name(code)} ({code})", ""]
    for item in answer.line_items:
        lines.append(f"- {item.description}; SAC/HSN {item.hsn_code}")
        lines.append(
            f"  Qty {quantity_text(item.quantity)}, Rate Rs. {indian(item.unit_price)}, "
            f"Tax {item.gst_rate}%, Value Rs. {indian(item.taxable_value)}"
        )
    lines += ["", f"Value of supply: Rs. {indian(answer.taxable_total)}"]
    lines += [line.replace(": ", ": Rs. ") for line in tax_lines(answer, indian, show_zero=True)]
    lines.append(f"Invoice total: Rs. {indian(answer.grand_total)}")
    return "\n".join(lines)


def layout_csv(draft: InvoiceDraft, rng: random.Random) -> str:
    """Header fields, then the items as CSV rows."""
    answer = draft.answer
    lines = [
        f"seller_name: {draft.seller.name}",
        f"seller_gstin: {draft.seller.gstin}",
        f"buyer_name: {draft.buyer.name}",
        f"buyer_gstin: {buyer_gstin_text(draft.buyer, '')}",
        f"invoice_no: {answer.invoice_number}",
        f"invoice_date: {answer.invoice_date:%d-%m-%Y}",
        f"pos_state_code: {answer.place_of_supply}",
        "",
        "item,hsn,qty,unit_price,gst_rate,taxable_value",
    ]
    for item in answer.line_items:
        lines.append(
            f"{item.description},{item.hsn_code},{quantity_text(item.quantity)},"
            f"{plain(item.unit_price)},{item.gst_rate},{plain(item.taxable_value)}"
        )
    lines += ["", f"taxable_total: {plain(answer.taxable_total)}"]
    lines += [line.lower() for line in tax_lines(answer, plain, show_zero=True)]
    lines.append(f"grand_total: {plain(answer.grand_total)}")
    return "\n".join(lines)


def layout_markdown(draft: InvoiceDraft, rng: random.Random) -> str:
    """Markdown headings and tables, as exported from a web tool."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = [f"# {draft.seller.name}", f"GSTIN {draft.seller.gstin} | {draft.seller.address}", ""]
    lines += ["## Tax Invoice", "| Field | Value |", "|---|---|"]
    lines += [f"| Invoice # | {answer.invoice_number} |"]
    lines += [f"| Date | {answer.invoice_date:%d %b %Y} |"]
    lines += [f"| Billed to | {draft.buyer.name} |"]
    lines += [f"| Buyer GSTIN | {buyer_gstin_text(draft.buyer, '-')} |"]
    lines += [f"| Place of supply | {code} ({state_name(code)}) |", ""]
    lines += ["| Item | HSN | Qty | Price | GST | Taxable |", "|---|---|---|---|---|---|"]
    for item in answer.line_items:
        lines.append(
            f"| {item.description} | {item.hsn_code} | {quantity_text(item.quantity)} | "
            f"{western(item.unit_price)} | {item.gst_rate}% | {western(item.taxable_value)} |"
        )
    lines += ["", f"**Taxable:** {western(answer.taxable_total)}  "]
    lines += [f"**{line.replace(': ', ':** ')}  " for line in tax_lines(answer, western, False)]
    lines.append(f"**Amount due:** {western(answer.grand_total)}")
    return "\n".join(lines)


def layout_letter(draft: InvoiceDraft, rng: random.Random) -> str:
    """Prose, as in an invoice pasted into an email."""
    answer = draft.answer
    invoice_date = answer.invoice_date
    buyer_part = f" (GSTIN {draft.buyer.gstin})" if draft.buyer.gstin else ""
    lines = [
        f"Dear {draft.buyer.name}{buyer_part},",
        "",
        f"Please find our invoice {answer.invoice_number} dated "
        f"{invoice_date.day} {invoice_date:%B %Y} from {draft.seller.name} "
        f"(GSTIN {draft.seller.gstin}), {draft.seller.address}.",
        f"Place of supply: {state_name(answer.place_of_supply)}, "
        f"state code {answer.place_of_supply}.",
        "",
        "Items supplied:",
    ]
    for item in answer.line_items:
        lines.append(
            f"- {quantity_text(item.quantity)} units of {item.description} (HSN {item.hsn_code}) "
            f"at {indian(item.unit_price)} each, GST {item.gst_rate}%, "
            f"taxable value {indian(item.taxable_value)}."
        )
    taxes = ", ".join(tax_lines(answer, indian, show_zero=False))
    lines += ["", f"Taxable value {indian(answer.taxable_total)}; {taxes}."]
    lines += [f"The total amount payable is Rs {indian(answer.grand_total)}.", ""]
    lines += ["Regards,", "Accounts Team", draft.seller.name]
    return "\n".join(lines)


def layout_tax_breakup(draft: InvoiceDraft, rng: random.Random) -> str:
    """Items, then a GST breakup table by rate, as many accounting tools print."""
    answer = draft.answer
    lines = [f"{draft.seller.name} | GSTIN: {draft.seller.gstin}", draft.seller.address, ""]
    lines += [f"Invoice: {answer.invoice_number}    Date: {answer.invoice_date:%d/%m/%Y}"]
    lines += [f"Buyer: {draft.buyer.name} | GSTIN: {buyer_gstin_text(draft.buyer, 'NA')}"]
    lines += [f"POS: {answer.place_of_supply}", "", "Description | HSN | Qty | Rate | Amount"]
    for item in answer.line_items:
        lines.append(
            f"{item.description} | {item.hsn_code} | {quantity_text(item.quantity)} | "
            f"{indian(item.unit_price)} | {indian(item.taxable_value)}"
        )
    lines += ["", "GST Rate | Taxable | Tax"]
    rates = sorted({item.gst_rate for item in answer.line_items})
    for rate in rates:
        taxable = sum(item.taxable_value for item in answer.line_items if item.gst_rate == rate)
        lines.append(f"{rate}% | {indian(taxable)} | {indian(taxable * rate / 100)}")
    lines += ["", f"Total Taxable: {indian(answer.taxable_total)}"]
    lines += tax_lines(answer, indian, show_zero=False)
    lines.append(f"Invoice Value: {indian(answer.grand_total)}")
    return "\n".join(lines)


def layout_consignee_first(draft: InvoiceDraft, rng: random.Random) -> str:
    """Buyer first, month-name dates and INR amounts."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = ["Consignee (Ship to / Bill to)", draft.buyer.name, draft.buyer.address]
    lines += [f"GSTIN/UIN: {buyer_gstin_text(draft.buyer, 'URP')}", ""]
    lines += ["Supplier", draft.seller.name, draft.seller.address]
    lines += [f"GSTIN/UIN: {draft.seller.gstin}", ""]
    lines += [f"Voucher No. {answer.invoice_number}, dated {answer.invoice_date:%b %d, %Y}"]
    lines += [f"Place of Supply: {state_name(code)}, Code {code}", ""]
    for number, item in enumerate(answer.line_items, start=1):
        lines.append(f"{number}) {item.description}")
        lines.append(
            f"   HSN/SAC {item.hsn_code} | {quantity_text(item.quantity)} Nos | "
            f"INR {indian(item.unit_price)}/unit | GST {item.gst_rate}% | "
            f"INR {indian(item.taxable_value)}"
        )
    lines += ["", f"Assessable value: INR {indian(answer.taxable_total)}"]
    lines += [f"{line} INR" for line in tax_lines(answer, indian, show_zero=False)]
    lines.append(f"Total Invoice Amount: INR {indian(answer.grand_total)}")
    return "\n".join(lines)


def layout_einvoice(draft: InvoiceDraft, rng: random.Random) -> str:
    """An e-invoice print with IRN, acknowledgement and bank-detail noise."""
    answer = draft.answer
    irn = random_irn(rng)
    lines = ["e-Invoice", f"IRN: {irn}"]
    lines += [f"Ack No.: {rng.randint(10**14, 10**15 - 1)}", ""]
    lines += [f"1. Supplier: {draft.seller.name}", f"   GSTIN {draft.seller.gstin}"]
    lines += [f"2. Recipient: {draft.buyer.name}"]
    lines += [f"   GSTIN {buyer_gstin_text(draft.buyer, '(none)')}"]
    lines += [f"   State code {answer.place_of_supply}"]
    lines += [f"3. Doc No.: {answer.invoice_number}  Doc Date: {answer.invoice_date:%d/%m/%Y}", ""]
    lines.append("Sl | Product | HSN | Qty | Unit Rate | Tax % | Assessable Value")
    for number, item in enumerate(answer.line_items, start=1):
        lines.append(
            f"{number} | {item.description} | {item.hsn_code} | {quantity_text(item.quantity)} | "
            f"{western(item.unit_price)} | {item.gst_rate} | {western(item.taxable_value)}"
        )
    lines += ["", f"Tax'ble Amt {western(answer.taxable_total)}"]
    lines.append(
        f"CGST Amt {western(answer.cgst)}  SGST Amt {western(answer.sgst)}  "
        f"IGST Amt {western(answer.igst)}"
    )
    lines.append(f"Total Inv. Value {western(answer.grand_total)}")
    lines.append(f"Bank: State Bank of India, A/c {rng.randint(10**10, 10**11 - 1)}")
    return "\n".join(lines)


def layout_compact(draft: InvoiceDraft, rng: random.Random) -> str:
    """One line per item with x and @, and a round-off line."""
    answer = draft.answer
    seller = draft.seller
    buyer_gstin = f" [{draft.buyer.gstin}]" if draft.buyer.gstin else ""
    lines = [f"{seller.name} [{seller.gstin}] -> {draft.buyer.name}{buyer_gstin}"]
    lines.append(
        f"#{answer.invoice_number} on {answer.invoice_date:%d-%m-%Y}, "
        f"supply to {answer.place_of_supply}/{state_name(answer.place_of_supply)}"
    )
    for item in answer.line_items:
        lines.append(
            f"{quantity_text(item.quantity)} x {item.description} [HSN {item.hsn_code}] "
            f"@ {plain(item.unit_price)} +{item.gst_rate}% GST = {plain(item.taxable_value)}"
        )
    lines += [f"Total items: {len(answer.line_items)}", f"Net: {plain(answer.taxable_total)}"]
    lines += [" | ".join(tax_lines(answer, plain, show_zero=False))]
    lines += ["Round off: 0.00", f"Grand total: {plain(answer.grand_total)}"]
    return "\n".join(lines)


def layout_delivery(draft: InvoiceDraft, rng: random.Random) -> str:
    """A delivery bill: the bill number sits beside three other ids, and amounts end in /-."""
    answer = draft.answer
    code = answer.place_of_supply
    vehicle = f"MH{rng.randint(10, 50)}AB{rng.randint(1000, 9999)}"
    lines = ["DELIVERY CUM INVOICE", f"From: {draft.seller.name}, {draft.seller.address}"]
    lines += [f"GST Regn: {draft.seller.gstin}"]
    lines += [f"PO Ref #{rng.randint(1000, 9999)} | E-way Bill {rng.randint(10**11, 10**12 - 1)}"]
    lines += [f"Bill #{answer.invoice_number} dated {answer.invoice_date:%d %b %Y}"]
    lines += [f"Vehicle {vehicle}", ""]
    lines += [f"Deliver to: {draft.buyer.name}, {draft.buyer.address}"]
    lines += [f"GST Regn: {buyer_gstin_text(draft.buyer, 'not registered')}"]
    lines += [f"State of supply: {state_name(code)} ({code})", ""]
    for item in answer.line_items:
        lines.append(
            f"* {item.description} / {item.hsn_code} / {quantity_text(item.quantity)} units"
            f" / Rs {indian(item.unit_price)} each / GST {item.gst_rate}%"
            f" / Rs {indian(item.taxable_value)}/-"
        )
    lines += ["", f"Sub total Rs {indian(answer.taxable_total)}/-"]
    lines += [f"{line}/-" for line in tax_lines(answer, indian, show_zero=False)]
    lines.append(f"Net payable Rs {indian(answer.grand_total)}/-")
    return "\n".join(lines)


def layout_irn_header(draft: InvoiceDraft, rng: random.Random) -> str:
    """A printed tax invoice with the IRN on its own line above the invoice number."""
    answer = draft.answer
    code = answer.place_of_supply
    lines = ["TAX INVOICE (ORIGINAL FOR RECIPIENT)", "Invoice Reference Number (IRN)"]
    lines += [random_irn(rng), f"Acknowledgement {rng.randint(10**14, 10**15 - 1)}", ""]
    lines += [f"Sold by {draft.seller.name}", draft.seller.address]
    lines += [f"GSTIN {draft.seller.gstin}", ""]
    lines += [f"Invoice Number : {answer.invoice_number}"]
    lines += [f"Invoice Date   : {answer.invoice_date:%d-%b-%Y}"]
    lines += [f"Supply State   : {code} {state_name(code)}", ""]
    lines += [f"Sold to {draft.buyer.name}", draft.buyer.address]
    lines += [f"GSTIN {buyer_gstin_text(draft.buyer, 'unregistered person')}", ""]
    for number, item in enumerate(answer.line_items, start=1):
        lines.append(f"{number}. {item.description}, HSN {item.hsn_code}")
        lines.append(
            f"   {quantity_text(item.quantity)} @ {indian(item.unit_price)}"
            f" = {indian(item.taxable_value)}, GST {item.gst_rate}%"
        )
    lines += ["", f"Total before tax {indian(answer.taxable_total)}"]
    lines += tax_lines(answer, indian, show_zero=False)
    lines.append(f"Total after tax {indian(answer.grand_total)}")
    return "\n".join(lines)


def layout_marketplace(draft: InvoiceDraft, rng: random.Random) -> str:
    """An online order's invoice: an order id at the top, the IRN and a tracking id at the end."""
    answer = draft.answer
    code = answer.place_of_supply
    order_id = f"{rng.randint(100, 999)}-{rng.randint(10**6, 10**7 - 1)}-{rng.randint(1000, 9999)}"
    lines = [f"Order ID {order_id}", f"Tax invoice no. {answer.invoice_number}"]
    lines += [f"Invoiced {answer.invoice_date:%B %d, %Y}", ""]
    lines += [f"Seller: {draft.seller.name}, {draft.seller.address}"]
    lines += [f"Seller GSTIN: {draft.seller.gstin}"]
    lines += [f"Customer: {draft.buyer.name}, {draft.buyer.address}"]
    lines += [f"Customer GSTIN: {buyer_gstin_text(draft.buyer, 'URP')}"]
    lines += [f"Place of supply: {state_name(code)} (state code {code})", ""]
    lines.append("Item | HSN/SAC | Net price | Units | Taxable | GST")
    for item in answer.line_items:
        lines.append(
            f"{item.description} | {item.hsn_code} | {western(item.unit_price)}"
            f" | {quantity_text(item.quantity)} | {western(item.taxable_value)} | {item.gst_rate}%"
        )
    lines += ["", f"Taxable amount: {western(answer.taxable_total)}"]
    lines += tax_lines(answer, western, show_zero=True)
    lines += [f"Amount paid: {western(answer.grand_total)}", ""]
    lines += [f"Tracking ID SHP{rng.randint(10**9, 10**10 - 1)}", f"IRN {random_irn(rng)}"]
    return "\n".join(lines)


LAYOUTS: dict[str, Callable[[InvoiceDraft, random.Random], str]] = {
    "L01": layout_classic,
    "L02": layout_key_value,
    "L03": layout_erp,
    "L04": layout_receipt,
    "L05": layout_service,
    "L06": layout_csv,
    "L07": layout_markdown,
    "L08": layout_letter,
    "L09": layout_tax_breakup,
    "L10": layout_consignee_first,
    "L11": layout_einvoice,
    "L12": layout_compact,
    "L13": layout_delivery,
    "L14": layout_irn_header,
    "L15": layout_marketplace,
}
