"""The extraction prompt, and parsing the model's reply back into an Extraction."""

import json

from pydantic import ValidationError

from understudy.models.base import ModelError
from understudy.schemas import Extraction

SYSTEM_PROMPT_TEMPLATE = """You extract data from Indian GST invoices.
Reply with one JSON object that matches the JSON Schema below, and nothing else.

Rules:
- Use only information printed on the invoice. Never guess.
- Write dates as YYYY-MM-DD.
- Write amounts as plain numbers with no currency symbol or commas, e.g. 1180.00.
- If a tax does not apply to this invoice, write 0 for it.
- A line item's description is the item name only, without codes, rates or amounts.

JSON Schema:
{schema}"""
USER_PROMPT_PREFIX = "Extract the fields from this invoice:\n\n"


def build_system_prompt() -> str:
    """Return the instructions, including the JSON Schema generated from Extraction."""
    schema_text = json.dumps(Extraction.model_json_schema(), indent=2)
    return SYSTEM_PROMPT_TEMPLATE.format(schema=schema_text)


def build_user_prompt(invoice_text: str) -> str:
    """Return the message that carries one invoice's text."""
    return USER_PROMPT_PREFIX + invoice_text


def invoice_text_from_prompt(user_prompt: str) -> str:
    """Undo build_user_prompt. A prompt written some other way comes back whole."""
    return user_prompt.removeprefix(USER_PROMPT_PREFIX)


def parse_extraction(reply_text: str) -> Extraction:
    """Turn a model's reply into an Extraction, or raise ModelError saying why not."""
    # Models sometimes wrap the JSON in ``` fences or add text around it.
    start = reply_text.find("{")
    end = reply_text.rfind("}")
    if start == -1 or end < start:
        raise ModelError("The reply contains no JSON object.")
    json_text = reply_text[start : end + 1]
    try:
        return Extraction.model_validate_json(json_text)
    except ValidationError as error:
        raise ModelError(f"The reply does not match the Extraction schema:\n{error}") from error
