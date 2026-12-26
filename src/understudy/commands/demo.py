"""The demo-export command: save everything the public demo serves into demo-data/."""

import json
from pathlib import Path

from understudy.agent.steps import CATEGORY_PROMPT, NOTE_PROMPT
from understudy.calls import TRAINED_STEP
from understudy.commands.shared import console, load_invoices, stop
from understudy.config import DEFAULT_CONFIG_PATH, Config, load_config
from understudy.console.build import build_console, save_console
from understudy.eval_sets import exam_invoices, synthetic_invoices
from understudy.jobs.base import load_job
from understudy.paths import Source, calls_path, invoices_path
from understudy.router.demo import (
    SAMPLES_FILE,
    build_samples,
    known_failures,
    server_settings,
    write_snapshot,
)
from understudy.router.schemas import Sample
from understudy.schemas import Trace
from understudy.traces import read_jsonl, write_jsonl


def scan_is_public(config: Config) -> bool:
    """True when every saved call came from the example agent reading synthetic invoices.

    A scan names an agent's steps and what they cost, and demo-data/ is public.
    """
    texts = {invoice.text for invoice in synthetic_invoices(config).values()}
    calls = read_jsonl(calls_path(config), Trace)
    for call in calls:
        if call.metadata.get("step") == TRAINED_STEP:
            is_example = call.input in texts
        else:
            instructions = json.loads(call.input)[0].get("content")
            is_example = instructions in {CATEGORY_PROMPT, NOTE_PROMPT}
        if not is_example:
            return False
    return bool(calls)


def failure_sample(config: Config, models: dict[str, str]) -> list[Sample]:
    """One agent invoice the student gets rejected, so the demo shows the safety net too."""
    job = load_job(config.job)
    traces_dir = config.pipeline.data_dir / "traces"
    invoices = read_jsonl(invoices_path(config, Source.AGENT), job.example_model)
    failed = known_failures(job, invoices, traces_dir, config.router.student)
    samples = build_samples(job, failed[:1], traces_dir, models)
    return [sample.model_copy(update={"known_failure": True}) for sample in samples]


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
    samples += failure_sample(config, models)
    path = config.pipeline.runs_dir / "demo" / SAMPLES_FILE
    write_jsonl(path, samples)
    console_data = build_console(config)
    save_console(console_data, path.parent)
    snapshot = write_snapshot(
        samples, config.pipeline.runs_dir, snapshot_dir, with_scan=scan_is_public(config)
    )
    settings = server_settings(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"), snapshot_dir)
    (snapshot_dir / "understudy.toml").write_text(settings, encoding="utf-8")
    answers = sum(len(sample.saved_answers) for sample in samples)
    console.print(
        f"Wrote {len(samples)} samples with {answers} saved answers to {path}, "
        f"and a deploy snapshot of {len(snapshot) + 1} files to {snapshot_dir}/, cost $0. "
        f"Models with no saved answers yet are skipped; rerun after their eval."
    )
