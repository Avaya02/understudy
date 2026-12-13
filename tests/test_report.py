from pathlib import Path

from understudy.evaluate import score_model
from understudy.invoices.generator import generate_invoices
from understudy.report import build_report, cost_per_thousand, load_latest_report, save_report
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
    score = score_model("fake", traces, {invoice.id: invoice for invoice in invoices})
    assert score.fully_correct_rate == 0.75
    assert score.overall_accuracy == 0.75
    assert score.checker_pass_rate == 0.75
    assert score.mean_latency_ms == 100
