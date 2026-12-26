"""What the console page shows, saved as one JSON file so a public server needs no other data."""

from datetime import datetime

from pydantic import Field, JsonValue

from understudy.improve import ImproveRun
from understudy.router.safety import Alert
from understudy.router.schemas import RouterStats
from understudy.schemas import FailureCluster, GateVerdict, StrictModel, utc_now


class SetScore(StrictModel):
    """One model on one set of invoices."""

    invoices: int = Field(ge=0)
    fully_right: float = Field(ge=0, le=1)
    checker_pass: float = Field(ge=0, le=1)


class ModelRow(StrictModel):
    """One model, and its score on every set it has taken."""

    name: str
    label: str
    is_live: bool
    cost_per_thousand: float = Field(ge=0)
    scores: dict[str, SetScore]


class RunStep(StrictModel):
    """One span: a step the agent took, or the model call inside it."""

    name: str
    offset_ms: int = Field(ge=0)
    duration_ms: int = Field(ge=0)
    is_model_call: bool = False


class AgentRun(StrictModel):
    """One invoice's trip through the agent, rebuilt from its OpenTelemetry spans."""

    id: str
    invoice_id: str
    started_at: datetime
    duration_ms: int = Field(ge=0)
    decision: str
    problems: list[str]
    category: str = ""
    review_note: str = ""
    answered_by: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    steps: list[RunStep]
    input_text: str
    output: str


class FailedField(StrictModel):
    """One rejected field: what the model said, why it was rejected, and the right answer."""

    field: str
    value: JsonValue
    expected: JsonValue
    reason: str


class FailureExample(StrictModel):
    """One rejected answer from a cluster."""

    invoice_id: str
    layout_id: str
    text: str
    fields: list[FailedField]


class FailureGroup(StrictModel):
    """One mined cluster, the eval set it became, and how each model does on that set now."""

    set_name: str
    model: str  # whose failures these were
    cluster: FailureCluster
    examples: list[FailureExample]


class ConsoleData(StrictModel):
    """Everything on the console page."""

    created_at: datetime = Field(default_factory=utc_now)
    student: str
    big_model: str
    exam_name: str
    set_names: list[str]
    models: list[ModelRow]
    replay: RouterStats | None
    runs: list[AgentRun]
    failures: list[FailureGroup]
    gates: list[GateVerdict]
    improve_runs: list[ImproveRun]
    alerts: list[Alert]
    # Written by a person: why the safety switch last tripped, for readers who were not there.
    alert_note: str = ""
