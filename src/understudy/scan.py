"""Scan an agent's calls: which steps cost the most, and which could a small model take over?

It reads only the log and calls no model. It says what is worth trying; only an eval proves it.
"""

import json
import re
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from understudy.answer_shape import MOSTLY, Call, free_text_fields
from understudy.calls import TRAINED_STEP
from understudy.config import ModelSettings
from understudy.models.base import estimate_cost
from understudy.schemas import StrictModel, Trace, utc_now

SCAN_FILE = "scan.json"
# Fewer calls than this say nothing about what a step's answers look like.
MIN_CALLS = 10
STEP_KEY_CHARACTERS = 300
NAME_CHARACTERS = 60
CHARACTERS_PER_TOKEN = 4


class Fit(StrEnum):
    """Whether a small model could take a step over, best candidates first."""

    GOOD = "good fit"
    MAYBE = "maybe"
    TOO_FEW = "too few calls"
    KEEP = "keep the big model"
    HAS_STUDENT = "has a student"


class StepResult(StrictModel):
    """One step of the agent: what it costs, and whether it is worth replacing."""

    name: str
    calls: int = Field(ge=1)
    cost_usd: float = Field(ge=0)
    cost_share: float = Field(default=0.0, ge=0, le=1)
    fit: Fit
    reason: str


class ScanReport(StrictModel):
    """What one scan found, saved as runs/scan.json."""

    created_at: datetime = Field(default_factory=utc_now)
    calls: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    # Calls whose log had no cost, priced here as if the big model had answered.
    estimated_costs: int = Field(ge=0)
    steps: list[StepResult]


def read_call(trace: Trace) -> Call:
    """Split a trace into its fixed instructions, its question and its answer."""
    if trace.metadata.get("step") == TRAINED_STEP:
        return Call("", trace.input, trace.output, False, False)
    instructions = ""
    questions = []
    roles = []
    for message in json.loads(trace.input):
        roles.append(message.get("role"))
        content = str(message.get("content", ""))
        if message.get("role") in {"system", "developer"}:
            instructions += content
        else:
            questions.append(content)
    return Call(
        instructions=instructions,
        question="\n".join(questions),
        answer=trace.output,
        is_conversation="assistant" in roles,
        uses_tools=bool(trace.metadata.get("tools")) or "tool" in roles,
    )


def step_key(trace: Trace, call: Call) -> str:
    """Calls with the same key are the same step. Numbers are ignored: prompts often hold a date."""
    if trace.metadata.get("step") == TRAINED_STEP:
        return TRAINED_STEP
    if trace.metadata.get("step_name"):
        return trace.metadata["step_name"]
    opening = call.instructions or call.question[:NAME_CHARACTERS]
    return re.sub(r"\d+", "#", opening[:STEP_KEY_CHARACTERS])


def step_name(trace: Trace) -> str:
    """The log's name for the step, or else the start of its instructions."""
    if trace.metadata.get("step_name"):
        return trace.metadata["step_name"]
    call = read_call(trace)
    lines = (call.instructions or call.question).strip().splitlines()
    first_line = lines[0] if lines else "(empty prompt)"
    if len(first_line) <= NAME_CHARACTERS:
        return first_line
    return first_line[: NAME_CHARACTERS - 1].rstrip() + "…"


def judge(calls: list[Call]) -> tuple[Fit, str]:
    """Could a small model take this step, and could a rule catch its mistakes?"""
    if sum(call.uses_tools for call in calls) / len(calls) > 1 - MOSTLY:
        return Fit.KEEP, "It chooses tools, so every call is a different job."
    if sum(call.is_conversation for call in calls) / len(calls) > 1 - MOSTLY:
        return Fit.KEEP, "It continues a conversation, so every call is a different job."
    if len(calls) < MIN_CALLS:
        return Fit.TOO_FEW, f"At least {MIN_CALLS} are needed to see what its answers look like."
    fields, free = free_text_fields(calls)
    if not free:
        return Fit.GOOD, "Every answer is copied from the input or picked from a short list."
    listed = ", ".join(free[:3]) + (f" and {len(free) - 3} more" if len(free) > 3 else "")
    if len(free) <= len(fields) / 2:
        return Fit.MAYBE, f"Rules can check most of the answer, but not: {listed}."
    return Fit.KEEP, f"It writes free text ({listed}), which no rule can check."


def call_cost(trace: Trace, big: ModelSettings, known_models: set[str]) -> tuple[float, bool]:
    """What a call cost, and whether that is an estimate because its log did not say."""
    if trace.cost_usd or trace.model in known_models:
        return trace.cost_usd, False
    input_tokens = trace.input_tokens or len(trace.input) // CHARACTERS_PER_TOKEN
    output_tokens = trace.output_tokens or len(trace.output) // CHARACTERS_PER_TOKEN
    return estimate_cost(big, input_tokens, output_tokens), True


def group_by_step(traces: list[Trace]) -> dict[str, list[Trace]]:
    """The answered calls of each step."""
    groups: dict[str, list[Trace]] = {}
    for trace in traces:
        if trace.output:
            groups.setdefault(step_key(trace, read_call(trace)), []).append(trace)
    return groups


def judge_step(key: str, members: list[Trace], student: str) -> tuple[Fit, str]:
    """The verdict on one step. A step the student already answers needs no guess."""
    by_student = sum(trace.model == student for trace in members)
    if key == TRAINED_STEP and by_student:
        return Fit.HAS_STUDENT, f"{student} already answered {by_student} of {len(members)}."
    return judge([read_call(trace) for trace in members])


def load_scan(runs_dir: Path) -> ScanReport | None:
    """The last scan, or None when there was none."""
    path = runs_dir / SCAN_FILE
    if not path.exists():
        return None
    return ScanReport.model_validate_json(path.read_text(encoding="utf-8"))


def scan(
    traces: list[Trace], big: ModelSettings, known_models: set[str], student: str, job_name: str
) -> ScanReport:
    """Group the calls into steps and judge each one. Best fit first, then the most expensive."""
    steps = []
    estimated = 0
    for key, members in group_by_step(traces).items():
        priced = [call_cost(trace, big, known_models) for trace in members]
        estimated += sum(is_estimate for _, is_estimate in priced)
        fit, reason = judge_step(key, members, student)
        step = StepResult(
            name=job_name if key == TRAINED_STEP else step_name(members[0]),
            calls=len(members),
            cost_usd=sum(cost for cost, _ in priced),
            fit=fit,
            reason=reason,
        )
        steps.append(step)
    total = sum(step.cost_usd for step in steps)
    for step in steps:
        step.cost_share = step.cost_usd / total if total else 0.0
    order = list(Fit)
    steps.sort(key=lambda step: (order.index(step.fit), -step.cost_usd, -step.calls))
    return ScanReport(
        calls=sum(step.calls for step in steps),
        cost_usd=total,
        estimated_costs=estimated,
        steps=steps,
    )
