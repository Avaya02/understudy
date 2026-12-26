"""Commands that make training data and train on it: generate, teach, check, curate, train."""

import time
from collections import Counter

from rich.table import Table

from understudy.commands.shared import console, load_inputs, run_with_progress, stop
from understudy.config import Config, load_config
from understudy.curate import CurateError, curate
from understudy.eval_sets import (
    REVIEWED,
    eval_set_names,
    known_invoices,
    reserved_texts,
    training_invoices,
)
from understudy.evaluate import CheckTally, check_traces
from understudy.jobs.base import load_job
from understudy.paths import Source, checked_path, curated_dir, invoices_path, traces_path
from understudy.schemas import CheckedTrace, Example, Trace
from understudy.traces import read_jsonl, write_jsonl


def generate_command(count: int = 200, seed: int = 0, layout: str = "", add: bool = False) -> None:
    """Write synthetic invoices and their answer keys. --add keeps the ones already there."""
    started = time.perf_counter()
    config = load_config()
    job = load_job(config.job)
    if job.generate is None:
        stop(f"{config.job} has no example generator.", "Bring your own logs instead.")
    if layout and layout not in job.layouts:
        stop(f"Unknown layout '{layout}'.", f"Known layouts: {', '.join(job.layouts)}")
    path = invoices_path(config)
    invoices = job.generate(count, seed, layout)
    if add:
        invoices = add_to_existing(read_jsonl(path, job.example_model), invoices, seed, layout)
    write_jsonl(path, invoices)
    console.print(layouts_table(invoices, config.pipeline.heldout_layouts))
    console.print(
        f"Made {count} synthetic invoices; {path} now holds {len(invoices)}. "
        f"Took {time.perf_counter() - started:.1f}s, cost $0."
    )


def add_to_existing(
    existing: list[Example], new: list[Example], seed: int, layout: str
) -> list[Example]:
    """Append the new invoices under ids that name their batch; a repeated batch adds nothing."""
    by_id = {invoice.id: invoice for invoice in existing}
    for index, invoice in enumerate(new):
        invoice_id = f"{layout or 'all'}-seed{seed}-{index:05d}"
        by_id.setdefault(invoice_id, invoice.model_copy(update={"id": invoice_id}))
    return list(by_id.values())


def layouts_table(invoices: list[Example], heldout: list[str]) -> Table:
    """How many invoices each layout has, and whether it is for training or the exam."""
    table = Table(title="Invoices by layout")
    table.add_column("Layout")
    table.add_column("Split")
    table.add_column("Count", justify="right")
    counts = Counter(invoice.layout_id for invoice in invoices)
    for layout_id in sorted(counts):
        split = "held out" if layout_id in heldout else "train"
        table.add_row(layout_id, split, str(counts[layout_id]))
    return table


def teach_command(
    model: str = "",
    limit: int = 0,
    source: Source = Source.PIPELINE,
    workers: int = 0,
    yes: bool = False,
) -> None:
    """Run the teacher on every invoice that may be trained on, and save each answer."""
    config = load_config()
    if source == Source.CALLS and REVIEWED not in eval_set_names(config):
        # Once a call is trained on it can never be a fair test, so the exam comes first.
        stop("Choose the exam before training on real calls.", "Run: understudy review")
    invoices = training_invoices(
        load_inputs(config, source), config.pipeline.heldout_layouts, reserved_texts(config)
    )
    if limit:
        invoices = invoices[:limit]
    run_with_progress(config, model or config.pipeline.teacher, invoices, workers, yes)


def check_command(model: str = "") -> None:
    """Run the label-free checker on a model's traces, or the agent's with --model agent."""
    started = time.perf_counter()
    config = load_config()
    model_name = model or config.pipeline.teacher
    traces = read_jsonl(traces_path(config, model_name), Trace)
    if not traces:
        command = "ingest" if model_name == "agent" else f"teach --model {model_name}"
        stop(f"No traces for {model_name}.", f"Run: understudy {command}")
    checked_traces, tally = check_traces(load_job(config.job), traces, known_invoices(config))
    path = checked_path(config, model_name)
    write_jsonl(path, checked_traces)
    console.print(checks_table(model_name, len(traces), tally))
    passed_count = sum(1 for checked in checked_traces if checked.passed)
    console.print(
        f"Checked {len(traces)} traces: {passed_count} passed every check"
        f"{passes_by_model(checked_traces)}. {precision_line(tally)} "
        f"Wrote {path} in {time.perf_counter() - started:.1f}s, cost $0."
    )


def check_traces_of(config: Config, traces: list[Trace]) -> list[CheckedTrace]:
    """Run the rules on some traces without printing or saving anything."""
    checked, _ = check_traces(load_job(config.job), traces, {})
    return checked


def checks_table(model_name: str, total: int, tally: CheckTally) -> Table:
    """Per field, how often the checker passed it and how often it was really right."""
    table = Table(title=f"Checker results for {model_name}")
    table.add_column("Field")
    table.add_column("Checker pass", justify="right")
    table.add_column("Actually correct", justify="right")
    for field_name in tally.checker_passes:
        checker_pass = f"{tally.checker_passes[field_name] / total:.0%}"
        correct = f"{tally.correct[field_name] / tally.graded:.0%}" if tally.graded else "-"
        table.add_row(field_name, checker_pass, correct)
    return table


def passes_by_model(checked_traces: list[CheckedTrace]) -> str:
    """For traces from several models, how many each one passed: (gemini 19 of 20, ...)."""
    totals = Counter(checked.trace.model for checked in checked_traces)
    if len(totals) < 2:
        return ""
    passes = Counter(checked.trace.model for checked in checked_traces if checked.passed)
    parts = [f"{name} {passes[name]} of {total}" for name, total in totals.most_common()]
    return f" ({', '.join(parts)})"


def precision_line(tally: CheckTally) -> str:
    """How often a pass was really right, or why that cannot be measured."""
    if not tally.graded:
        return "No answer keys, so the checker itself was not graded."
    if not tally.graded_passes:
        return "No graded trace passed, so checker precision is unknown."
    precision = tally.graded_passes_fully_correct / tally.graded_passes
    return f"Of the graded passes, {precision:.0%} match the answer key exactly."


def curate_command(model: str = "") -> None:
    """Build train and validation sets from the teacher's checked traces."""
    started = time.perf_counter()
    config = load_config()
    model_name = model or config.pipeline.teacher
    checked_traces = read_jsonl(checked_path(config, model_name), CheckedTrace)
    if not checked_traces:
        stop(f"No checked traces for {model_name}.", "Run: understudy check")
    try:
        train, validation, summary = curate(
            load_job(config.job), checked_traces, config, model_name, reserved_texts(config)
        )
    except CurateError as error:
        stop(str(error))
    folder = curated_dir(config)
    write_jsonl(folder / "train.jsonl", train)
    write_jsonl(folder / "validation.jsonl", validation)
    per_layout = Counter(example.metadata["layout_id"] for example in train)
    layouts = ", ".join(f"{layout_id} {per_layout[layout_id]}" for layout_id in sorted(per_layout))
    console.print(
        f"Read {summary.read} checked traces. Dropped {summary.failed_checks} that failed checks, "
        f"{summary.duplicates} duplicates, {summary.heldout_dropped} from held-out layouts and "
        f"{summary.reserved} that belong to eval sets. Wrote {summary.train} train and "
        f"{summary.validation} validation examples to {folder} "
        f"in {time.perf_counter() - started:.1f}s, cost $0. Train by layout: {layouts}."
    )


def train_command() -> None:
    """LoRA-train the student. GPU pod only, inside the environment pod_setup.sh builds."""
    # Imported here so the rest of the CLI works without the GPU training libraries.
    from understudy.train.lora import main

    try:
        main()
    except ImportError:
        stop(
            "Training libraries are missing.",
            "Run this on the GPU pod: .venv-train/bin/python -m understudy.train.lora",
        )
