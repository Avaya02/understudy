"""Synthetic GST invoices with answer keys. Every value is made up."""

import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from understudy.jobs.gst_invoice.gstin import CHARACTERS, check_character
from understudy.jobs.gst_invoice.layouts import LAYOUTS, InvoiceDraft, Party
from understudy.jobs.gst_invoice.new_formats import NEW_FORMATS
from understudy.jobs.gst_invoice.schema import Extraction, Invoice, LineItem

CENT = Decimal("0.01")
FIRST_DATE = date(2025, 4, 1)
DATE_RANGE_DAYS = 600
B2C_SHARE = 0.15

CITIES = {
    "27": ["Mumbai", "Pune", "Nagpur"],
    "29": ["Bengaluru", "Mysuru"],
    "07": ["New Delhi"],
    "33": ["Chennai", "Coimbatore"],
    "24": ["Ahmedabad", "Surat"],
    "09": ["Noida", "Lucknow"],
    "19": ["Kolkata"],
    "36": ["Hyderabad"],
    "08": ["Jaipur"],
    "32": ["Kochi"],
    "06": ["Gurugram"],
    "23": ["Indore"],
}
NAME_WORDS = ["Shree", "Ganesh", "Sai", "Om", "Vardhman", "Kaveri", "Sunrise", "Apex", "Lotus"]
NAME_WORDS += ["Bharat", "Nandi", "Orbit", "Triveni", "Zenith", "Sagar", "Pioneer", "Annapurna"]
NAME_SUFFIXES = ["Traders", "Enterprises", "Industries Pvt Ltd", "& Co", "Solutions LLP"]
NAME_SUFFIXES += ["Agencies", "Distributors", "Exports", "Retail Pvt Ltd", "Hardware Stores"]
STREETS = ["MG Road", "Station Road", "Ring Road", "Industrial Area Phase 2", "Market Yard"]
STREETS += ["Nehru Nagar", "Gandhi Chowk", "MIDC", "Sector 18", "Old Bazaar"]

# Description, HSN or SAC code, GST rate (%), lowest and highest unit price, whole units only.
CATALOG = [
    ("Steel hex bolts M8", "73181500", 18, 2, 15, True),
    ("Basmati rice 25 kg bag", "10063020", 5, 1200, 2600, True),
    ("LED panel light 18W", "94054290", 18, 250, 900, True),
    ("Cotton T-shirt", "6109", 5, 150, 600, True),
    ("A4 copier paper ream", "48025690", 18, 220, 380, True),
    ("Vitrified floor tiles box", "690721", 18, 450, 1400, True),
    ("Ergonomic office chair", "94013000", 18, 3500, 12000, True),
    ("Aerated soft drink crate", "22021010", 40, 300, 700, True),
    ("Laptop 14 inch", "84713010", 18, 32000, 78000, True),
    ("Cement 50 kg bag", "25232930", 18, 340, 450, True),
    ("Assam tea leaves", "0902", 5, 280, 650, False),
    ("Copper wire", "74081110", 18, 780, 950, False),
    ("Paracetamol 500mg strip", "30049099", 5, 18, 40, True),
    ("Hand tool kit", "82055900", 18, 900, 3200, True),
    ("Leather formal shoes", "64039990", 18, 1100, 4500, True),
    ("Moulded plastic chair", "94017100", 18, 350, 900, True),
    ("Groundnut oil", "1508", 5, 160, 240, False),
    ("IT consulting services", "998313", 18, 1500, 6000, False),
    ("Courier and logistics services", "996812", 18, 80, 900, True),
    ("Two-wheeler helmet", "65061010", 5, 900, 3500, True),
]


def make_gstin(rng: random.Random, state_code: str) -> str:
    """Return a GSTIN with a correct check character."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    pan_start = "".join(rng.choice(letters) for _ in range(3))
    pan = pan_start + rng.choice("CFPH") + rng.choice(letters)
    pan += f"{rng.randint(0, 9999):04d}" + rng.choice(letters)
    first_fourteen = state_code + pan + rng.choice(CHARACTERS[1:4]) + "Z"
    return first_fourteen + check_character(first_fourteen)


def make_party(rng: random.Random, state_code: str, with_gstin: bool) -> Party:
    """Return a made-up business in the given state."""
    name = f"{rng.choice(NAME_WORDS)} {rng.choice(NAME_WORDS)} {rng.choice(NAME_SUFFIXES)}"
    city = rng.choice(CITIES[state_code])
    address = (
        f"{rng.randint(1, 450)}, {rng.choice(STREETS)}, {city} - {rng.randint(110001, 799999)}"
    )
    gstin = make_gstin(rng, state_code) if with_gstin else None
    return Party(name=name, address=address, state_code=state_code, gstin=gstin)


def make_line_item(rng: random.Random) -> LineItem:
    """Return one line with its taxable value worked out."""
    description, hsn_code, rate, low, high, whole_units = rng.choice(CATALOG)
    if whole_units:
        quantity = Decimal(rng.randint(1, 40))
    else:
        quantity = Decimal(rng.randint(5, 400)) / 4
    unit_price = Decimal(str(rng.uniform(low, high))).quantize(CENT)
    taxable_value = (quantity * unit_price).quantize(CENT, ROUND_HALF_UP)
    return LineItem(
        description=description,
        hsn_code=hsn_code,
        quantity=quantity,
        unit_price=unit_price,
        gst_rate=Decimal(rate),
        taxable_value=taxable_value,
    )


def make_invoice_number(rng: random.Random, invoice_date: date) -> str:
    """Return an invoice number in one of several common Indian styles."""
    year = invoice_date.year if invoice_date.month >= 4 else invoice_date.year - 1
    financial_year = f"{year}-{str(year + 1)[2:]}"
    serial = rng.randint(1, 9999)
    styles = [
        f"INV/{financial_year}/{serial:04d}",
        f"GST-{serial:05d}",
        f"{rng.choice(['SI', 'TI', 'BL'])}{str(year)[2:]}{serial:04d}",
        f"{serial}/{financial_year}",
    ]
    return rng.choice(styles)


def make_draft(rng: random.Random) -> InvoiceDraft:
    """Return one invoice draft whose taxes and totals add up."""
    seller = make_party(rng, rng.choice(list(CITIES)), with_gstin=True)
    buyer_state = seller.state_code if rng.random() < 0.5 else rng.choice(list(CITIES))
    buyer = make_party(rng, buyer_state, with_gstin=rng.random() >= B2C_SHARE)
    invoice_date = FIRST_DATE + timedelta(days=rng.randint(0, DATE_RANGE_DAYS))
    line_items = [make_line_item(rng) for _ in range(rng.randint(1, 5))]
    taxable_total = sum((item.taxable_value for item in line_items), Decimal("0"))
    full_tax = Decimal("0")
    half_tax = Decimal("0")
    for item in line_items:
        full_tax += (item.taxable_value * item.gst_rate / 100).quantize(CENT, ROUND_HALF_UP)
        half_tax += (item.taxable_value * item.gst_rate / 200).quantize(CENT, ROUND_HALF_UP)
    same_state = buyer.state_code == seller.state_code
    cgst = half_tax if same_state else Decimal("0.00")
    igst = Decimal("0.00") if same_state else full_tax
    answer = Extraction(
        invoice_number=make_invoice_number(rng, invoice_date),
        invoice_date=invoice_date,
        seller_gstin=seller.gstin,
        buyer_gstin=buyer.gstin,
        place_of_supply=buyer.state_code,
        line_items=line_items,
        taxable_total=taxable_total,
        cgst=cgst,
        sgst=cgst,
        igst=igst,
        grand_total=taxable_total + cgst + cgst + igst,
    )
    return InvoiceDraft(seller=seller, buyer=buyer, answer=answer)


def generate_invoices(count: int, seed: int = 0, layout: str = "") -> list[Invoice]:
    """Return count invoices of one layout, or spread evenly over all the usual ones.

    The same seed always gives the same invoices.
    """
    rng = random.Random(seed)
    printers = LAYOUTS | NEW_FORMATS
    layout_ids = [layout] if layout else sorted(LAYOUTS)
    invoices = []
    for index in range(count):
        layout_id = layout_ids[index % len(layout_ids)]
        draft = make_draft(rng)
        text = printers[layout_id](draft, rng)
        invoices.append(
            Invoice(id=f"inv-{index:05d}", layout_id=layout_id, text=text, answer=draft.answer)
        )
    return invoices
