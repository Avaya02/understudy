"""The improve command: find failures, retrain, test the new student, then propose it."""

import subprocess
import tarfile
import time
from enum import StrEnum
from pathlib import Path

from understudy.commands.data import check_command, check_traces_of
from understudy.commands.mining import mine_and_save
from understudy.commands.scoring import decide, score_eval_sets
from understudy.commands.shared import (
    confirm_cost,
    console,
    load_inputs,
    run_with_progress,
    stop,
)
from understudy.config import DEFAULT_CONFIG_PATH, Config, load_config
from understudy.eval_sets import REVIEWED_FAILURES, eval_set_names
from understudy.improve import (
    ImproveError,
    ImproveRun,
    add_candidate,
    next_student,
    promote,
    pull_request_body,
)
from understudy.paths import Source, curated_dir
from understudy.pull_request import PullRequestError, open_pull_request
from understudy.schemas import ChatExample, GateVerdict
from understudy.traces import read_jsonl

MINIMUM_FAILURES = 10
EXPECTED_GPU_MINUTES = 30
VOLUME = "understudy-results"
MODAL = ["uvx", "modal"]


class Stage(StrEnum):
    """The steps, so a run that stopped can carry on from where it was."""

    FIND = "find"
    TRAIN = "train"
    COLLECT = "collect"
    JUDGE = "judge"
    PROPOSE = "propose"


def improve_command(
    start_at: Stage = Stage.FIND, source: Source = Source.AGENT, yes: bool = False
) -> None:
    """Learn from the agent's failures: find, retrain, test, then open a pull request.

    --source calls learns from real calls instead of the example agent's.
    A person always decides: this command never changes which model the router uses.
    """
    started = time.perf_counter()
    config = load_config()
    candidate = next_student(config.router.student, config.models)
    stages = list(Stage)
    todo = stages[stages.index(start_at) :]
    if Stage.FIND in todo:
        find_failures(config, candidate, source)
    # From here on, use a copy of the settings that knows the new student.
    config = load_config(settings_path(config, candidate))
    if Stage.TRAIN in todo:
        train_on_modal(config, candidate, yes)
    if Stage.COLLECT in todo:
        collect_results(config, candidate)
    if Stage.JUDGE in todo:
        verdict = judge(config, candidate)
    else:
        verdict = load_verdict(config, candidate)
    if not verdict.passed:
        stop(f"{candidate} did not pass the gate, so nothing is proposed.")
    link = propose(config, candidate, verdict)
    minutes = (time.perf_counter() - started) / 60
    console.print(f"Opened {link} in {minutes:.0f} minutes. Merge it to switch the router over.")


def folder_for(config: Config, candidate: str) -> Path:
    """This run's own folder."""
    return config.pipeline.runs_dir / "improve" / candidate


def settings_path(config: Config, candidate: str) -> Path:
    """The settings with the new student added. Under data/, which is uploaded for training."""
    return config.pipeline.data_dir / "improve" / f"{candidate}.toml"


def save_run(config: Config, run: ImproveRun) -> None:
    """Write what the run did so far."""
    path = folder_for(config, run.candidate) / "run.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(run.model_dump_json(indent=2), encoding="utf-8")


def load_run(config: Config, candidate: str) -> ImproveRun:
    """Read what earlier stages did, or stop."""
    path = folder_for(config, candidate) / "run.json"
    if not path.exists():
        stop(f"No improve run for {candidate} yet.", "Run: understudy improve")
    return ImproveRun.model_validate_json(path.read_text(encoding="utf-8"))


def find_failures(config: Config, candidate: str, source: Source = Source.AGENT) -> None:
    """Stage 1: check the student on the traffic, and turn part of its failures into tests."""
    current = config.router.student
    invoices = load_inputs(config, source)
    console.rule(f"1. Find where {current} fails")
    traces = run_with_progress(config, current, invoices, workers=0, yes=False)
    # Saved too, so the console can show examples of what was rejected.
    check_command(current)
    checked = check_traces_of(config, traces)
    failures = [row for row in checked if not row.passed]
    if len(failures) < MINIMUM_FAILURES:
        stop(
            f"The checker rejected only {len(failures)} of {len(checked)} answers.",
            f"That is too few to learn from (at least {MINIMUM_FAILURES}).",
        )
    # Half of the agent's failures become tests. For real calls, a person picks and confirms them.
    split = source != Source.CALLS
    report = mine_and_save(config, current, checked, split=split, source=source)
    if source == Source.CALLS and REVIEWED_FAILURES not in eval_set_names(config):
        stop(
            "Nobody has confirmed answers to these failures, so a new student cannot be tested.",
            "Run: understudy review --failed, then understudy improve --source calls",
        )
    score_eval_sets(config, current, "all", workers=0, yes=False)
    try:
        settings = add_candidate(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"), config, candidate)
    except ImproveError as error:
        stop(str(error))
    path = settings_path(config, candidate)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(settings, encoding="utf-8")
    run = ImproveRun(
        current=current,
        candidate=candidate,
        source=source,
        traffic=len(checked),
        rejected=len(failures),
        clusters=report.clusters,
    )
    save_run(config, run)


def modal(arguments: list[str], next_step: str) -> None:
    """Run one Modal command, showing its output, or stop and say how to carry on."""
    if subprocess.run([*MODAL, *arguments], check=False).returncode != 0:
        stop(f"modal {arguments[0]} failed.", next_step)


def train_on_modal(config: Config, candidate: str, yes: bool) -> None:
    """Stage 2: label the new invoices with the teacher, retrain and sit every exam, on a GPU."""
    estimate = config.training.gpu_usd_per_hour * EXPECTED_GPU_MINUTES / 60
    console.rule(f"2. Train {candidate} on Modal, about ${estimate:.2f}")
    confirm_cost(estimate, yes)
    load_run(config, candidate)
    data_dir = str(config.pipeline.data_dir)
    retry = "Then carry on with: improve --start-at train"
    modal(["volume", "put", "--force", VOLUME, data_dir, "data"], retry)
    settings = settings_path(config, candidate).as_posix()
    script = ["--script", "pod_retrain.sh", "--config", settings]
    modal(
        ["run", "--detach", "scripts/modal_run.py", *script],
        "If only the connection dropped, the training may still finish: watch it with "
        "uvx modal app list, then run: improve --start-at collect",
    )


def collect_results(config: Config, candidate: str) -> None:
    """Stage 3: fetch the scores, the traces and the trained model, and add it to Ollama."""
    console.rule(f"3. Collect {candidate}")
    run = load_run(config, candidate)
    folder = folder_for(config, candidate)
    retry = "Then carry on with: improve --start-at collect"
    modal(["volume", "get", "--force", VOLUME, "latest", str(folder)], retry)
    latest = folder / "latest"
    with tarfile.open(latest / "results.tar.gz") as archive:
        if f"runs/scores/{candidate}.json" not in archive.getnames():
            stop(f"Modal holds no finished results for {candidate}.", retry)
        archive.extractall(".", filter="data")
    model_path = config.training.output_dir / "student-q8_0.gguf"
    (latest / "student-q8_0.gguf").replace(model_path)
    model_id = config.get_model(candidate).model_id
    subprocess.run(["bash", "scripts/ollama_import.sh", model_id, str(model_path)], check=True)
    run.gpu_minutes = float((latest / "minutes.txt").read_text(encoding="utf-8"))
    run.gpu_cost_usd = run.gpu_minutes / 60 * config.training.gpu_usd_per_hour
    save_run(config, run)


def judge(config: Config, candidate: str) -> GateVerdict:
    """Stage 4: the eval gate, plus a count of what the student was trained on."""
    console.rule(f"4. Test {candidate} against {config.router.student}")
    run = load_run(config, candidate)
    traffic_ids = {item.id for item in load_inputs(config, run.source)}
    examples = read_jsonl(curated_dir(config) / "train.jsonl", ChatExample)
    from_traffic = [row for row in examples if row.metadata["invoice_id"] in traffic_ids]
    run.train_examples = len(examples)
    run.train_examples_from_traffic = len(from_traffic)
    save_run(config, run)
    return decide(config, candidate)


def load_verdict(config: Config, candidate: str) -> GateVerdict:
    """The gate's saved decision, or stop."""
    path = config.pipeline.runs_dir / "gates" / f"{candidate}.json"
    if not path.exists():
        stop(f"{candidate} has not been judged.", "Run: understudy improve --start-at judge")
    return GateVerdict.model_validate_json(path.read_text(encoding="utf-8"))


def propose(config: Config, candidate: str, verdict: GateVerdict) -> str:
    """Stage 5: open a pull request that switches the router over, with the evidence in it."""
    console.rule("5. Open a pull request")
    current = config.router.student
    body = pull_request_body(load_run(config, candidate), verdict)

    def change(toml_text: str) -> str:
        return promote(add_candidate(toml_text, config, candidate), candidate)

    try:
        return open_pull_request(
            file_name=DEFAULT_CONFIG_PATH.name,
            change=change,
            branch=f"improve/{candidate}",
            title=f"Promote {candidate}: it beat {current} on every eval set",
            body=body,
        )
    except (PullRequestError, ImproveError) as error:
        stop(str(error), "Then carry on with: improve --start-at propose")
