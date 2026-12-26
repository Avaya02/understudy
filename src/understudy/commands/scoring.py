"""Commands that judge models: eval, report, gate and freeze-exam."""

from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table

from understudy.commands.shared import console, load_invoices, run_with_progress, stop
from understudy.config import Config, load_config
from understudy.eval_sets import (
    EXAM_NAME,
    EvalSetError,
    eval_set_names,
    exam_invoices,
    freeze_exam,
    frozen_exam_names,
    load_eval_set,
)
from understudy.evaluate import score_model
from understudy.gate import ScorePair, gate_verdict
from understudy.jobs.base import load_job
from understudy.paths import (
    Source,
    agent_score_path,
    eval_set_score_path,
    exam_score_path,
    traces_path,
)
from understudy.report import (
    build_report,
    field_table,
    gate_table,
    go_live_table,
    go_live_verdict,
    layout_table,
    save_report,
    summary_table,
)
from understudy.schemas import Example, GateVerdict, GoLiveVerdict, ModelScore, Trace
from understudy.traces import read_jsonl


def eval_command(
    model: Annotated[str, typer.Option(help="A model name from understudy.toml, or agent")],
    source: Source = Source.PIPELINE,
    eval_set: Annotated[str, typer.Option("--set", help="An eval set's name, or all")] = "",
    limit: int = 0,
    workers: int = 0,
    yes: bool = False,
) -> None:
    """Score a model on the held-out exam, the agent's invoices, or the eval sets."""
    config = load_config()
    eval_set = eval_set or (config.pipeline.exam_set if source == Source.PIPELINE else "")
    if model == "agent":
        score_served_answers(config)
    elif eval_set:
        score_eval_sets(config, model, eval_set, workers, yes)
    elif source != Source.PIPELINE:
        invoices = load_invoices(config, source)[: limit or None]
        traces = run_with_progress(config, model, invoices, workers, yes)
        save_score(config, agent_score_path(config, model), model, traces, invoices)
    else:
        count = limit or config.pipeline.eval_count
        invoices = exam_invoices(load_invoices(config), config.pipeline.heldout_layouts, count)
        traces = run_with_progress(config, model, invoices, workers, yes)
        # A --limit run is only a trial, so it must not replace the full exam's score.
        path = None if limit else exam_score_path(config, model)
        save_score(config, path, model, traces, invoices)


def score_served_answers(config: Config) -> None:
    """Score the answers the agent was really served, as ingested; nothing is re-run."""
    invoices = load_invoices(config, Source.AGENT)
    invoice_ids = {invoice.id for invoice in invoices}
    traces = read_jsonl(traces_path(config, "agent"), Trace)
    graded = [trace for trace in traces if trace.metadata.get("invoice_id") in invoice_ids]
    if not graded:
        stop("No agent traces to score.", "Run: understudy ingest")
    save_score(config, agent_score_path(config, "agent"), "agent", graded, invoices)


def score_eval_sets(config: Config, model: str, eval_set: str, workers: int, yes: bool) -> None:
    """Score a model on one eval set or on all of them, then show every score in one table."""
    names = eval_set_names(config) if eval_set == "all" else [eval_set]
    if not names:
        stop("No eval sets yet.", "Run: understudy mine, or understudy review")
    table = Table(title=f"{model} on the eval sets")
    for column in ["Eval set", "Invoices", "Field accuracy", "Fully right", "Checker pass"]:
        table.add_column(column, justify="left" if column == "Eval set" else "right")
    for name in names:
        try:
            invoices = load_eval_set(config, name)
        except EvalSetError as error:
            stop(str(error))
        traces = run_with_progress(config, model, invoices, workers, yes)
        path = eval_set_score_path(config, name, model)
        score = save_score(config, path, model, traces, invoices)
        shares = [score.overall_accuracy, score.fully_correct_rate, score.checker_pass_rate]
        table.add_row(name, str(score.invoices_scored), *[f"{share:.1%}" for share in shares])
    console.print(table)


def save_score(
    config: Config, path: Path | None, model: str, traces: list[Trace], invoices: list[Example]
) -> ModelScore:
    """Grade the answers against the answer keys, save the score and print it in one line."""
    score = score_model(
        load_job(config.job), model, traces, {invoice.id: invoice for invoice in invoices}
    )
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(score.model_dump_json(indent=2), encoding="utf-8")
    console.print(
        f"{model} on {score.invoices_scored} invoices: "
        f"field accuracy {score.overall_accuracy:.1%}, "
        f"invoices fully right {score.fully_correct_rate:.1%}, "
        f"checker pass {score.checker_pass_rate:.1%}. "
        + (f"Wrote {path}." if path else "Trial run, score not saved.")
    )
    return score


def load_score(path: Path) -> ModelScore | None:
    """Read one saved score, or None when that eval has not been run."""
    if not path.exists():
        return None
    return ModelScore.model_validate_json(path.read_text(encoding="utf-8"))


def load_set_score(config: Config, set_name: str, model: str) -> ModelScore | None:
    """One model's score on one eval set. It is out of date once the set has grown."""
    score = load_score(eval_set_score_path(config, set_name, model))
    if score and score.invoices_scored == len(load_eval_set(config, set_name)):
        return score
    return None


def load_exam_score(config: Config, model: str) -> ModelScore | None:
    """One model's score on today's exam. A score from an older exam does not count."""
    if config.pipeline.exam_set:
        return load_set_score(config, config.pipeline.exam_set, model)
    score = load_score(exam_score_path(config, model))
    if score and set(score.layout_accuracy) == set(config.pipeline.heldout_layouts):
        return score
    return None


def load_exam_scores(config: Config) -> list[ModelScore]:
    """Every model's score on today's exam, saying which models still need to take it."""
    scores = []
    for name in config.models:
        score = load_exam_score(config, name)
        if score:
            scores.append(score)
        elif exam_score_path(config, name).exists():
            console.print(
                f"[yellow]Left out {name}: scored on an older exam.[/yellow] "
                f"Run: understudy eval --model {name}"
            )
    return scores


def student_verdict(config: Config, score: ModelScore) -> GoLiveVerdict:
    """The go-live verdict for one student, on today's exam and every frozen one."""
    frozen = {}
    for name in frozen_exam_names(config):
        frozen[name] = load_set_score(config, name, score.model)
    return go_live_verdict(score, config.go_live, frozen)


def report_command() -> None:
    """Build the report card from every model's latest exam score and print it."""
    config = load_config()
    scores = load_exam_scores(config)
    if not scores:
        stop("No scores on today's exam yet.", "Run: understudy eval --model regex")
    student = [score for score in scores if score.model == config.router.student]
    verdict = student_verdict(config, student[0]) if student else None
    card = build_report(scores, verdict)
    path = save_report(card, config.pipeline.runs_dir)
    labels = {name: settings.label for name, settings in config.models.items()}
    for table in [summary_table(card, labels), layout_table(card), field_table(card)]:
        console.print(table)
    if verdict:
        console.print(go_live_table(verdict))
    console.print(f"Wrote {path}. Models: {len(card.scores)}. Run cost ${card.total_cost_usd:.4f}.")


def gate_command(
    candidate: Annotated[str, typer.Option(help="The newly trained student's model name")],
) -> None:
    """Decide whether a new student may replace the current one. Uses saved scores only."""
    decide(load_config(), candidate)


def decide(config: Config, candidate: str) -> GateVerdict:
    """Compare the two students on every set, save the verdict and print it."""
    current = config.router.student
    pairs = [score_pair(config, EXAM_NAME, current, candidate)]
    for name in eval_set_names(config):
        if name == config.pipeline.exam_set:
            continue
        pairs.append(score_pair(config, name, current, candidate))
    verdict = gate_verdict(pairs, student_verdict(config, pairs[0].candidate))
    path = config.pipeline.runs_dir / "gates" / f"{candidate}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(verdict.model_dump_json(indent=2), encoding="utf-8")
    console.print(gate_table(verdict))
    console.print(go_live_table(verdict.go_live))
    if verdict.passed:
        advice = f'Passed. To switch over, set student = "{candidate}" under \\[router].'
    else:
        advice = f"Not passed. The router keeps using {current}."
    console.print(f"{advice} Wrote {path}, cost $0.")
    return verdict


def score_pair(config: Config, set_name: str, current: str, candidate: str) -> ScorePair:
    """Both students' saved scores on one set, or stop and say which eval to run."""
    scores = []
    for model in [current, candidate]:
        if set_name == EXAM_NAME:
            score = load_exam_score(config, model)
            command = f"understudy eval --model {model}"
        else:
            score = load_set_score(config, set_name, model)
            command = f"understudy eval --model {model} --set all"
        if score is None:
            stop(f"No score for {model} on {set_name}.", f"Run: {command}")
        scores.append(score)
    return ScorePair(set_name, scores[0], scores[1])


def freeze_exam_command(name: str) -> None:
    """Save today's exam as an eval set. Do this before changing heldout_layouts."""
    config = load_config()
    try:
        exam = freeze_exam(config, name)
    except EvalSetError as error:
        stop(str(error))
    layouts = ", ".join(sorted({invoice.layout_id for invoice in exam}))
    console.print(
        f"Froze {len(exam)} exam invoices ({layouts}) as frozen/{name}. They will never be "
        "trained on, and every student must clear the go-live bar on them. Cost $0."
    )
