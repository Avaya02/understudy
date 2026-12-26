"""What a step's answers look like: values a rule can check, or free text that none can."""

import json
import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

# A field counts as checkable when this share of its values is; one odd value is not a pattern.
MOSTLY = 0.8
# A fixed list of answers has at most this many, and each one comes back about twice or more.
MAX_CHOICES = 20
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass(frozen=True)
class Call:
    """One logged call, split into the parts a scan looks at."""

    instructions: str
    question: str
    answer: str
    is_conversation: bool
    uses_tools: bool


def answer_values(value: object, path: str = "reply") -> list[tuple[str, object]]:
    """Every single value in an answer with its field's name; rows of a list share their names."""
    if isinstance(value, dict):
        pairs = []
        for key, inner in value.items():
            pairs += answer_values(inner, key if path == "reply" else f"{path}.{key}")
        return pairs
    if isinstance(value, list):
        pairs = []
        for inner in value:
            pairs += answer_values(inner, path)
        return pairs
    return [(path, value)]


def parse_answer(text: str) -> object:
    """The answer as JSON when it is a JSON object, or else as plain text."""
    stripped = text.strip().removeprefix("```json").removesuffix("```")
    try:
        value = json.loads(stripped)
    except ValueError:
        return text.strip()
    return value if isinstance(value, dict) else text.strip()


def as_number(text: str) -> Decimal | None:
    """The number a text holds, ignoring commas, or None."""
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def is_simple(value: object) -> bool:
    """True for yes, no, and every way to say "not there": null, an empty text or a zero."""
    return value is None or isinstance(value, bool) or value == "" or as_number(str(value)) == 0


def is_copied(value: object, question: str) -> bool:
    """True when a value is printed in the question, so a rule can check it."""
    text = str(value).strip()
    if ISO_DATE.fullmatch(text):
        # Dates are usually rewritten from the input's own style, and a rule can check those too.
        return True
    number = as_number(text)
    if number is not None:
        return number in {as_number(found) for found in NUMBER.findall(question)}
    return " ".join(text.lower().split()) in " ".join(question.lower().split())


def free_text_fields(calls: list[Call]) -> tuple[list[str], list[str]]:
    """Every field of a step's answers, and the ones holding text that no rule can check."""
    values: dict[str, list[tuple[object, Call]]] = {}
    for call in calls:
        for name, value in answer_values(parse_answer(call.answer)):
            values.setdefault(name, []).append((value, call))
    free = []
    for name, found in values.items():
        counts = Counter(str(value) for value, _ in found)
        is_choice = len(counts) <= min(MAX_CHOICES, len(found) // 2)
        checkable = 0
        for value, call in found:
            is_listed = is_simple(value) or str(value) in call.instructions
            checkable += is_choice or is_listed or is_copied(value, call.question)
        if checkable / len(found) < MOSTLY:
            free.append(name)
    return list(values), free
