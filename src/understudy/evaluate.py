"""Score extractions against the answer key, field by field. Never used by the checker."""

from understudy.models.base import ModelError
from understudy.models.prompts import parse_extraction
from understudy.schemas import Extraction, LineItem

FIELDS = list(Extraction.model_fields)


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


def score_fields(predicted: Extraction | None, expected: Extraction) -> dict[str, bool]:
    """Return field name -> correct. A missing extraction gets every field wrong."""
    if predicted is None:
        return {field: False for field in FIELDS}
    scores = {}
    for field in FIELDS:
        if field == "line_items":
            pairs = zip(predicted.line_items, expected.line_items, strict=False)
            same_count = len(predicted.line_items) == len(expected.line_items)
            scores[field] = same_count and all(same_line_item(p, e) for p, e in pairs)
        else:
            scores[field] = getattr(predicted, field) == getattr(expected, field)
    return scores


def parse_or_none(reply_text: str) -> Extraction | None:
    """Parse a reply, or return None when it is not a valid extraction."""
    try:
        return parse_extraction(reply_text)
    except ModelError:
        return None
