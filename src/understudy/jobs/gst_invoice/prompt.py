"""How to ask a model for one invoice's fields. Changing this text means training again."""

# {schema} is replaced by the JSON Schema of Extraction.
INSTRUCTIONS = """You extract data from Indian GST invoices.
Reply with one JSON object that matches the JSON Schema below, and nothing else.

Rules:
- Use only information printed on the invoice. Never guess.
- Write dates as YYYY-MM-DD.
- Write amounts as plain numbers with no currency symbol or commas, e.g. 1180.00.
- If a tax does not apply to this invoice, write 0 for it.
- A line item's description is the item name only, without codes, rates or amounts.

JSON Schema:
{schema}"""
REQUEST = "Extract the fields from this invoice:\n\n"
