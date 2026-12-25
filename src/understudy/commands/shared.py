"""What several commands need: the console, a clean way to stop, cost estimates, running a model."""

from typing import NoReturn

import typer
from rich.console import Console
from rich.progress import Progress

from understudy.calls import call_inputs
from understudy.config import Config, ConfigError
from understudy.eval_sets import synthetic_invoices
from understudy.jobs.base import load_job
from understudy.models.base import ModelClient, estimate_cost
from understudy.models.factory import build_client
from understudy.paths import Source, calls_path, invoices_path, traces_path
from understudy.runner import run_model
from understudy.schemas import Example, Input, Trace
from understudy.traces import read_jsonl

console = Console()
CONFIRM_ABOVE_USD = 1.0
EXPECTED_OUTPUT_TOKENS = 600
CHARACTERS_PER_TOKEN = 4


def stop(problem: str, hint: str = "") -> NoReturn:
    """Print what went wrong and what to run instead, then exit with an error code."""
    console.print(f"[red]{problem}[/red] {hint}".rstrip())
    raise typer.Exit(1)


def confirm_cost(estimate_usd: float, yes: bool) -> None:
    """Ask before spending more than a dollar, unless --yes was passed."""
    if estimate_usd > CONFIRM_ABOVE_USD and not yes:
        typer.confirm(f"This run may cost up to ${estimate_usd:.2f}. Continue?", abort=True)


def client_or_stop(config: Config, model_name: str) -> ModelClient:
    """Build a model's client, or stop when its settings or API key are missing."""
    try:
        return build_client(model_name, config)
    except ConfigError as error:
        stop(str(error))


def load_invoices(config: Config, source: Source = Source.PIPELINE) -> list[Example]:
    """Read the invoices from one source, or stop with a hint to make them."""
    if source == Source.CALLS:
        stop("Real calls have no answer keys to score against.", "Run: understudy review")
    invoices = read_jsonl(invoices_path(config, source), load_job(config.job).example_model)
    if not invoices:
        command = "agent --count 20" if source == Source.AGENT else "generate --count 200"
        stop("No invoices yet.", f"Run: understudy {command}")
    return invoices


def load_inputs(config: Config, source: Source) -> list[Input]:
    """Read one source's inputs. Real calls come without answer keys, the others with them."""
    if source != Source.CALLS:
        return load_invoices(config, source)
    calls = read_jsonl(calls_path(config), Trace)
    inputs = call_inputs(calls, list(synthetic_invoices(config).values()))
    if not inputs:
        stop("No real calls yet.", "Run: understudy import <file>, or understudy serve")
    return inputs


def estimate_run_cost(config: Config, model_name: str, invoices: list[Input]) -> float:
    """A rough upper estimate of what a run will cost, before any call is made."""
    characters = len(load_job(config.job).system_prompt()) * len(invoices)
    characters += sum(len(invoice.text) for invoice in invoices)
    input_tokens = characters // CHARACTERS_PER_TOKEN
    output_tokens = EXPECTED_OUTPUT_TOKENS * len(invoices)
    return estimate_cost(config.get_model(model_name), input_tokens, output_tokens)


def run_with_progress(
    config: Config, model_name: str, invoices: list[Input], workers: int, yes: bool
) -> list[Trace]:
    """Confirm the cost if needed, run the model with a progress bar, print a summary."""
    client = client_or_stop(config, model_name)
    confirm_cost(estimate_run_cost(config, model_name, invoices), yes)
    model_id = config.get_model(model_name).model_id
    path = traces_path(config, model_name)
    with Progress(console=console) as progress:
        task = progress.add_task(f"{model_name} on {len(invoices)} invoices", total=len(invoices))
        traces, summary = run_model(
            load_job(config.job),
            client,
            model_id,
            invoices,
            path,
            workers or config.pipeline.workers,
            lambda: progress.advance(task),
        )
    console.print(
        f"Read {len(invoices)} invoices. Wrote {summary.new_calls} new traces to {path} "
        f"({summary.cached} cached, {summary.errors} errors) in {summary.seconds:.1f}s, "
        f"cost ${summary.cost_usd:.4f}."
    )
    return traces
