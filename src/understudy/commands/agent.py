"""Commands for the example agent: agent runs it, ingest turns its spans into traces."""

import hashlib
import time
from collections import Counter

import typer
from langgraph.graph.state import CompiledStateGraph
from opentelemetry.trace import Tracer
from rich.progress import Progress
from rich.table import Table

from understudy.agent.graph import AgentState, Decision, PayablesAgent, build_graph, run_agent
from understudy.agent.tracing import PROVIDER_NAMES, TRACER_NAME, TracedClient, start_tracing
from understudy.commands.router import estimate_replay_cost
from understudy.commands.shared import client_or_stop, confirm_cost, console, stop
from understudy.config import Config, load_config
from understudy.ingest import SpanRecord, ingest_spans
from understudy.jobs.base import load_job
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.schema import Invoice
from understudy.models.base import ModelClient, ModelError
from understudy.paths import Source, invoices_path, spans_path, traces_path
from understudy.traces import read_jsonl, write_jsonl

# A seed no other command uses, so the agent sees invoices it was never trained or scored on.
AGENT_SEED = 2
# Read it, then either file it or write a note about it.
MODEL_CALLS_PER_INVOICE = 2


def agent_command(count: int = 20, model: str = "", layout: str = "", yes: bool = False) -> None:
    """Run the accounts-payable agent on fresh synthetic invoices and show what it decided.

    --layout sends invoices of one style only, like a new supplier would.
    """
    started = time.perf_counter()
    config = load_config()
    if layout and layout not in JOB.layouts:
        stop(f"Unknown layout '{layout}'.", f"Known layouts: {', '.join(JOB.layouts)}")
    model_name = model or config.agent.model
    confirm_cost(worst_case_cost(config, model_name, count), yes)
    provider = start_tracing(spans_path(config))
    tracer = provider.get_tracer(TRACER_NAME)
    client = traced_client(config, model_name, tracer)
    graph = build_graph(PayablesAgent(client, config.agent.approval_limit, tracer=tracer))
    invoices = agent_invoices(count, layout)
    save_agent_invoices(config, invoices)
    try:
        results = run_all(graph, invoices, model_name, tracer)
    finally:
        provider.shutdown()
    console.print(decisions_table(invoices, results))
    print_summary(results, model_name, time.perf_counter() - started)
    console.print(
        f"Wrote spans to {spans_path(config)} and the invoices, with answer keys for grading "
        f"only, to {invoices_path(config, Source.AGENT)}. Next: understudy scan, or ingest"
    )


def traced_client(config: Config, model_name: str, tracer: Tracer) -> ModelClient:
    """Build the model client, wrapped so every call is recorded as a span."""
    client = client_or_stop(config, model_name)
    settings = config.get_model(model_name)
    provider_name = PROVIDER_NAMES.get(settings.provider, settings.provider)
    return TracedClient(client, tracer, settings.model_id, provider_name)


def agent_invoices(count: int, layout: str = "") -> list[Invoice]:
    """Fresh synthetic invoices, with ids made from their text so an id never changes meaning."""
    invoices = []
    for invoice in generate_invoices(count, AGENT_SEED, layout):
        fingerprint = hashlib.sha256(invoice.text.encode("utf-8")).hexdigest()[:8]
        invoices.append(invoice.model_copy(update={"id": f"agent-{fingerprint}"}))
    return invoices


def save_agent_invoices(config: Config, invoices: list[Invoice]) -> None:
    """Add this run's invoices to the agent's file; earlier runs' invoices stay."""
    path = invoices_path(config, Source.AGENT)
    by_id = {invoice.id: invoice for invoice in read_jsonl(path, Invoice)}
    for invoice in invoices:
        by_id[invoice.id] = invoice
    write_jsonl(path, sorted(by_id.values(), key=lambda invoice: invoice.id))


def worst_case_cost(config: Config, model_name: str, count: int) -> float:
    """The most a run can spend: through the router, every invoice may reach the big model."""
    paid_model = config.router.big_model if model_name == "router" else model_name
    return estimate_replay_cost(count * MODEL_CALLS_PER_INVOICE, paid_model)


def run_all(
    graph: CompiledStateGraph, invoices: list[Invoice], model_name: str, tracer: Tracer
) -> list[AgentState]:
    """Run every invoice with a progress bar, and stop with a hint if the model is unreachable."""
    results = []
    with Progress(console=console) as progress:
        task = progress.add_task(f"Agent via {model_name}", total=len(invoices))
        for invoice in invoices:
            try:
                results.append(run_agent(graph, invoice.text, invoice.id, tracer))
            except ModelError as error:
                console.print(f"[red]{error}[/red]")
                if model_name == "router":
                    console.print("Start the router first: uv run understudy serve --mode shadow")
                raise typer.Exit(1) from error
            progress.advance(task)
    return results


def first_problem(problems: list[str]) -> str:
    """The first reason a person must look, and how many more there are."""
    if not problems:
        return ""
    if len(problems) == 1:
        return problems[0]
    return f"{problems[0]} (+{len(problems) - 1} more)"


def decisions_table(invoices: list[Invoice], results: list[AgentState]) -> Table:
    """One row per invoice: the decision, who answered, how long it took and why."""
    table = Table(title="What the agent decided")
    for column in [
        "Invoice",
        "Layout",
        "Decision",
        "Answered by",
        "Seconds",
        "Category, or why a person",
    ]:
        table.add_column(column, justify="right" if column == "Seconds" else "left")
    for invoice, state in zip(invoices, results, strict=True):
        response = state["response"]
        if state["decision"] == Decision.APPROVED:
            decision = "[green]approved[/green]"
        else:
            decision = "[yellow]review[/yellow]"
        seconds = f"{response.latency_ms / 1000:.1f}"
        why = state.get("category") or first_problem(state["problems"])
        table.add_row(invoice.id, invoice.layout_id, decision, response.answered_by, seconds, why)
    return table


def print_summary(results: list[AgentState], model_name: str, seconds: float) -> None:
    """What the run read, decided and cost, in one paragraph."""
    approved = sum(1 for state in results if state["decision"] == Decision.APPROVED)
    cost = sum(state["response"].cost_usd + state["later_cost_usd"] for state in results)
    answer_counts = Counter(state["response"].answered_by or model_name for state in results)
    answered = ", ".join(f"{name} {count}" for name, count in answer_counts.most_common())
    console.print(
        f"Ran the agent on {len(results)} fresh synthetic invoices via {model_name}. "
        f"Approved {approved}, sent {len(results) - approved} to a person. "
        f"Invoices read by: {answered}. Took {seconds:.1f}s, cost ${cost:.4f}."
    )


def ingest_command() -> None:
    """Turn the agent's OpenTelemetry spans into traces that check, curate and eval can read."""
    started = time.perf_counter()
    config = load_config()
    spans = read_jsonl(spans_path(config), SpanRecord)
    if not spans:
        stop(f"No spans in {spans_path(config)}.", "Run: understudy agent")
    traces, summary = ingest_spans(load_job(config.job), spans)
    write_jsonl(traces_path(config, "agent"), traces)
    answered = Counter(trace.model for trace in traces)
    by_model = ", ".join(f"{name} {count}" for name, count in answered.most_common())
    console.print(
        f"Read {summary.spans} spans: {summary.model_calls} model calls, "
        f"{summary.failed_calls} failed, {summary.without_content} without messages, "
        f"{summary.other_steps} from the agent's other steps. "
        f"Wrote {len(traces)} traces to {traces_path(config, 'agent')} (answered by: {by_model}) "
        f"in {time.perf_counter() - started:.1f}s, cost $0. "
        "Next: understudy check --model agent"
    )
