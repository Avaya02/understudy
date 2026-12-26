"""The scan command: rank an agent's steps by whether a small model could take them over."""

from rich.markup import escape
from rich.table import Table

from understudy.commands.shared import console, stop
from understudy.config import load_config
from understudy.paths import calls_path
from understudy.scan import SCAN_FILE, Fit, ScanReport, scan
from understudy.schemas import Trace
from understudy.traces import read_jsonl

COLOURS = {Fit.GOOD: "green", Fit.MAYBE: "yellow", Fit.HAS_STUDENT: "cyan"}


def scan_command() -> None:
    """Show which of an agent's steps cost the most, and which a small model could take over."""
    config = load_config()
    traces = read_jsonl(calls_path(config), Trace)
    if not any(trace.output for trace in traces):
        stop("No answered calls yet.", "Run: understudy serve, or understudy import <file>")
    big_name = config.router.big_model
    report = scan(
        traces,
        config.get_model(big_name),
        set(config.models),
        config.router.student,
        f"The trained job ({config.job.split('.')[-1]})",
    )
    path = config.pipeline.runs_dir / SCAN_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    console.print(scan_table(report))
    if report.estimated_costs:
        console.print(
            f"{report.estimated_costs} calls had no cost in their log, "
            f"so they are priced as if {big_name} had answered."
        )
    console.print(advice(report))
    console.print(
        f"Read {len(traces)} calls, {len(report.steps)} steps, "
        f"${report.cost_usd:.4f} spent. Wrote {path}, cost $0."
    )


def scan_table(report: ScanReport) -> Table:
    """One row per step, best candidate first."""
    table = Table(title="Which steps could a small model take over?", show_lines=True)
    for column in ["Step", "Calls", "Spent", "Of total", "Verdict", "Why"]:
        is_number = column in {"Calls", "Spent", "Of total"}
        table.add_column(column, justify="right" if is_number else "left")
    for step in report.steps:
        colour = COLOURS.get(step.fit, "white")
        table.add_row(
            escape(step.name),
            str(step.calls),
            f"${step.cost_usd:.4f}",
            f"{step.cost_share:.0%}",
            f"[{colour}]{step.fit.value}[/{colour}]",
            escape(step.reason),
        )
    return table


def advice(report: ScanReport) -> str:
    """What to do next, in one or two sentences."""
    good = [step for step in report.steps if step.fit == Fit.GOOD]
    if not good:
        return "No step without a student is a clear fit for a small model."
    best = good[0]
    return (
        f'Start with "{escape(best.name)}": {best.cost_share:.0%} of the spend. '
        "This is a guess from the log. Only an eval on confirmed answers proves it."
    )
