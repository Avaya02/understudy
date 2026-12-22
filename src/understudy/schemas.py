"""Data shapes that cross a file or network boundary, defined once with Pydantic."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


def new_trace_id() -> str:
    """Return a random id for a new trace."""
    return uuid4().hex


def utc_now() -> datetime:
    """Return the current time in UTC."""
    return datetime.now(UTC)


class StrictModel(BaseModel):
    """Base for every schema: unknown keys are an error, not silently dropped."""

    model_config = ConfigDict(extra="forbid")


class LineItem(StrictModel):
    """One row of goods or services on an invoice."""

    description: str
    hsn_code: str  # a string, not a number: codes can start with 0
    quantity: Decimal
    unit_price: Decimal
    gst_rate: Decimal = Field(description="GST rate as a percentage, e.g. 18 for 18%")
    taxable_value: Decimal


class Extraction(StrictModel):
    """The fields pulled out of one GST invoice. Money is Decimal, never float."""

    invoice_number: str
    invoice_date: date
    seller_gstin: str
    buyer_gstin: str | None = Field(description="null when the invoice shows no buyer GSTIN")
    place_of_supply: str = Field(description="Two-digit GST state code, e.g. 27 for Maharashtra")
    line_items: list[LineItem]
    taxable_total: Decimal
    cgst: Decimal
    sgst: Decimal
    igst: Decimal
    grand_total: Decimal


class Invoice(StrictModel):
    """A synthetic invoice: its text and the answer key the generator wrote."""

    id: str
    layout_id: str
    text: str
    answer: Extraction


class Trace(StrictModel):
    """One model call. This is the kit's public input format, so keep it stable."""

    trace_id: str = Field(default_factory=new_trace_id)
    created_at: datetime = Field(default_factory=utc_now)
    model: str
    input: str
    output: str
    latency_ms: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    # Optional labels such as invoice_id and layout_id; bring-your-own logs can leave it empty.
    metadata: dict[str, str] = Field(default_factory=dict)


class CheckResult(StrictModel):
    """The checker's verdict on one field of one extraction."""

    field: str
    passed: bool
    reason: str = ""  # why it failed; empty when it passed


class CheckedTrace(StrictModel):
    """A trace plus the checker's per-field results and the overall verdict."""

    trace: Trace
    checks: list[CheckResult]
    passed: bool


class ModelScore(StrictModel):
    """How one model did on the held-out invoices."""

    model: str
    invoices_scored: int = Field(ge=0)
    overall_accuracy: float = Field(ge=0, le=1)
    field_accuracy: dict[str, float]
    mean_latency_ms: float = Field(ge=0)
    cost_usd: float = Field(ge=0)
    # Share of invoices with every field right, and share the checker would accept.
    fully_correct_rate: float = Field(default=0.0, ge=0, le=1)
    checker_pass_rate: float = Field(default=0.0, ge=0, le=1)
    # Of the answers the checker accepted, the share that were fully right.
    checker_precision: float = Field(default=0.0, ge=0, le=1)
    # The fully right share per layout. Its keys also say which layouts this score covers.
    layout_accuracy: dict[str, float] = Field(default_factory=dict)


class GoLiveCheck(StrictModel):
    """One line of the go-live bar: what was measured, the minimum, and whether it cleared."""

    name: str
    value: float = Field(ge=0, le=1)
    minimum: float = Field(ge=0, le=1)
    passed: bool


class GoLiveVerdict(StrictModel):
    """Whether the student may take all traffic, with the reason line by line."""

    model: str
    checks: list[GoLiveCheck]
    passed: bool


class GateLine(StrictModel):
    """One set in the eval gate: the share fully right for the current student and the new one."""

    set_name: str
    invoices: int = Field(ge=0)
    current: float = Field(ge=0, le=1)
    candidate: float = Field(ge=0, le=1)
    passed: bool


class GateVerdict(StrictModel):
    """Whether a new student may replace the current one, set by set."""

    current: str
    candidate: str
    lines: list[GateLine]
    go_live: GoLiveVerdict
    passed: bool


class Report(StrictModel):
    """The report card for one evaluation run, saved as runs/<run_id>/report.json."""

    run_id: str
    created_at: datetime = Field(default_factory=utc_now)
    scores: list[ModelScore]
    total_cost_usd: float = Field(ge=0)
    go_live: GoLiveVerdict | None = None


class ChatMessage(StrictModel):
    """One message in a training conversation."""

    role: Literal["system", "user", "assistant"]
    content: str


class ChatExample(StrictModel):
    """One training example: system prompt, invoice text, and the checked teacher answer."""

    messages: list[ChatMessage]
    metadata: dict[str, str] = Field(default_factory=dict)


class ClusterName(StrictModel):
    """The namer model's reply: a short name for a group of failures and one sentence on it."""

    name: str = Field(min_length=1, max_length=80)
    description: str


class FailureCluster(StrictModel):
    """One group of similar rejected answers, and the eval set made from it."""

    slug: str  # the eval set's file name in data/evals/<model>/, without .jsonl
    name: str
    description: str
    answers: int = Field(ge=1)
    failed_fields: dict[str, int]
    # Counted after clustering to show what each group is; never used to form the groups.
    layouts: dict[str, int]
    invoice_ids: list[str]


class MiningReport(StrictModel):
    """What one mine run found, saved as data/evals/<model>/clusters.json."""

    created_at: datetime = Field(default_factory=utc_now)
    model: str
    checked: int = Field(ge=0)
    rejected: int = Field(ge=0)
    clusters: list[FailureCluster]
