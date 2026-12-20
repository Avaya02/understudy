"""The understudy command line: one command per pipeline stage."""

import time
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from understudy.agent.commands import agent_command
from understudy.checker import FIELDS, check_reply
from understudy.config import Config, load_config
from understudy.curate import CurateError, curate
from understudy.evaluate import parse_or_none, score_fields, score_model
from understudy.invoices.generator import generate_invoices
from understudy.models.factory import build_client
from understudy.models.prompts import build_system_prompt
from understudy.report import (
    build_report,
    field_table,
    go_live_table,
    go_live_verdict,
    load_latest_report,
    save_report,
    summary_table,
)
from understudy.router.commands import demo_export, replay_command, serve
from understudy.runner import run_model
from understudy.schemas import CheckedTrace, Invoice, ModelScore, Trace
from understudy.traces import read_jsonl, write_jsonl

app = typer.Typer(help="Train a small model to replace a big one on one narrow job.")
console = Console()
CONFIRM_ABOVE_USD = 1.0
EXPECTED_OUTPUT_TOKENS = 600
CHARACTERS_PER_TOKEN = 4


def invoices_path(config: Config) -> Path:
    return config.pipeline.data_dir / "invoices.jsonl"


def traces_path(config: Config, model_name: str) -> Path:
    return config.pipeline.data_dir / "traces" / f"{model_name}.jsonl"


def checked_path(config: Config, model_name: str) -> Path:
    return config.pipeline.data_dir / "checked" / f"{model_name}.jsonl"


def scores_dir(config: Config) -> Path:
    return config.pipeline.runs_dir / "scores"


def model_labels(config: Config) -> dict[str, str]:
    return {name: settings.label for name, settings in config.models.items()}


def load_invoices(config: Config) -> list[Invoice]:
    """Read the generated invoices, or stop with a hint to run generate."""
    invoices = read_jsonl(invoices_path(config), Invoice)
    if not invoices:
        console.print("[red]No invoices yet.[/red] Run: understudy generate --count 200")
        raise typer.Exit(1)
    return invoices


def select_split(invoices: list[Invoice], config: Config, split: str) -> list[Invoice]:
    """Pick train-layout invoices, held-out-layout invoices, or all of them."""
    heldout = set(config.pipeline.heldout_layouts)
    if split == "train":
        return [invoice for invoice in invoices if invoice.layout_id not in heldout]
    if split == "heldout":
        return [invoice for invoice in invoices if invoice.layout_id in heldout]
    return invoices


def estimate_run_cost(config: Config, model_name: str, invoices: list[Invoice]) -> float:
    """A rough upper estimate of what a run will cost, before any call is made."""
    settings = config.get_model(model_name)
    system_characters = len(build_system_prompt())
    input_tokens = sum(
        (system_characters + len(invoice.text)) / CHARACTERS_PER_TOKEN for invoice in invoices
    )
    output_tokens = EXPECTED_OUTPUT_TOKENS * len(invoices)
    return (
        input_tokens * settings.input_usd_per_million
        + output_tokens * settings.output_usd_per_million
    ) / 1_000_000


def run_with_progress(
    config: Config, model_name: str, invoices: list[Invoice], workers: int, yes: bool
) -> list[Trace]:
    """Confirm the cost if needed, run the model with a progress bar, print a summary."""
    estimate = estimate_run_cost(config, model_name, invoices)
    if estimate > CONFIRM_ABOVE_USD and not yes:
        typer.confirm(f"This run may cost up to ${estimate:.2f}. Continue?", abort=True)
    client = build_client(model_name, config)
    model_id = config.get_model(model_name).model_id
    path = traces_path(config, model_name)
    with Progress(console=console) as progress:
        task = progress.add_task(f"{model_name} on {len(invoices)} invoices", total=len(invoices))
        traces, summary = run_model(
            client, model_id, invoices, path, workers, lambda: progress.advance(task)
        )
    console.print(
        f"Read {len(invoices)} invoices. Wrote {summary.new_calls} new traces to {path} "
        f"({summary.cached} cached, {summary.errors} errors) in {summary.seconds:.1f}s, "
        f"cost ${summary.cost_usd:.4f}."
    )
    return traces


@app.command()
def generate(count: int = 200, seed: int = 0) -> None:
    """Write synthetic invoices and their answer keys."""
    started = time.perf_counter()
    config = load_config()
    invoices = generate_invoices(count, seed)
    path = invoices_path(config)
    write_jsonl(path, invoices)
    heldout = set(config.pipeline.heldout_layouts)
    table = Table(title="Invoices by layout")
    table.add_column("Layout")
    table.add_column("Split")
    table.add_column("Count", justify="right")
    for layout_id in sorted({invoice.layout_id for invoice in invoices}):
        layout_count = sum(1 for invoice in invoices if invoice.layout_id == layout_id)
        split = "held out" if layout_id in heldout else "train"
        table.add_row(layout_id, split, str(layout_count))
    console.print(table)
    console.print(
        f"Wrote {len(invoices)} synthetic invoices to {path} "
        f"in {time.perf_counter() - started:.1f}s, cost $0."
    )


@app.command()
def teach(
    model: str = "",
    limit: int = 0,
    split: str = "train",
    workers: int = 0,
    yes: bool = False,
) -> None:
    """Run the teacher on invoices and save every call as a trace."""
    config = load_config()
    model_name = model or config.pipeline.teacher
    invoices = select_split(load_invoices(config), config, split)
    if limit:
        invoices = invoices[:limit]
    run_with_progress(config, model_name, invoices, workers or config.pipeline.workers, yes)


@app.command()
def check(model: str = "") -> None:
    """Run the label-free checker on a model's traces and show how it did."""
    started = time.perf_counter()
    config = load_config()
    model_name = model or config.pipeline.teacher
    invoices_by_id = {invoice.id: invoice for invoice in load_invoices(config)}
    traces = read_jsonl(traces_path(config, model_name), Trace)
    if not traces:
        console.print(f"[red]No traces for {model_name}.[/red] Run: understudy teach")
        raise typer.Exit(1)
    checked_traces = []
    checker_passes = {field: 0 for field in FIELDS}
    correct = {field: 0 for field in FIELDS}
    passed_and_fully_correct = 0
    for trace in traces:
        invoice = invoices_by_id[trace.metadata["invoice_id"]]
        checks = check_reply(trace.output, invoice.text)
        passed = all(result.passed for result in checks)
        checked_traces.append(CheckedTrace(trace=trace, checks=checks, passed=passed))
        # The answer key is used only to grade the checker, never to decide a pass.
        scores = score_fields(parse_or_none(trace.output), invoice.answer)
        for result in checks:
            checker_passes[result.field] += result.passed
            correct[result.field] += scores[result.field]
        if passed and all(scores.values()):
            passed_and_fully_correct += 1
    write_jsonl(checked_path(config, model_name), checked_traces)
    print_check_table(model_name, len(traces), checker_passes, correct)
    passed_count = sum(1 for checked in checked_traces if checked.passed)
    precision = passed_and_fully_correct / passed_count if passed_count else 0.0
    console.print(
        f"Checked {len(traces)} traces: {passed_count} passed every check. "
        f"Of those, {precision:.0%} match the answer key exactly (checker precision). "
        f"Wrote {checked_path(config, model_name)} in {time.perf_counter() - started:.1f}s, "
        "cost $0."
    )


def print_check_table(
    model_name: str, total: int, checker_passes: dict[str, int], correct: dict[str, int]
) -> None:
    """Show, per field, how often the checker passed it and how often it was really right."""
    table = Table(title=f"Checker results for {model_name}")
    table.add_column("Field")
    table.add_column("Checker pass", justify="right")
    table.add_column("Actually correct", justify="right")
    for field in FIELDS:
        table.add_row(
            field, f"{checker_passes[field] / total:.0%}", f"{correct[field] / total:.0%}"
        )
    console.print(table)


@app.command(name="curate")
def curate_command(model: str = "") -> None:
    """Build train and validation sets from the teacher's checked traces."""
    started = time.perf_counter()
    config = load_config()
    model_name = model or config.pipeline.teacher
    checked_traces = read_jsonl(checked_path(config, model_name), CheckedTrace)
    if not checked_traces:
        console.print(f"[red]No checked traces for {model_name}.[/red] Run: understudy check")
        raise typer.Exit(1)
    try:
        train, validation, summary = curate(checked_traces, config, model_name)
    except CurateError as error:
        console.print(f"[red]{error}[/red]")
        raise typer.Exit(1) from error
    curated_dir = config.pipeline.data_dir / "curated"
    write_jsonl(curated_dir / "train.jsonl", train)
    write_jsonl(curated_dir / "validation.jsonl", validation)
    console.print(
        f"Read {summary.read} checked traces. Dropped {summary.failed_checks} that failed checks, "
        f"{summary.duplicates} duplicates and {summary.heldout_dropped} from held-out layouts. "
        f"Wrote {summary.train} train and {summary.validation} validation examples to "
        f"{curated_dir} in {time.perf_counter() - started:.1f}s, cost $0."
    )


@app.command(name="eval")
def eval_command(
    model: Annotated[str, typer.Option(help="A model name from understudy.toml")],
    limit: int = 0,
    workers: int = 0,
    yes: bool = False,
) -> None:
    """Score a model on held-out layouts it never trained on."""
    config = load_config()
    all_invoices = load_invoices(config)
    invoices = select_split(all_invoices, config, "heldout")[: limit or config.pipeline.eval_count]
    traces = run_with_progress(config, model, invoices, workers or config.pipeline.workers, yes)
    score = score_model(model, traces, {invoice.id: invoice for invoice in all_invoices})
    path = scores_dir(config) / f"{model}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(score.model_dump_json(indent=2), encoding="utf-8")
    console.print(
        f"{model}: field accuracy {score.overall_accuracy:.1%}, "
        f"invoices fully right {score.fully_correct_rate:.1%}, "
        f"checker pass {score.checker_pass_rate:.1%}. Wrote {path}."
    )


@app.command()
def report(rebuild: bool = True) -> None:
    """Build the report card from every model's latest scores and print it."""
    config = load_config()
    score_paths = sorted(scores_dir(config).glob("*.json"))
    if rebuild and score_paths:
        scores = [ModelScore.model_validate_json(path.read_text()) for path in score_paths]
        student_scores = [score for score in scores if score.model == config.router.student]
        verdict = go_live_verdict(student_scores[0], config.go_live) if student_scores else None
        card = build_report(scores, verdict)
        path = save_report(card, config.pipeline.runs_dir)
    else:
        card = load_latest_report(config.pipeline.runs_dir)
        path = None
    if card is None:
        console.print("[red]No scores yet.[/red] Run: understudy eval --model regex")
        raise typer.Exit(1)
    console.print(summary_table(card, model_labels(config)))
    console.print(field_table(card))
    if card.go_live:
        console.print(go_live_table(card.go_live))
    where = f"Wrote {path}" if path else "Loaded the latest report"
    console.print(f"{where}. Models: {len(card.scores)}. Run cost ${card.total_cost_usd:.4f}.")


@app.command(name="train")
def train_command() -> None:
    """LoRA-train the student. GPU pod only, inside the environment pod_setup.sh builds."""
    from understudy.train.lora import main

    try:
        main()
    except ImportError as error:
        console.print(
            "[red]Training libraries are missing.[/red] Run this on the GPU pod with: "
            ".venv-train/bin/python -m understudy.train.lora"
        )
        raise typer.Exit(1) from error


# The router's and the agent's commands live beside their code; registering them keeps one CLI.
app.command(name="serve")(serve)
app.command(name="replay")(replay_command)
app.command(name="demo-export")(demo_export)
app.command(name="agent")(agent_command)
