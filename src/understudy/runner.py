"""Run one model over many invoices, reusing cached answers and saving every call as a trace."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from understudy.jobs.base import Job
from understudy.models.base import ModelClient, ModelError
from understudy.schemas import Input, Trace
from understudy.traces import append_jsonl, input_hash, read_jsonl


@dataclass
class RunSummary:
    """What a run did, for the CLI's closing summary."""

    new_calls: int = 0
    cached: int = 0
    errors: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0


def call_model(job: Job, client: ModelClient, invoice: Input, key: str) -> Trace:
    """Make one call and turn it into a trace. A failed call becomes a trace with no output."""
    metadata = {"invoice_id": invoice.id, "layout_id": invoice.layout_id, "input_hash": key}
    try:
        response = client.complete(job.system_prompt(), job.user_prompt(invoice.text))
    except ModelError as error:
        metadata["error"] = str(error)
        return Trace(
            model=client.name,
            input=invoice.text,
            output="",
            latency_ms=0,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            metadata=metadata,
        )
    return Trace(
        model=client.name,
        input=invoice.text,
        output=response.text,
        latency_ms=response.latency_ms,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cost_usd=response.cost_usd,
        metadata=metadata,
    )


def run_model(
    job: Job,
    client: ModelClient,
    model_id: str,
    invoices: list[Input],
    traces_path: Path,
    workers: int = 1,
    on_progress: Callable[[], None] | None = None,
) -> tuple[list[Trace], RunSummary]:
    """Return one trace per invoice, in order. New answers are appended to traces_path."""
    started = time.perf_counter()
    summary = RunSummary()
    system_prompt = job.system_prompt()
    cache = {trace.metadata.get("input_hash"): trace for trace in read_jsonl(traces_path, Trace)}
    traces_by_invoice: dict[str, Trace] = {}
    to_call = []
    for invoice in invoices:
        key = input_hash(model_id, system_prompt, job.user_prompt(invoice.text))
        if key in cache:
            # The same text may have been answered under another id, e.g. as a real call.
            ids = {"invoice_id": invoice.id, "layout_id": invoice.layout_id}
            metadata = {**cache[key].metadata, **ids}
            traces_by_invoice[invoice.id] = cache[key].model_copy(update={"metadata": metadata})
            summary.cached += 1
            if on_progress:
                on_progress()
        else:
            to_call.append((invoice, key))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(call_model, job, client, invoice, key) for invoice, key in to_call]
        for future in as_completed(futures):
            trace = future.result()
            traces_by_invoice[trace.metadata["invoice_id"]] = trace
            if "error" in trace.metadata:
                summary.errors += 1
            else:
                # Only good answers are cached, so a failed call is retried next run.
                append_jsonl(traces_path, trace)
                summary.new_calls += 1
                summary.cost_usd += trace.cost_usd
            if on_progress:
                on_progress()
    summary.seconds = time.perf_counter() - started
    return [traces_by_invoice[invoice.id] for invoice in invoices], summary
