"""The agent command: run the example agent on fresh invoices. cli.py registers it."""

import time
from collections import Counter

import typer
from langgraph.graph.state import CompiledStateGraph
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from understudy.agent.graph import AgentState, Decision, PayablesAgent, build_graph, run_agent
from understudy.config import Config, ConfigError, load_config
from understudy.invoices.generator import generate_invoices
from understudy.models.base import ModelError
from understudy.models.factory import build_client
from understudy.router.commands import CONFIRM_ABOVE_USD, estimate_replay_cost
from understudy.schemas import Invoice

console = Console()
# A seed no other command uses, so the agent sees invoices it was never trained or scored on.
AGENT_SEED = 2


def agent_command(count: int = 20, model: str = "", yes: bool = False) -> None:
    """Run the accounts-payable agent on fresh synthetic invoices and show what it decided."""
    started = time.perf_counter()
    config = load_config()
    model_name = model or config.agent.model
    estimate = worst_case_cost(config, model_name, count)
    if estimate > CONFIRM_ABOVE_USD and not yes:
        typer.confirm(f"This run may cost up to ${estimate:.2f}. Continue?", abort=True)
    try:
        client = build_client(model_name, config)
    except ConfigError as error:
        console.print(f"[red]{error}[/red]")
        raise typer.Exit(1) from error
    graph = build_graph(PayablesAgent(client, config.agent.approval_limit))
    invoices = generate_invoices(count, seed=AGENT_SEED)
    results = run_all(graph, invoices, model_name)
    console.print(decisions_table(invoices, results))
    print_summary(results, model_name, time.perf_counter() - started)


def worst_case_cost(config: Config, model_name: str, count: int) -> float:
    """The most a run can spend: through the router, every invoice may reach the big model."""
    paid_model = config.router.big_model if model_name == "router" else model_name
    return estimate_replay_cost(count, paid_model)


def run_all(
    graph: CompiledStateGraph, invoices: list[Invoice], model_name: str
) -> list[AgentState]:
    """Run every invoice with a progress bar, and stop with a hint if the model is unreachable."""
    results = []
    with Progress(console=console) as progress:
        task = progress.add_task(f"Agent via {model_name}", total=len(invoices))
        for invoice in invoices:
            try:
                results.append(run_agent(graph, invoice.text))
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
    for column in ["Invoice", "Layout", "Decision", "Answered by", "Seconds", "Why a person"]:
        table.add_column(column, justify="right" if column == "Seconds" else "left")
    for invoice, state in zip(invoices, results, strict=True):
        response = state["response"]
        if state["decision"] == Decision.APPROVED:
            decision = "[green]approved[/green]"
        else:
            decision = "[yellow]review[/yellow]"
        seconds = f"{response.latency_ms / 1000:.1f}"
        why = first_problem(state["problems"])
        table.add_row(invoice.id, invoice.layout_id, decision, response.answered_by, seconds, why)
    return table


def print_summary(results: list[AgentState], model_name: str, seconds: float) -> None:
    """What the run read, decided and cost, in one paragraph."""
    approved = sum(1 for state in results if state["decision"] == Decision.APPROVED)
    cost = sum(state["response"].cost_usd for state in results)
    answer_counts = Counter(state["response"].answered_by or model_name for state in results)
    answered = ", ".join(f"{name} {count}" for name, count in answer_counts.most_common())
    console.print(
        f"Ran the agent on {len(results)} fresh synthetic invoices via {model_name}. "
        f"Approved {approved}, sent {len(results) - approved} to a person. "
        f"Answered by: {answered}. Wrote no files (traces come in v2 step 2). "
        f"Took {seconds:.1f}s, cost ${cost:.4f}."
    )
