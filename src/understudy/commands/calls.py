"""Commands for real calls: import reads logs, review has a person confirm some answers."""

import json
from pathlib import Path
from typing import Annotated

import typer
from pydantic import BaseModel, ValidationError
from rich.markup import escape
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from understudy.calls import (
    OTHER_STEP,
    input_id,
    latest_answers,
    new_calls,
    pick_for_review,
    read_logs,
)
from understudy.commands.shared import console, load_inputs, stop
from understudy.config import Config, load_config
from understudy.eval_sets import (
    REVIEWED,
    REVIEWED_FAILURES,
    known_invoices,
    reserved_texts,
    trained_texts,
)
from understudy.evaluate import check_traces
from understudy.jobs.base import Job, load_job
from understudy.paths import Source, calls_path, checked_path, evals_dir
from understudy.schemas import CheckedTrace, Input, Trace
from understudy.traces import append_jsonl, read_jsonl

PROBLEMS_SHOWN = 3
QUESTION = "Enter = all correct, a number = fix that field, s = skip, q = stop"


class StopReview(Exception):
    """Raised when the reviewer wants to stop. Everything confirmed so far is already saved."""


def import_command(
    path: Annotated[Path, typer.Argument(help="A JSONL file: one call per line, with its input")],
) -> None:
    """Add calls from your own logs, and show how many answers the checker accepts."""
    config = load_config()
    job = load_job(config.job)
    if not path.is_file():
        stop(f"No file at {path}.")
    traces, problems = read_logs(path, job)
    for problem in problems[:PROBLEMS_SHOWN]:
        console.print(f"[yellow]Skipped {escape(problem)}[/yellow]")
    if not traces:
        stop("No readable calls in that file.", 'Each line needs an "input" or "messages".')
    fresh = new_calls(read_jsonl(calls_path(config), Trace), traces)
    for trace in fresh:
        append_jsonl(calls_path(config), trace)
    others = sum(1 for trace in traces if trace.metadata["step"] == OTHER_STEP)
    answered = [t for t in traces if t.output and t.metadata["step"] != OTHER_STEP]
    checked, _ = check_traces(job, answered, {})
    accepted = sum(1 for row in checked if row.passed)
    console.print(
        f"Read {len(traces) + len(problems)} lines: {len(fresh)} new calls, "
        f"{len(traces) - len(fresh)} already saved, {len(problems)} unreadable. "
        f"Wrote {calls_path(config)}, cost $0. "
        f"{others} calls are from other steps. "
        f"The checker accepts {accepted} of the {len(answered)} answers to the trained step."
    )
    console.print(f"Next: understudy {'scan' if others else 'review'}")


def review_command(count: int = 20, failed: bool = False) -> None:
    """Confirm or correct the answers to some real calls. They become the exam.

    --failed asks about calls whose student answer the checker rejected, as tests for the next one.
    """
    config = load_config()
    job = load_job(config.job)
    set_name = REVIEWED_FAILURES if failed else REVIEWED
    path = evals_dir(config) / f"{set_name}.jsonl"
    picked = calls_to_review(config, count, failed)
    drafts = latest_answers(read_jsonl(calls_path(config), Trace))
    saved = 0
    skipped = 0
    try:
        for number, item in enumerate(picked, start=1):
            console.rule(f"{number} of {len(picked)}")
            answer = review_one(job, item, drafts.get(item.text))
            if answer is None:
                skipped += 1
                continue
            row = job.example_model(**item.model_dump(), answer=answer)
            append_jsonl(path, row)
            saved += 1
    except StopReview:
        console.print("Stopped.")
    total = len(read_jsonl(path, job.example_model))
    if not total:
        stop("Nothing confirmed, so there is no test yet.")
    console.print(
        f"Confirmed {saved}, skipped {skipped}. {path} now holds {total}, none of which will "
        f"ever be trained on. One wrong answer moves a score on it by {1 / total:.1%}."
    )
    if skipped:
        console.print("Skipping the hard ones makes every score look better than it is.")
    console.print(f"Next: understudy eval --model {config.router.student} --set {set_name}")


def calls_to_review(config: Config, count: int, failed: bool) -> list[Input]:
    """Calls nobody has confirmed yet and no student was trained on, or stop."""
    inputs = load_inputs(config, Source.CALLS)
    skip = reserved_texts(config) | trained_texts(config)
    skip |= {invoice.text for invoice in known_invoices(config).values()}
    if failed:
        student = config.router.student
        rows = read_jsonl(checked_path(config, student), CheckedTrace)
        rejected = {row.trace.input for row in rows if not row.passed}
        if not rejected:
            stop(f"No rejected answers from {student}.", "Run: understudy improve --source calls")
        inputs = [item for item in inputs if item.text in rejected]
        # At most half become tests, so the next student still has failures to learn from.
        confirmed = sum(1 for item in inputs if item.text in skip)
        count = min(count, max(len(inputs) // 2 - confirmed, 0))
    picked = pick_for_review(inputs, skip, count)
    if not picked:
        stop("No calls left to confirm: they are tests already, or kept for training.")
    return picked


def review_one(job: Job, item: Input, draft: Trace | None) -> BaseModel | None:
    """Show one input beside its answer until the person accepts it. None means skipped."""
    parsed = job.parse_or_none(draft.output) if draft else None
    values = parsed.model_dump(mode="json") if parsed else dict.fromkeys(job.fields)
    # Text(), because an invoice may hold [brackets] that Rich would read as styling.
    console.print(Panel(Text(item.text), title=input_id(item.text)))
    while True:
        console.print(answer_table(job, values, item.text, draft))
        choice = typer.prompt(QUESTION, default="", show_default=False).strip().lower()
        if choice == "q":
            raise StopReview
        if choice == "s":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(job.fields):
            name = job.fields[int(choice) - 1]
            values[name] = ask_value(name, values[name])
        elif choice:
            console.print(f"[yellow]Not a choice: {escape(choice)}[/yellow]")
        else:
            try:
                return job.answer_model.model_validate(values)
            except ValidationError as error:
                for problem in error.errors():
                    where = ".".join(str(part) for part in problem["loc"])
                    console.print(f"[red]{escape(where)}: {escape(problem['msg'])}[/red]")


def answer_table(
    job: Job, values: dict[str, object], input_text: str, draft: Trace | None
) -> Table:
    """The answer field by field, with the checker's complaint where it has one."""
    source = f"from {draft.model}" if draft else "nobody answered this one"
    table = Table(title=f"Answer {source}")
    for column in ["#", "Field", "Value", "The checker says"]:
        table.add_column(column)
    results = job.check_reply(json.dumps(values), input_text)
    complaints = {result.field: result.reason for result in results if not result.passed}
    for number, name in enumerate(job.fields, start=1):
        complaint = f"[red]{escape(complaints[name])}[/red]" if name in complaints else "ok"
        table.add_row(str(number), name, escape(readable(values[name])), complaint)
    return table


def readable(value: object) -> str:
    """A value as a person reads it: one line for each row of a list."""
    if isinstance(value, dict):
        return " | ".join(str(part) for part in value.values())
    if isinstance(value, list):
        return "\n".join(readable(row) for row in value)
    return str(value)


def ask_value(name: str, value: object) -> object:
    """Ask for one corrected value. A list opens in the person's editor as JSON."""
    if not isinstance(value, list | dict):
        text = typer.prompt(f"{name} (null if it is not there)").strip()
        return json_or_text(text) if text.startswith(("[", "{")) or text == "null" else text
    edited = typer.edit(json.dumps(value, indent=2, ensure_ascii=False), extension=".json")
    return value if edited is None else json_or_text(edited)


def json_or_text(text: str) -> object:
    """Read typed JSON. Broken JSON stays text, and the answer's shape then rejects it."""
    try:
        return json.loads(text)
    except ValueError:
        console.print("[red]That is not valid JSON.[/red]")
        return text
