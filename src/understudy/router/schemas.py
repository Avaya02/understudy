"""Data shapes for the router and the demo API: what goes over the wire and into the logs."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from understudy.schemas import Report, StrictModel, new_trace_id, utc_now


class Mode(StrEnum):
    """Who answers: off = big model only, shadow = big model while the student is compared,
    canary = some requests try the student first, full = every request tries the student first."""

    OFF = "off"
    SHADOW = "shadow"
    CANARY = "canary"
    FULL = "full"


class RoutingInfo(StrictModel):
    """What the router did with one request. Sent back with the answer and logged."""

    request_id: str = Field(default_factory=new_trace_id)
    created_at: datetime = Field(default_factory=utc_now)
    run_id: str = "live"  # a replay tags its requests so they can be counted apart
    mode: Mode
    # False for the agent's other steps, which go straight to the big model.
    trained_step: bool = True
    served_by: str  # "student" or "big"
    # The student answered first, the checker rejected it, and the big model answered instead.
    fallback: bool = False
    student_passed: bool | None = None  # None when the student was not asked
    failed_fields: list[str] = Field(default_factory=list)
    # The safety switch had turned the student off, so the big model answered.
    student_paused: bool = False
    # Shadow mode only: share of fields where the student gave the big model's answer.
    agreement: float | None = Field(default=None, ge=0, le=1)
    student_error: str = ""
    latency_ms: int = Field(ge=0)
    cost_usd: float = Field(ge=0)


class RouterStats(StrictModel):
    """Totals over many routed requests, such as one replay."""

    run_id: str
    created_at: datetime = Field(default_factory=utc_now)
    mode: Mode
    requests: int = Field(ge=0)
    errors: int = Field(ge=0)
    student_served_rate: float = Field(ge=0, le=1)
    # Share of the student's answers the checker rejected. In canary and full these fell back.
    fallback_rate: float = Field(ge=0, le=1)
    # Shadow only: share of requests where both models agreed on every field, and per field.
    agreement_rate: float | None = Field(default=None, ge=0, le=1)
    field_agreement: float | None = Field(default=None, ge=0, le=1)
    # Share of served answers that were fully right. Replays know the answer key; live traffic not.
    served_correct_rate: float | None = Field(default=None, ge=0, le=1)
    mean_latency_ms: float = Field(ge=0)
    total_cost_usd: float = Field(ge=0)


class WireMessage(StrictModel):
    """The answer, as one message of an OpenAI-style chat."""

    role: str
    content: str


class ChatRequest(BaseModel):
    """An OpenAI-style chat request. Every other key is kept too, so it can be passed on whole."""

    model_config = ConfigDict(extra="allow")

    model: str = ""
    messages: list[dict[str, JsonValue]] = Field(min_length=1)
    tools: list[dict[str, JsonValue]] | None = None
    stream: bool | None = None
    stream_options: dict[str, JsonValue] | None = None


class ChatChoice(StrictModel):
    index: int = 0
    message: WireMessage
    finish_reason: str = "stop"


class ChatUsage(StrictModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatCompletion(StrictModel):
    """An OpenAI-style chat reply, plus what the router did under the "understudy" key."""

    id: str
    object: str = "chat.completion"
    created: int
    model: str
    choices: list[ChatChoice]
    usage: ChatUsage
    understudy: RoutingInfo


class ChunkChoice(StrictModel):
    index: int = 0
    delta: WireMessage | dict[str, str] = Field(default_factory=dict)
    finish_reason: str | None = None


class ChatChunk(StrictModel):
    """One piece of a streamed chat reply."""

    id: str
    object: str = "chat.completion.chunk"
    created: int
    model: str
    choices: list[ChunkChoice]
    usage: ChatUsage | None = None
    understudy: RoutingInfo | None = None


class FieldResult(StrictModel):
    """One field of one answer: the checker's verdict, and whether it was right when known."""

    field: str
    checker_passed: bool
    reason: str = ""
    correct: bool | None = None  # None for pasted text, which has no answer key


class ModelAnswer(StrictModel):
    """One model's answer to one invoice, as the demo page shows it."""

    label: str
    model: str
    output: str
    # The answer as plain JSON, because its fields depend on the job.
    extraction: dict[str, JsonValue] | None
    fields: list[FieldResult]
    passed: bool
    latency_ms: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    cached: bool  # a saved answer from an earlier run, not a live call


class Sample(StrictModel):
    """A held-out invoice for the demo, with other models' saved answers to compare against."""

    id: str
    layout_id: str
    text: str
    answer: dict[str, JsonValue]
    saved_answers: list[ModelAnswer]
    # Picked because the checker rejects the student's answer to it, to show what happens then.
    known_failure: bool = False


class SampleSummary(StrictModel):
    """What the sample picker needs."""

    id: str
    layout_id: str
    text: str
    known_failure: bool = False


class TryRequest(StrictModel):
    """Either a sample's id or pasted invoice text."""

    sample_id: str | None = None
    text: str | None = Field(
        default=None, max_length=4_000
    )  # more would not fit the small model's memory
    # True runs the student now, even when a saved answer to this sample exists.
    live: bool = False


class TryResult(StrictModel):
    """The student's live answer, plus saved answers from other models for a sample."""

    text: str
    student: ModelAnswer
    comparisons: list[ModelAnswer]
    answer: dict[str, JsonValue] | None


class DemoReport(StrictModel):
    """The latest report card plus the display name of every model in it."""

    report: Report
    labels: dict[str, str]
