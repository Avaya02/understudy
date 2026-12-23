from pathlib import Path

import pytest

from understudy.config import load_config
from understudy.curate import CurateError, curate
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.layouts import LAYOUTS
from understudy.schemas import CheckedTrace, CheckResult, Trace

CONFIG = load_config(Path(__file__).parent.parent / "understudy.toml")


def make_checked(count: int, passed: bool = True, model: str = "qwen-9b") -> list[CheckedTrace]:
    checked_traces = []
    for invoice in generate_invoices(count, seed=8):
        trace = Trace(
            model=model,
            input=invoice.text,
            output=invoice.answer.model_dump_json(),
            latency_ms=1,
            input_tokens=1,
            output_tokens=1,
            cost_usd=0.0,
            metadata={"invoice_id": invoice.id, "layout_id": invoice.layout_id},
        )
        checks = [CheckResult(field="cgst", passed=passed)]
        checked_traces.append(CheckedTrace(trace=trace, checks=checks, passed=passed))
    return checked_traces


def test_gemini_outputs_are_refused() -> None:
    with pytest.raises(CurateError, match="never be training data"):
        curate(JOB, make_checked(4, model="gemini"), CONFIG, "gemini")


def test_only_the_configured_teacher_is_allowed() -> None:
    with pytest.raises(CurateError, match="Only the configured teacher"):
        curate(JOB, make_checked(4), CONFIG, "qwen-2b")


def test_agent_traces_are_refused_with_a_clear_reason() -> None:
    # The agent's traces hold router answers (student or Gemini), never the teacher's.
    with pytest.raises(CurateError, match="Only the configured teacher"):
        curate(JOB, make_checked(4, model="gemini"), CONFIG, "agent")


def test_heldout_layouts_never_reach_training() -> None:
    train, validation, summary = curate(JOB, make_checked(2 * len(LAYOUTS)), CONFIG, "qwen-9b")
    layouts = {example.metadata["layout_id"] for example in train + validation}
    assert layouts.isdisjoint(CONFIG.pipeline.heldout_layouts)
    assert summary.heldout_dropped == 6


def test_failed_traces_are_dropped() -> None:
    _, _, summary = curate(JOB, make_checked(13, passed=False), CONFIG, "qwen-9b")
    assert summary.failed_checks == 10
    assert summary.train + summary.validation == 0


def test_duplicates_are_dropped() -> None:
    checked_traces = make_checked(9)
    _, _, summary = curate(JOB, checked_traces + checked_traces[:3], CONFIG, "qwen-9b")
    assert summary.duplicates == 3


def test_examples_are_system_user_assistant_with_clean_json() -> None:
    train, validation, summary = curate(JOB, make_checked(3 * len(LAYOUTS)), CONFIG, "qwen-9b")
    assert summary.train + summary.validation == 3 * (len(LAYOUTS) - 3)
    assert len(validation) == round(3 * (len(LAYOUTS) - 3) * CONFIG.pipeline.validation_share)
    roles = [message.role for message in train[0].messages]
    assert roles == ["system", "user", "assistant"]
    assert train[0].messages[2].content.startswith('{"invoice_number"')


def test_eval_set_invoices_never_reach_training() -> None:
    checked_traces = make_checked(3)
    reserved = {checked_traces[0].trace.input}
    train, validation, summary = curate(JOB, checked_traces, CONFIG, "qwen-9b", reserved)
    trained_ids = {example.metadata["invoice_id"] for example in train + validation}
    assert summary.reserved == 1
    assert checked_traces[0].trace.metadata["invoice_id"] not in trained_ids
