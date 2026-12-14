"""CLI commands for serving, replaying and exporting the demo. cli.py registers them."""

import time
from datetime import UTC, datetime
from pathlib import Path

import typer
import uvicorn
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from understudy.config import ConfigError, load_config
from understudy.invoices.generator import generate_invoices
from understudy.models.factory import build_async_client
from understudy.report import load_latest_report
from understudy.router.app import create_app
from understudy.router.demo import SAMPLES_FILE, build_samples, write_snapshot
from understudy.router.modes import Router
from understudy.router.replay import ReplayError, replay, save_stats, summarize
from understudy.router.schemas import Mode, RouterStats
from understudy.schemas import Invoice
from understudy.traces import read_jsonl, write_jsonl

console = Console()
CONFIRM_ABOVE_USD = 1.0
# A big-model call on one invoice, measured from the Gemini price and ~1,500 in / 600 out tokens.
INPUT_TOKENS_PER_REQUEST = 1500
OUTPUT_TOKENS_PER_REQUEST = 600
# A fresh seed, so replayed invoices are new ones, not the training or eval set.
REPLAY_SEED = 1


def full_mode_allowed(force: bool) -> bool:
    """Full mode needs the latest report card to say the student cleared the go-live bar."""
    config = load_config()
    report = load_latest_report(config.pipeline.runs_dir)
    if report and report.go_live and report.go_live.passed:
        return True
    console.print(
        "[yellow]The latest report card says the student has not cleared the bar.[/yellow]"
    )
    return force


def serve(
    mode: Mode = Mode.SHADOW,
    host: str = "127.0.0.1",
    port: int = 8000,
    demo_only: bool = False,
    force: bool = False,
) -> None:
    """Start the router and the demo API. --demo-only never calls the big model."""
    config = load_config()
    if mode == Mode.FULL and not demo_only and not full_mode_allowed(force):
        console.print("[red]Refusing full mode.[/red] Use shadow or canary, or pass --force.")
        raise typer.Exit(1)
    try:
        student = build_async_client(config.router.student, config)
        router = None
        if not demo_only:
            big = build_async_client(config.router.big_model, config)
            router = Router(student, big, mode, config.router.canary_share)
    except ConfigError as error:
        console.print(f"[red]{error}[/red]")
        raise typer.Exit(1) from error
    label = "demo only, no big model" if demo_only else f"mode {mode.value}"
    console.print(f"Serving on http://{host}:{port} ({label}). Student: {config.router.student}.")
    # proxy_headers: behind a reverse proxy, rate limits see the visitor's IP, not the proxy's.
    uvicorn.run(
        create_app(config, student, router),
        host=host,
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


def estimate_replay_cost(requests: int, big_model: str) -> float:
    """The most a replay can spend: every request calling the big model once."""
    settings = load_config().get_model(big_model)
    per_request = (
        INPUT_TOKENS_PER_REQUEST * settings.input_usd_per_million
        + OUTPUT_TOKENS_PER_REQUEST * settings.output_usd_per_million
    ) / 1_000_000
    return per_request * requests


def replay_command(
    requests: int = 1000,
    url: str = "http://127.0.0.1:8000",
    workers: int = 4,
    yes: bool = False,
) -> None:
    """Send fresh synthetic invoices through a running router and save what it did."""
    config = load_config()
    estimate = estimate_replay_cost(requests, config.router.big_model)
    if estimate > CONFIRM_ABOVE_USD and not yes:
        typer.confirm(f"This replay may cost up to ${estimate:.2f}. Continue?", abort=True)
    invoices = generate_invoices(requests, seed=REPLAY_SEED)
    run_id = "replay-" + datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    started = time.perf_counter()
    with Progress(console=console) as progress:
        task = progress.add_task(f"Replaying {requests} invoices", total=requests)
        outcomes, errors = replay(invoices, url, run_id, workers, lambda: progress.advance(task))
    try:
        stats = summarize(run_id, outcomes, errors)
    except ReplayError as error:
        console.print(f"[red]{error}[/red]")
        raise typer.Exit(1) from error
    path = save_stats(stats, config.pipeline.runs_dir / "router" / "replays")
    console.print(stats_table(stats))
    console.print(
        f"Sent {requests} invoices to {url}: {len(outcomes)} answered, {errors} errors. "
        f"Wrote {path} in {time.perf_counter() - started:.0f}s, cost ${stats.total_cost_usd:.4f}."
    )


def percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def stats_table(stats: RouterStats) -> Table:
    """One replay's numbers as a Rich table."""
    table = Table(title=f"Router replay {stats.run_id} (mode {stats.mode.value})")
    table.add_column("Measure")
    table.add_column("Value", justify="right")
    table.add_row("Requests", str(stats.requests))
    table.add_row("Errors", str(stats.errors))
    table.add_row("Served by the student", percent(stats.student_served_rate))
    table.add_row("Student answers the checker rejected", percent(stats.fallback_rate))
    table.add_row("Agreed with the big model on every field", percent(stats.agreement_rate))
    table.add_row("Field-level agreement", percent(stats.field_agreement))
    table.add_row("Served answers fully right", percent(stats.served_correct_rate))
    table.add_row("Mean latency", f"{stats.mean_latency_ms:,.0f} ms")
    table.add_row("Total cost", f"${stats.total_cost_usd:.4f}")
    return table


def demo_export(snapshot_dir: Path = Path("demo-data")) -> None:
    """Save the demo's samples, and a snapshot of what the demo serves for deploying."""
    config = load_config()
    invoices = read_jsonl(config.pipeline.data_dir / "invoices.jsonl", Invoice)
    heldout = set(config.pipeline.heldout_layouts)
    sample_invoices = [invoice for invoice in invoices if invoice.layout_id in heldout]
    sample_invoices = sample_invoices[: config.demo.sample_count]
    if not sample_invoices:
        console.print("[red]No held-out invoices.[/red] Run: understudy generate")
        raise typer.Exit(1)
    models = {name: config.get_model(name).label for name in config.demo.compare_models}
    samples = build_samples(sample_invoices, config.pipeline.data_dir / "traces", models)
    path = config.pipeline.runs_dir / "demo" / SAMPLES_FILE
    write_jsonl(path, samples)
    snapshot = write_snapshot(samples, config.pipeline.runs_dir, snapshot_dir)
    answers = sum(len(sample.saved_answers) for sample in samples)
    console.print(
        f"Wrote {len(samples)} samples with {answers} saved answers to {path}, "
        f"and a deploy snapshot of {len(snapshot)} files to {snapshot_dir}/, cost $0. "
        f"Models with no saved answers yet are skipped; rerun after their eval."
    )
