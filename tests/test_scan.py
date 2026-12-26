import json

import pytest

from understudy.answer_shape import is_copied
from understudy.config import ModelSettings
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.scan import Fit, ScanReport, scan
from understudy.schemas import Trace

BIG = ModelSettings(
    provider="openai_compat", model_id="b", input_usd_per_million=1, output_usd_per_million=2
)


def call(system: str, question: str, answer: str, cost: float = 0.01, tools: str = "") -> Trace:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
    return logged(messages, answer, cost, tools)


def logged(messages: list[dict], answer: str, cost: float = 0.01, tools: str = "") -> Trace:
    return Trace(
        model="big",
        input=json.dumps(messages),
        output=answer,
        latency_ms=1,
        input_tokens=100,
        output_tokens=50,
        cost_usd=cost,
        metadata={"step": "other", "tools": tools},
    )


def run_scan(traces: list[Trace]) -> ScanReport:
    return scan(traces, BIG, {"big", "student"}, "student", "the job")


def only_step(traces: list[Trace]) -> tuple[Fit, str]:
    [step] = run_scan(traces).steps
    return step.fit, step.reason


def test_a_step_that_picks_from_a_list_is_a_good_fit() -> None:
    kinds = ["billing", "delivery"]
    traces = [call("Sort tickets.", f"Ticket {n}", kinds[n % 2]) for n in range(12)]
    assert only_step(traces)[0] == Fit.GOOD


def test_a_step_that_copies_from_its_input_is_a_good_fit() -> None:
    traces = []
    for n in range(12):
        answer = json.dumps({"order": f"A-{n}", "total": f"{n + 1}500.00", "due": "2026-12-01"})
        traces.append(call("Read orders.", f"Order a-{n}, total {n + 1},500.00, 1 Dec", answer))
    assert only_step(traces)[0] == Fit.GOOD


def test_a_step_that_writes_free_text_stays_on_the_big_model() -> None:
    traces = [
        call("Write emails.", f"Customer {n}", json.dumps({"body": f"Dear friend, thanks {n}!"}))
        for n in range(12)
    ]
    fit, reason = only_step(traces)
    assert fit == Fit.KEEP
    assert "body" in reason


def test_a_step_with_one_free_text_field_is_a_maybe() -> None:
    traces = []
    for n in range(12):
        answer = {"kind": "refund", "order": f"A-{n}", "why": f"They sounded upset about it, {n}"}
        traces.append(call("Sort.", f"Order A-{n}", json.dumps(answer)))
    fit, reason = only_step(traces)
    assert fit == Fit.MAYBE
    assert reason.endswith("why.")


def test_steps_that_use_tools_or_talk_are_kept() -> None:
    tooled = [call("Plan.", f"Task {n}", "[]", tools="search") for n in range(12)]
    assert only_step(tooled)[0] == Fit.KEEP
    chat = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]
    talking = [logged([*chat, {"role": "user", "content": str(n)}], "yes") for n in range(12)]
    assert "conversation" in only_step(talking)[1]


def test_a_few_calls_are_not_judged() -> None:
    assert only_step([call("Sort.", "x", "yes")] * 3)[0] == Fit.TOO_FEW


def test_calls_with_the_same_step_name_are_one_step() -> None:
    traces = [call(f"You work for {name}. Sort.", "x", "yes") for name in "abcdefghijkl"]
    assert len(run_scan(traces).steps) == 12
    for trace in traces:
        trace.metadata["step_name"] = "sort_tickets"
    [step] = run_scan(traces).steps
    assert (step.name, step.calls, step.fit) == ("sort_tickets", 12, Fit.GOOD)


def test_prompts_that_differ_only_in_numbers_are_one_step() -> None:
    traces = [call(f"Today is 2026-12-{n}. Sort tickets.", "x", "yes") for n in range(10, 22)]
    [step] = run_scan(traces).steps
    assert step.calls == 12
    assert step.name.startswith("Today is")


def test_good_fits_come_first_then_the_most_expensive() -> None:
    cheap = [call("Cheap list.", "x", "yes", cost=0.01) for _ in range(12)]
    costly = [call("Costly list.", "x", "yes", cost=0.02) for _ in range(12)]
    writer = [call("Writer.", str(n), f"Once upon a time {n * 7}x", cost=9) for n in range(12)]
    report = run_scan(cheap + writer + costly)
    assert [step.name for step in report.steps] == ["Costly list.", "Cheap list.", "Writer."]
    assert sum(step.cost_share for step in report.steps) == pytest.approx(1)


def trained(model: str) -> list[Trace]:
    traces = []
    for invoice in generate_invoices(30, seed=8):
        answer = invoice.answer.model_dump_json()
        trace = call("", invoice.text, answer).model_copy(
            update={"input": invoice.text, "model": model, "metadata": {"step": "trained"}}
        )
        traces.append(trace)
    return traces


def test_the_invoice_job_itself_is_judged_a_good_fit() -> None:
    [step] = run_scan(trained("big")).steps
    assert (step.name, step.fit) == ("the job", Fit.GOOD), step.reason


def test_a_step_the_student_already_answers_says_so() -> None:
    [step] = run_scan(trained("student")).steps
    assert step.fit == Fit.HAS_STUDENT
    assert "30 of 30" in step.reason


def test_a_log_without_costs_is_priced_as_the_big_model() -> None:
    row = call("Sort.", "x", "yes", cost=0).model_copy(update={"model": "theirs"})
    report = run_scan([row])
    assert report.estimated_costs == 1
    assert report.cost_usd == pytest.approx((100 * 1 + 50 * 2) / 1_000_000)


def test_values_are_matched_whatever_their_style() -> None:
    question = "Total Rs 1,18,000.50 for Steel  Bolts"
    assert is_copied("118000.50", question)
    assert is_copied("steel bolts", question)
    assert not is_copied("18", question)
    assert not is_copied("copper wire", question)
