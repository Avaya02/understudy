from pathlib import Path

from understudy.config import GoLiveSettings
from understudy.evaluate import score_model
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.report import (
    build_report,
    cost_per_thousand,
    go_live_verdict,
    load_latest_report,
    save_report,
)
from understudy.schemas import ModelScore, Trace


def make_score(model: str, accuracy: float, cost: float = 0.0) -> ModelScore:
    return ModelScore(
        model=model,
        invoices_scored=100,
        overall_accuracy=accuracy,
        field_accuracy={"cgst": accuracy},
        mean_latency_ms=10,
        cost_usd=cost,
    )


def test_report_orders_weakest_first_and_sums_cost() -> None:
    report = build_report([make_score("gemini", 0.95, 0.1), make_score("regex", 0.5)])
    assert [score.model for score in report.scores] == ["regex", "gemini"]
    assert report.total_cost_usd == 0.1


def test_save_then_load_latest(tmp_path: Path) -> None:
    report = build_report([make_score("regex", 0.5)])
    path = save_report(report, tmp_path)
    assert path.name == "report.json"
    assert load_latest_report(tmp_path) == report


def test_no_report_yet(tmp_path: Path) -> None:
    assert load_latest_report(tmp_path) is None


def test_cost_per_thousand_invoices() -> None:
    assert cost_per_thousand(make_score("gemini", 0.9, cost=0.25)) == 2.5


def test_score_model_counts_right_and_wrong_answers() -> None:
    invoices = generate_invoices(4, seed=3)
    traces = []
    for index, invoice in enumerate(invoices):
        output = invoice.answer.model_dump_json() if index < 3 else "not json"
        traces.append(
            Trace(
                model="fake",
                input=invoice.text,
                output=output,
                latency_ms=100,
                input_tokens=1,
                output_tokens=1,
                cost_usd=0.01,
                metadata={"invoice_id": invoice.id},
            )
        )
    score = score_model(JOB, "fake", traces, {invoice.id: invoice for invoice in invoices})
    assert score.fully_correct_rate == 0.75
    assert score.overall_accuracy == 0.75
    assert score.checker_pass_rate == 0.75
    assert score.mean_latency_ms == 100
    assert score.checker_precision == 1.0


def test_checker_precision_is_zero_when_nothing_passes() -> None:
    invoice = generate_invoices(1, seed=3)[0]
    trace = Trace(
        model="fake",
        input=invoice.text,
        output="not json",
        latency_ms=1,
        input_tokens=1,
        output_tokens=1,
        cost_usd=0.0,
        metadata={"invoice_id": invoice.id},
    )
    assert score_model(JOB, "fake", [trace], {invoice.id: invoice}).checker_precision == 0.0


def test_go_live_verdict_needs_every_line_to_pass() -> None:
    bar = GoLiveSettings(min_checker_pass_rate=0.75, min_checker_precision=0.95)
    ready = make_score("student", 0.9).model_copy(
        update={"checker_pass_rate": 0.8, "checker_precision": 0.97}
    )
    not_ready = ready.model_copy(update={"checker_pass_rate": 0.62})
    assert go_live_verdict(ready, bar).passed is True
    verdict = go_live_verdict(not_ready, bar)
    assert verdict.passed is False
    assert [check.passed for check in verdict.checks] == [False, True]


def test_go_live_also_needs_every_frozen_exam() -> None:
    bar = GoLiveSettings(min_checker_pass_rate=0.75, min_checker_precision=0.95)
    ready = make_score("student", 0.9).model_copy(
        update={"checker_pass_rate": 0.9, "checker_precision": 0.97}
    )
    weak = ready.model_copy(update={"checker_pass_rate": 0.62})
    assert go_live_verdict(ready, bar, {"frozen/exam-v1": ready}).passed is True
    assert go_live_verdict(ready, bar, {"frozen/exam-v1": weak}).passed is False
    not_taken = go_live_verdict(ready, bar, {"frozen/exam-v1": None})
    assert not_taken.passed is False
    assert "not scored" in not_taken.checks[-1].name


def test_a_frozen_exam_also_needs_checker_precision() -> None:
    bar = GoLiveSettings(min_checker_pass_rate=0.75, min_checker_precision=0.95)
    ready = make_score("student", 0.9).model_copy(
        update={"checker_pass_rate": 0.9, "checker_precision": 0.97}
    )
    imprecise = ready.model_copy(update={"checker_precision": 0.9})
    assert go_live_verdict(ready, bar, {"frozen/exam-v1": imprecise}).passed is False


def test_a_perfect_score_on_a_tiny_exam_does_not_clear_the_bar() -> None:
    perfect = make_score("student", 1.0).model_copy(
        update={"checker_pass_rate": 1.0, "checker_precision": 1.0, "invoices_scored": 6}
    )
    verdict = go_live_verdict(perfect, GoLiveSettings(min_exam_size=100))
    assert verdict.passed is False
    assert verdict.checks[-1].name == "Exam size, 6 of 100 needed"
