"""The agent's two smaller model steps: file an approved invoice, or explain a rejected one."""

from pydantic import BaseModel, ValidationError

from understudy.jobs.gst_invoice.schema import Extraction

CATEGORIES = [
    "Raw materials",
    "Office supplies",
    "Furniture",
    "IT and software",
    "Staff welfare",
    "Safety and tools",
    "Freight and courier",
    "Professional services",
    "Goods for resale",
]
UNCATEGORISED = "Uncategorised"
CATEGORY_PROMPT = f"""You file supplier invoices under one expense category.
Reply with one JSON object and nothing else: {{"category": "..."}}
Pick the category that covers most of the amount, from this list only:
{"\n".join(f"- {category}" for category in CATEGORIES)}"""
NOTE_PROMPT = """You write short notes to the person who reviews held supplier invoices.
Reply with one JSON object and nothing else: {"subject": "...", "note": "..."}
In 2 or 3 plain sentences, say why the invoice was held and what to check first.
Use only the facts given."""


class CategoryReply(BaseModel):
    """The shape of a reply to CATEGORY_PROMPT."""

    category: str


class NoteReply(BaseModel):
    """The shape of a reply to NOTE_PROMPT."""

    subject: str
    note: str


def category_question(extraction: Extraction) -> str:
    """The invoice's items and amounts: all the model needs to file it."""
    lines = ["Items:"]
    for item in extraction.line_items:
        lines.append(f"- {item.description}: {item.taxable_value}")
    return "\n".join(lines)


def note_question(extraction: Extraction | None, problems: list[str]) -> str:
    """What was read from the invoice, and why it was held."""
    lines = []
    if extraction is not None:
        lines.append(f"Invoice {extraction.invoice_number} from {extraction.seller_gstin}")
        lines.append(f"Grand total: {extraction.grand_total}")
    lines.append("Why it was held:")
    lines += [f"- {problem}" for problem in problems]
    return "\n".join(lines)


def read_reply[Reply: BaseModel](reply_text: str, shape: type[Reply]) -> Reply | None:
    """Read a JSON reply, or None when it does not have the right shape."""
    start = reply_text.find("{")
    end = reply_text.rfind("}")
    try:
        return shape.model_validate_json(reply_text[start : end + 1])
    except ValidationError:
        return None


def read_category(reply_text: str) -> str:
    """The category, or "Uncategorised" when the model did not pick one from the list."""
    reply = read_reply(reply_text, CategoryReply)
    if reply is None or reply.category not in CATEGORIES:
        return UNCATEGORISED
    return reply.category


def read_note(reply_text: str, problems: list[str]) -> str:
    """The note for the reviewer, or the plain list of problems when there is none to read."""
    reply = read_reply(reply_text, NoteReply)
    return "\n".join(problems) if reply is None else f"{reply.subject}\n{reply.note}"
