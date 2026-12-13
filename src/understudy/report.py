"""The report card: build it from model scores, save it as JSON, and lay it out as Rich tables."""

from pathlib import Path

from rich.table import Table

from understudy.schemas import ModelScore, Report, utc_now

INVOICES_PER_COST_UNIT = 1000


def build_report(scores: list[ModelScore]) -> Report:
    """Combine model scores into one report card, weakest model first."""
    ordered = sorted(scores, key=lambda score: score.overall_accuracy)
    created_at = utc_now()
    return Report(
        run_id=created_at.strftime("%Y%m%d-%H%M%S"),
        created_at=created_at,
        scores=ordered,
        total_cost_usd=sum(score.cost_usd for score in scores),
    )


def save_report(report: Report, runs_dir: Path) -> Path:
    """Write runs/<run_id>/report.json and return its path."""
    path = runs_dir / report.run_id / "report.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_latest_report(runs_dir: Path) -> Report | None:
    """Return the newest saved report card, or None when there is none yet."""
    paths = sorted(runs_dir.glob("*/report.json"))
    if not paths:
        return None
    return Report.model_validate_json(paths[-1].read_text(encoding="utf-8"))


def cost_per_thousand(score: ModelScore) -> float:
    """What this model would cost for 1,000 invoices at the measured rate."""
    if score.invoices_scored == 0:
        return 0.0
    return score.cost_usd / score.invoices_scored * INVOICES_PER_COST_UNIT


def summary_table(report: Report, labels: dict[str, str]) -> Table:
    """One row per model: accuracy, fully-correct share, checker pass, latency, cost."""
    table = Table(title=f"Report card {report.run_id} (held-out layouts only)")
    table.add_column("Model")
    for heading in ["Field accuracy", "Invoices fully right", "Checker pass", "Latency", "$/1k"]:
        table.add_column(heading, justify="right")
    for score in report.scores:
        table.add_row(
            labels.get(score.model) or score.model,
            f"{score.overall_accuracy:.1%}",
            f"{score.fully_correct_rate:.1%}",
            f"{score.checker_pass_rate:.1%}",
            f"{score.mean_latency_ms / 1000:.2f}s",
            f"${cost_per_thousand(score):.2f}",
        )
    return table


def field_table(report: Report) -> Table:
    """Accuracy per field, one column per model."""
    table = Table(title="Accuracy by field")
    table.add_column("Field")
    for score in report.scores:
        table.add_column(score.model, justify="right")
    if report.scores:
        for field in report.scores[0].field_accuracy:
            row = [f"{score.field_accuracy.get(field, 0):.0%}" for score in report.scores]
            table.add_row(field, *row)
    return table
