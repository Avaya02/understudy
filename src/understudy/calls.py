"""Real calls: read logs from elsewhere, and choose which calls a person should confirm.

Real calls have no answer key. A person confirms a small sample, and that sample is the exam.
"""

import hashlib
import json
from pathlib import Path

from pydantic import ConfigDict, Field, JsonValue, ValidationError, field_validator

from understudy.jobs.base import Job
from understudy.messages import readable_messages, tool_names, trained_step
from understudy.schemas import Example, Input, Trace

# metadata["step"] of a saved call: the step the student was trained for, or any other one.
TRAINED_STEP = "trained"
OTHER_STEP = "other"
# The layout of a call whose log does not name one.
REAL_LAYOUT = "real"
REAL_ID_PREFIX = "real-"


class LogRow(Trace):
    """One line of someone else's log: the Trace format, but only the input is required.

    A whole agent's log has messages instead, as sent to an OpenAI-style API.
    """

    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)

    model: str = "unknown"
    # The log's own name for the agent's step, so scan need not guess it from the prompt.
    step: str = ""
    input: str = ""
    messages: list[dict[str, JsonValue]] = Field(default_factory=list)
    tools: list[dict[str, JsonValue]] = Field(default_factory=list)
    output: str = ""
    latency_ms: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)

    @field_validator("output", mode="before")
    @classmethod
    def output_as_text(cls, value: object) -> object:
        """Many logs keep the answer as JSON instead of as the text the model wrote."""
        return json.dumps(value) if isinstance(value, dict | list) else value


def read_logs(path: Path, job: Job) -> tuple[list[Trace], list[str]]:
    """Read a JSONL log as traces, plus one message per unreadable line."""
    traces = []
    problems = []
    lines = path.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            row = LogRow.model_validate_json(line)
        except ValidationError as error:
            first = error.errors()[0]
            where = ".".join(str(part) for part in first["loc"]) or "the line"
            problems.append(f"line {number}, {where}: {first['msg']}")
            continue
        if not row.input and not row.messages:
            problems.append(f"line {number}, input: missing, and there are no messages")
            continue
        traces.append(to_trace(job, row))
    return traces, problems


def to_trace(job: Job, row: LogRow) -> Trace:
    """Turn a log line into a trace. Without messages it is taken as a call to the trained step."""
    prompts = trained_step(job, row.messages, row.tools)
    fields = row.model_dump(exclude={"messages", "tools", "step"})
    if row.messages and prompts is None:
        fields["input"] = readable_messages(row.messages)
        labels = {"step": OTHER_STEP, "tools": tool_names(row.tools)}
        if row.step:
            labels["step_name"] = row.step
    else:
        fields["input"] = job.input_text(prompts.user if prompts else row.input)
        labels = {"step": TRAINED_STEP}
    fields["metadata"] = {**row.metadata, **labels}
    return Trace.model_validate(fields)


def new_calls(existing: list[Trace], incoming: list[Trace]) -> list[Trace]:
    """The incoming calls not saved yet, so importing the same file twice adds nothing."""
    seen = {(trace.model, trace.input, trace.output) for trace in existing}
    fresh = []
    for trace in incoming:
        key = (trace.model, trace.input, trace.output)
        if key not in seen:
            seen.add(key)
            fresh.append(trace)
    return fresh


def input_id(text: str) -> str:
    """An id made from the text itself, so the same input always gets the same id."""
    return REAL_ID_PREFIX + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def is_real_call(trace: Trace) -> bool:
    """True for an answer to a real call, not to a generated invoice."""
    return trace.metadata.get("invoice_id", "").startswith(REAL_ID_PREFIX)


def call_inputs(calls: list[Trace], synthetic: list[Example]) -> list[Input]:
    """Every different input the trained step was sent, oldest first.

    The example agent's invoices keep their own id and layout, so held-out layouts stay out of
    training even when they arrive as calls.
    """
    known = {invoice.text: invoice for invoice in synthetic}
    inputs: dict[str, Input] = {}
    for trace in calls:
        text = trace.input
        if trace.metadata.get("step") != TRAINED_STEP or text in inputs:
            continue
        if text in known:
            invoice = known[text]
            inputs[text] = Input(id=invoice.id, layout_id=invoice.layout_id, text=text)
        else:
            layout_id = trace.metadata.get("layout_id") or REAL_LAYOUT
            inputs[text] = Input(id=input_id(text), layout_id=layout_id, text=text)
    return list(inputs.values())


def latest_answers(calls: list[Trace]) -> dict[str, Trace]:
    """The newest answer each input got: what the reviewer starts from."""
    return {trace.input: trace for trace in calls if trace.output}


def pick_for_review(inputs: list[Input], skip: set[str], count: int) -> list[Input]:
    """A fair sample to confirm. The ids are hashes, so sorting by id is a stable shuffle."""
    waiting = [item for item in inputs if item.text not in skip]
    return sorted(waiting, key=lambda item: item.id)[:count]
