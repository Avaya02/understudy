"""Commands that serve traffic: serve, replay and demo-export."""

import time
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from rich.progress import Progress
from rich.table import Table

from understudy.commands.shared import confirm_cost, console, load_invoices, stop
from understudy.config import DEFAULT_CONFIG_PATH, Config, ConfigError, load_config
from understudy.console.build import build_console, save_console
from understudy.eval_sets import exam_invoices
from understudy.jobs.base import load_job
from understudy.models.base import estimate_cost
from understudy.models.factory import api_key_for, build_async_client
from understudy.paths import calls_path
from understudy.report import load_latest_report
from understudy.router.app import create_app
from understudy.router.demo import SAMPLES_FILE, build_samples, server_settings, write_snapshot
from understudy.router.modes import Router
from understudy.router.passthrough import Passthrough
from understudy.router.replay import ReplayError, replay, save_stats, summarize
from understudy.router.safety import SafetySwitch, alerts_path, load_switch
from understudy.router.schemas import Mode, RouterStats
from understudy.traces import write_jsonl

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


def safety_switch(config: Config, clear_alert: bool) -> SafetySwitch:
    """The safety switch, still off from last time unless a person clears it."""
    path = alerts_path(config.pipeline.runs_dir)
    minimum = config.go_live.min_checker_pass_rate
    switch = load_switch(config.router.student, minimum, config.router.safety_window, path)
    if switch.tripped and clear_alert:
        switch.clear()
        console.print(f"Cleared the alert: {switch.student} may answer again.")
    elif switch.tripped:
        console.print(
            f"[yellow]The safety switch has {switch.student} turned off, so the big model answers "
            "everything.[/yellow] Once it is fixed, start with --clear-alert."
        )
    return switch


def serve(
    mode: Mode = Mode.SHADOW,
    host: str = "127.0.0.1",
    port: int = 8000,
    demo_only: bool = False,
    force: bool = False,
    clear_alert: bool = False,
) -> None:
    """Start the router and the demo API. --demo-only never calls the big model.

    --clear-alert lets the student answer again after the safety switch turned it off.
    """
    config = load_config()
    if mode == Mode.FULL and not demo_only and not full_mode_allowed(force):
        stop("Refusing full mode.", "Use shadow or canary, or pass --force.")
    try:
        student = build_async_client(config.router.student, config)
        router = None
        passthrough = None
        if not demo_only:
            big_name = config.router.big_model
            big = build_async_client(big_name, config)
            passthrough = Passthrough(
                big_name, config.get_model(big_name), api_key_for(big_name, config)
            )
            safety = safety_switch(config, clear_alert)
            router = Router(
                load_job(config.job), student, big, mode, config.router.canary_share, safety
            )
    except ConfigError as error:
        stop(str(error))
    label = "demo only, no big model" if demo_only else f"mode {mode.value}"
    console.print(f"Serving on http://{host}:{port} ({label}). Student: {config.router.student}.")
    if not demo_only and config.router.save_calls:
        console.print(f"Every live question and answer is saved to {calls_path(config)}.")
    # proxy_headers: behind a reverse proxy, rate limits see the visitor's IP, not the proxy's.
    uvicorn.run(
        create_app(config, student, router, passthrough),
        host=host,
        port=port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


def estimate_replay_cost(requests: int, big_model: str) -> float:
    """The most a replay can spend: every request calling the big model once."""
    settings = load_config().get_model(big_model)
    return requests * estimate_cost(settings, INPUT_TOKENS_PER_REQUEST, OUTPUT_TOKENS_PER_REQUEST)


def replay_command(
    requests: int = 1000,
    url: str = "http://127.0.0.1:8000",
    workers: int = 4,
    yes: bool = False,
) -> None:
    """Send fresh synthetic invoices through a running router and save what it did."""
    config = load_config()
    confirm_cost(estimate_replay_cost(requests, config.router.big_model), yes)
    job = load_job(config.job)
    if job.generate is None:
        stop(f"{config.job} has no example generator, so there is nothing to replay.")
    invoices = job.generate(requests, REPLAY_SEED, "")
    run_id = "replay-" + datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    started = time.perf_counter()
    with Progress(console=console) as progress:
        task = progress.add_task(f"Replaying {requests} invoices", total=requests)
        outcomes, errors = replay(
            job, invoices, url, run_id, workers, lambda: progress.advance(task)
        )
    try:
        stats = summarize(run_id, outcomes, errors)
    except ReplayError as error:
        stop(str(error))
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
    exam = exam_invoices(
        load_invoices(config), config.pipeline.heldout_layouts, config.pipeline.eval_count
    )
    # Sorted by position in the layout, so the samples show every held-out layout.
    per_layout = config.pipeline.eval_count // len(config.pipeline.heldout_layouts)
    order = sorted(range(len(exam)), key=lambda index: index % per_layout)
    sample_invoices = [exam[index] for index in order[: config.demo.sample_count]]
    if not sample_invoices:
        stop("No held-out invoices.", "Run: understudy generate")
    shown = [*config.demo.compare_models, config.router.student]
    models = {name: config.get_model(name).label for name in shown}
    samples = build_samples(
        load_job(config.job), sample_invoices, config.pipeline.data_dir / "traces", models
    )
    path = config.pipeline.runs_dir / "demo" / SAMPLES_FILE
    write_jsonl(path, samples)
    console_data = build_console(config)
    save_console(console_data, path.parent)
    snapshot = write_snapshot(samples, config.pipeline.runs_dir, snapshot_dir)
    settings = server_settings(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"), snapshot_dir)
    (snapshot_dir / "understudy.toml").write_text(settings, encoding="utf-8")
    answers = sum(len(sample.saved_answers) for sample in samples)
    console.print(
        f"Wrote {len(samples)} samples with {answers} saved answers to {path}, "
        f"and a deploy snapshot of {len(snapshot) + 1} files to {snapshot_dir}/, cost $0. "
        f"Models with no saved answers yet are skipped; rerun after their eval."
    )
