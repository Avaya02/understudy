"""The report card: build it from model scores, save it as JSON, and lay it out as Rich tables."""

from pathlib import Path

from rich.table import Table

from understudy.config import GoLiveSettings
from understudy.schemas import GateVerdict, GoLiveCheck, GoLiveVerdict, ModelScore, Report, utc_now

INVOICES_PER_COST_UNIT = 1000


def make_check(name: str, value: float, minimum: float) -> GoLiveCheck:
    """One line of the go-live bar."""
    return GoLiveCheck(name=name, value=value, minimum=minimum, passed=value >= minimum)


def go_live_verdict(
    score: ModelScore, bar: GoLiveSettings, frozen: dict[str, ModelScore | None] | None = None
) -> GoLiveVerdict:
    """Compare the student with the go-live bar, on today's exam and on every frozen past one.

    A frozen exam the student has not taken yet counts as failed, and so does a tiny exam.
    """
    checks = [
        make_check("Checker pass rate", score.checker_pass_rate, bar.min_checker_pass_rate),
        make_check("Checker precision", score.checker_precision, bar.min_checker_precision),
    ]
    if score.invoices_scored < bar.min_exam_size:
        size = f"Exam size, {score.invoices_scored} of {bar.min_exam_size} needed"
        checks.append(make_check(size, score.invoices_scored / bar.min_exam_size, 1.0))
    for name, frozen_score in (frozen or {}).items():
        pass_rate = frozen_score.checker_pass_rate if frozen_score else 0.0
        precision = frozen_score.checker_precision if frozen_score else 0.0
        where = name if frozen_score else f"{name} (not scored)"
        checks.append(
            make_check(f"Checker pass rate, {where}", pass_rate, bar.min_checker_pass_rate)
        )
        checks.append(
            make_check(f"Checker precision, {where}", precision, bar.min_checker_precision)
        )
    return GoLiveVerdict(
        model=score.model, checks=checks, passed=all(check.passed for check in checks)
    )


def build_report(scores: list[ModelScore], go_live: GoLiveVerdict | None = None) -> Report:
    """Combine model scores into one report card, weakest model first."""
    ordered = sorted(scores, key=lambda score: score.overall_accuracy)
    created_at = utc_now()
    return Report(
        run_id=created_at.strftime("%Y%m%d-%H%M%S"),
        created_at=created_at,
        scores=ordered,
        total_cost_usd=sum(score.cost_usd for score in scores),
        go_live=go_live,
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
    table = Table(title=f"Report card {report.run_id}")
    table.add_column("Model")
    headings = ["Field accuracy", "Invoices fully right", "Checker pass", "Checker precision"]
    for heading in [*headings, "Latency", "$/1k"]:
        table.add_column(heading, justify="right")
    for score in report.scores:
        table.add_row(
            labels.get(score.model) or score.model,
            f"{score.overall_accuracy:.1%}",
            f"{score.fully_correct_rate:.1%}",
            f"{score.checker_pass_rate:.1%}",
            f"{score.checker_precision:.1%}",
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


def layout_table(report: Report) -> Table:
    """Invoices fully right per held-out layout, one column per model."""
    table = Table(title="Invoices fully right by layout")
    table.add_column("Layout")
    for score in report.scores:
        table.add_column(score.model, justify="right")
    for layout_id in report.scores[0].layout_accuracy:
        row = [f"{score.layout_accuracy.get(layout_id, 0):.0%}" for score in report.scores]
        table.add_row(layout_id, *row)
    return table


def gate_table(verdict: GateVerdict) -> Table:
    """The eval gate, set by set: the current student against the candidate."""
    outcome = "may replace it" if verdict.passed else "may NOT replace it"
    table = Table(title=f"{verdict.candidate} against {verdict.current}: {outcome}")
    for heading in ["Eval set", "Invoices", verdict.current, verdict.candidate, "Result"]:
        table.add_column(heading, justify="left" if heading == "Eval set" else "right")
    for line in verdict.lines:
        result = "[green]better[/green]" if line.passed else "[red]not better[/red]"
        shares = [f"{line.current:.1%}", f"{line.candidate:.1%}"]
        table.add_row(line.set_name, str(line.invoices), *shares, result)
    return table


def go_live_table(verdict: GoLiveVerdict) -> Table:
    """The go-live bar, line by line, with the overall verdict in the title."""
    outcome = "ready for all traffic" if verdict.passed else "NOT ready: shadow or canary only"
    table = Table(title=f"Go-live bar for {verdict.model}: {outcome}")
    for heading in ["Check", "Measured", "Minimum", "Result"]:
        table.add_column(heading)
    for check in verdict.checks:
        result = "[green]pass[/green]" if check.passed else "[red]fail[/red]"
        table.add_row(check.name, f"{check.value:.1%}", f"{check.minimum:.0%}", result)
    return table
