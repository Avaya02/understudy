"""Turn checked teacher traces into training data: keep passes, drop duplicates, split by layout."""

import random
from dataclasses import dataclass

from understudy.config import Config
from understudy.evaluate import parse_or_none
from understudy.models.prompts import build_system_prompt, build_user_prompt
from understudy.schemas import ChatExample, ChatMessage, CheckedTrace


class CurateError(Exception):
    """Raised when the traces cannot legally or safely become training data."""


@dataclass
class CurateSummary:
    """Counts for the CLI's closing summary."""

    read: int = 0
    failed_checks: int = 0
    duplicates: int = 0
    heldout_dropped: int = 0
    reserved: int = 0
    train: int = 0
    validation: int = 0


def check_teacher_allowed(config: Config, model_name: str) -> None:
    """Refuse any teacher whose outputs we may not train on."""
    # Gemini's terms bar using its outputs to build competing models.
    is_known = model_name in config.models
    if is_known and config.get_model(model_name).provider == "gemini":
        raise CurateError(
            f"{model_name} is a Gemini model; its outputs must never be training data."
        )
    if model_name != config.pipeline.teacher:
        raise CurateError(
            f"Only the configured teacher ({config.pipeline.teacher}) may be curated."
        )


def to_example(checked: CheckedTrace) -> ChatExample:
    """Build one chat example; the answer is re-serialised so every target looks the same."""
    extraction = parse_or_none(checked.trace.output)
    if extraction is None:
        raise CurateError(f"Trace {checked.trace.trace_id} passed checks but does not parse.")
    return ChatExample(
        messages=[
            ChatMessage(role="system", content=build_system_prompt()),
            ChatMessage(role="user", content=build_user_prompt(checked.trace.input)),
            ChatMessage(role="assistant", content=extraction.model_dump_json()),
        ],
        metadata={key: checked.trace.metadata.get(key, "") for key in ["invoice_id", "layout_id"]},
    )


def curate(
    checked_traces: list[CheckedTrace],
    config: Config,
    model_name: str,
    reserved: set[str] | None = None,
    seed: int = 0,
) -> tuple[list[ChatExample], list[ChatExample], CurateSummary]:
    """Return (train, validation) examples from passing traces on training layouts only.

    reserved holds the text of every eval-set invoice, which must never be trained on.
    """
    check_teacher_allowed(config, model_name)
    heldout = set(config.pipeline.heldout_layouts)
    summary = CurateSummary(read=len(checked_traces))
    seen_inputs = set()
    examples = []
    for checked in checked_traces:
        if checked.trace.metadata.get("layout_id") in heldout:
            summary.heldout_dropped += 1
        elif reserved and checked.trace.input in reserved:
            summary.reserved += 1
        elif not checked.passed:
            summary.failed_checks += 1
        elif checked.trace.input in seen_inputs:
            summary.duplicates += 1
        else:
            seen_inputs.add(checked.trace.input)
            examples.append(to_example(checked))
    random.Random(seed).shuffle(examples)
    validation_count = round(len(examples) * config.pipeline.validation_share)
    validation, train = examples[:validation_count], examples[validation_count:]
    summary.train, summary.validation = len(train), len(validation)
    return train, validation, summary
