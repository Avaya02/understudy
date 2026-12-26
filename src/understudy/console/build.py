"""Collect the console's data from the files the other commands wrote."""

from pathlib import Path

from pydantic import BaseModel

from understudy.config import Config
from understudy.console.runs import latest_runs
from understudy.console.schemas import (
    ConsoleData,
    FailedField,
    FailureExample,
    FailureGroup,
    ModelRow,
    SetScore,
)
from understudy.eval_sets import EXAM_NAME, eval_set_names, synthetic_invoices
from understudy.improve import ImproveRun
from understudy.ingest import SpanRecord
from understudy.jobs.base import Job, load_job
from understudy.paths import (
    Source,
    checked_path,
    eval_set_score_path,
    evals_dir,
    exam_score_path,
    spans_path,
)
from understudy.report import cost_per_thousand
from understudy.router.replay import load_latest_stats
from understudy.router.safety import Alert, alerts_path
from understudy.schemas import CheckedTrace, Example, GateVerdict, MiningReport, ModelScore
from understudy.traces import read_jsonl

CONSOLE_FILE = "console.json"
RUNS_SHOWN = 40
EXAMPLES_PER_CLUSTER = 3


def read_all[RowModel: BaseModel](paths: list[Path], model: type[RowModel]) -> list[RowModel]:
    """Read several one-object JSON files."""
    return [model.model_validate_json(path.read_text(encoding="utf-8")) for path in paths]


def oldest_first(folder: Path, pattern: str) -> list[Path]:
    """Matching files, in the order they were written."""
    return sorted(folder.glob(pattern), key=lambda path: path.stat().st_mtime)


def model_rows(config: Config, set_names: list[str]) -> list[ModelRow]:
    """Every model that has taken today's exam, with its score on each set."""
    rows = []
    for name, settings in config.models.items():
        scores = {}
        cost = 0.0
        for set_name in set_names:
            path = eval_set_score_path(config, set_name, name)
            if set_name == EXAM_NAME:
                path = exam_score_path(config, name)
            if not path.exists():
                continue
            score = read_all([path], ModelScore)[0]
            if set_name == EXAM_NAME:
                # A score from an older exam covers other layouts, so it does not count.
                if set(score.layout_accuracy) != set(config.pipeline.heldout_layouts):
                    continue
                cost = cost_per_thousand(score)
            scores[set_name] = SetScore(
                invoices=score.invoices_scored,
                fully_right=score.fully_correct_rate,
                checker_pass=score.checker_pass_rate,
            )
        if scores:
            is_live = name == config.router.student
            row = ModelRow(
                name=name,
                label=settings.label,
                is_live=is_live,
                cost_per_thousand=cost,
                scores=scores,
            )
            rows.append(row)
    return rows


def failure_example(job: Job, checked: CheckedTrace, invoice: Example) -> FailureExample:
    """What the model said for each rejected field, beside the answer key."""
    answer = job.parse_or_none(checked.trace.output)
    said = answer.model_dump(mode="json") if answer else {}
    expected = invoice.answer.model_dump(mode="json")
    fields = []
    for result in checked.checks:
        if not result.passed:
            field = FailedField(
                field=result.field,
                value=said.get(result.field),
                expected=expected[result.field],
                reason=result.reason,
            )
            fields.append(field)
    return FailureExample(
        invoice_id=invoice.id, layout_id=invoice.layout_id, text=invoice.text, fields=fields
    )


def failure_groups(config: Config, job: Job) -> list[FailureGroup]:
    """Every mined cluster of every model, with a few of its rejected answers.

    The snapshot is public, so a cluster made from real calls is left out.
    """
    known = synthetic_invoices(config)
    groups = []
    for report in read_all(oldest_first(evals_dir(config), "*/clusters.json"), MiningReport):
        rejected = {}
        for row in read_jsonl(checked_path(config, report.model), CheckedTrace):
            if not row.passed:
                rejected[row.trace.metadata.get("invoice_id", "")] = row
        for cluster in report.clusters:
            if not cluster.invoice_ids or not known.keys() >= set(cluster.invoice_ids):
                continue
            examples = []
            for invoice_id in cluster.invoice_ids:
                if invoice_id in rejected and len(examples) < EXAMPLES_PER_CLUSTER:
                    example = failure_example(job, rejected[invoice_id], known[invoice_id])
                    examples.append(example)
            group = FailureGroup(
                set_name=f"{report.model}/{cluster.slug}",
                model=report.model,
                cluster=cluster,
                examples=examples,
            )
            groups.append(group)
    return groups


def build_console(config: Config) -> ConsoleData:
    """Everything the console shows, from the files on disk. Calls no model."""
    job = load_job(config.job)
    runs_dir = config.pipeline.runs_dir
    set_names = [EXAM_NAME, *eval_set_names(config)]
    improve_runs = read_all(oldest_first(runs_dir / "improve", "*/run.json"), ImproveRun)
    return ConsoleData(
        student=config.router.student,
        big_model=config.router.big_model,
        exam_name=EXAM_NAME,
        set_names=set_names,
        models=model_rows(config, set_names),
        replay=load_latest_stats(runs_dir / "router" / "replays"),
        runs=latest_runs(job, read_jsonl(spans_path(config), SpanRecord), RUNS_SHOWN),
        failures=failure_groups(config, job),
        gates=read_all(oldest_first(runs_dir / "gates", "*.json"), GateVerdict),
        improve_runs=[run for run in improve_runs if run.source != Source.CALLS],
        alerts=read_jsonl(alerts_path(runs_dir), Alert),
        alert_note=config.demo.alert_note,
    )


def save_console(data: ConsoleData, demo_dir: Path) -> Path:
    """Write the console's snapshot and return its path."""
    path = demo_dir / CONSOLE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data.model_dump_json(), encoding="utf-8")
    return path


def load_console(demo_dir: Path) -> ConsoleData | None:
    """The saved snapshot, or None before the first demo-export."""
    path = demo_dir / CONSOLE_FILE
    if not path.exists():
        return None
    return read_all([path], ConsoleData)[0]
