"""Pieces of the public demo: sample invoices with saved answers, answer cards, a rate limiter."""

import shutil
import time
from pathlib import Path

from pydantic import BaseModel

from understudy.jobs.base import Job
from understudy.models.base import ModelResponse
from understudy.report import load_latest_report, save_report
from understudy.router.schemas import FieldResult, ModelAnswer, Sample
from understudy.scan import SCAN_FILE
from understudy.schemas import Example, Trace
from understudy.traces import read_jsonl, write_jsonl

SAMPLES_FILE = "samples.jsonl"


def make_answer(
    job: Job,
    label: str,
    model: str,
    response: ModelResponse,
    invoice_text: str,
    expected: BaseModel | None,
    cached: bool,
) -> ModelAnswer:
    """Run the checker on one answer, and mark each field right or wrong when the key is known."""
    extraction = job.parse_or_none(response.text)
    checks = job.check_reply(response.text, invoice_text)
    correct = job.score(extraction, expected) if expected else {}
    fields = [
        FieldResult(
            field=check.field,
            checker_passed=check.passed,
            reason=check.reason,
            correct=correct.get(check.field),
        )
        for check in checks
    ]
    return ModelAnswer(
        label=label,
        model=model,
        output=response.text,
        extraction=extraction.model_dump(mode="json") if extraction else None,
        fields=fields,
        passed=all(check.passed for check in checks),
        latency_ms=response.latency_ms,
        cost_usd=response.cost_usd,
        cached=cached,
    )


def trace_to_response(trace: Trace) -> ModelResponse:
    """A saved trace in the shape of a live reply."""
    return ModelResponse(
        trace.output, trace.input_tokens, trace.output_tokens, trace.latency_ms, trace.cost_usd
    )


def latest_traces_by_invoice(path: Path) -> dict[str, Trace]:
    """Index a model's traces by invoice id; a later trace replaces an earlier one."""
    traces = {}
    for trace in read_jsonl(path, Trace):
        traces[trace.metadata.get("invoice_id", "")] = trace
    return traces


def saved_traces(traces_dir: Path, model: str) -> dict[str, Trace]:
    """A model's saved answers by invoice id, including those it gave to the example agent."""
    served = latest_traces_by_invoice(traces_dir / "agent.jsonl")
    given = {invoice_id: trace for invoice_id, trace in served.items() if trace.model == model}
    return given | latest_traces_by_invoice(traces_dir / f"{model}.jsonl")


def build_samples(
    job: Job, invoices: list[Example], traces_dir: Path, models: dict[str, str]
) -> list[Sample]:
    """Attach each compared model's saved answer to each sample invoice. models: name -> label."""
    traces_by_model = {name: saved_traces(traces_dir, name) for name in models}
    samples = []
    for invoice in invoices:
        saved_answers = []
        for name, label in models.items():
            trace = traces_by_model[name].get(invoice.id)
            if trace is not None:
                response = trace_to_response(trace)
                answer = make_answer(job, label, name, response, invoice.text, invoice.answer, True)
                saved_answers.append(answer)
        samples.append(
            Sample(
                id=invoice.id,
                layout_id=invoice.layout_id,
                text=invoice.text,
                answer=invoice.answer.model_dump(mode="json"),
                saved_answers=saved_answers,
            )
        )
    return samples


def known_failures(
    job: Job, invoices: list[Example], traces_dir: Path, student: str
) -> list[Example]:
    """The invoices whose answer from the student the checker rejects, shortest first."""
    traces = saved_traces(traces_dir, student)
    rejected = []
    for invoice in sorted(invoices, key=lambda invoice: len(invoice.text)):
        trace = traces.get(invoice.id)
        if trace and not all(check.passed for check in job.check_reply(trace.output, invoice.text)):
            rejected.append(invoice)
    return rejected


def load_samples(demo_dir: Path) -> dict[str, Sample]:
    """Read the exported samples, keyed by id. None exported yet reads as empty."""
    return {sample.id: sample for sample in read_jsonl(demo_dir / SAMPLES_FILE, Sample)}


def write_snapshot(
    samples: list[Sample], runs_dir: Path, snapshot_dir: Path, with_scan: bool = False
) -> list[Path]:
    """Copy what the demo serves into a small folder laid out like runs/, for deploys.

    runs/ is git-ignored; the snapshot is committed so a server can build from the repo alone.
    It is public, so with_scan must be False when the scan read anyone's real calls.
    """
    if snapshot_dir.exists():
        shutil.rmtree(snapshot_dir)
    written = [snapshot_dir / "demo" / SAMPLES_FILE]
    write_jsonl(written[0], samples)
    console_file = runs_dir / "demo" / "console.json"
    if console_file.exists():
        written.append(snapshot_dir / "demo" / console_file.name)
        shutil.copyfile(console_file, written[-1])
    report = load_latest_report(runs_dir)
    if report is not None:
        written.append(save_report(report, snapshot_dir))
    scan_file = runs_dir / SCAN_FILE
    if with_scan and scan_file.exists():
        written.append(snapshot_dir / SCAN_FILE)
        shutil.copyfile(scan_file, written[-1])
    replays = sorted((runs_dir / "router" / "replays").glob("*.json"))
    if replays:
        target = snapshot_dir / "router" / "replays" / replays[-1].name
        target.parent.mkdir(parents=True)
        shutil.copyfile(replays[-1], target)
        written.append(target)
    return written


def server_settings(toml_text: str, snapshot_dir: Path) -> str:
    """understudy.toml for the public server: it reads the snapshot, and Ollama is a neighbour.

    docker-compose.yml calls the Ollama container "ollama".
    """
    changed = toml_text.replace("http://localhost:11434", "http://ollama:11434")
    return changed.replace('runs_dir = "runs"', f'runs_dir = "{snapshot_dir.as_posix()}"')


class RateLimiter:
    """Allows each caller a fixed number of tries per rolling window."""

    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.tries: dict[str, list[float]] = {}

    def allow(self, caller: str, now: float | None = None) -> bool:
        """Record a try and say whether it is within the limit."""
        current = time.monotonic() if now is None else now
        recent = [
            moment
            for moment in self.tries.get(caller, [])
            if current - moment < self.window_seconds
        ]
        if len(recent) >= self.limit:
            self.tries[caller] = recent
            return False
        recent.append(current)
        self.tries[caller] = recent
        return True
