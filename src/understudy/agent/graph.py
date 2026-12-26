"""An accounts-payable agent built with LangGraph: read an invoice, check it, approve or review.

It pays a model three times: to read the invoice, to file an approved one under a category, and
to write the reviewer a note about a rejected one. Whether to approve is decided by rules alone.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from opentelemetry.trace import Tracer

from understudy.agent.steps import (
    CATEGORY_PROMPT,
    NOTE_PROMPT,
    category_question,
    note_question,
    read_category,
    read_note,
)
from understudy.agent.tracing import default_tracer
from understudy.jobs.gst_invoice.checker import check_extraction
from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.schema import Extraction
from understudy.models.base import ModelClient, ModelError, ModelResponse

AGENT_NAME = "payables-agent"


class Decision(StrEnum):
    """What the agent does with an invoice in the end."""

    APPROVED = "approved"
    NEEDS_REVIEW = "needs_review"


class AgentState(TypedDict, total=False):
    """What the agent knows about one invoice. Each step adds to it."""

    invoice_text: str
    response: ModelResponse  # the model's raw reply, with latency, cost and who answered
    extraction: Extraction | None  # None when the reply could not be read
    read_error: str
    problems: list[str]  # every reason a person must look before this invoice is paid
    decision: Decision
    category: str  # approved invoices only
    review_note: str  # invoices sent to review only
    later_cost_usd: float  # the category or the note; reading the invoice is in response


@dataclass
class PayablesAgent:
    """The agent's steps, and what they need: a model, an approval limit and a payments ledger."""

    client: ModelClient
    approval_limit: Decimal
    today: date = field(default_factory=date.today)
    # (seller GSTIN, invoice number) of every invoice approved so far, to catch duplicates.
    paid: set[tuple[str, str]] = field(default_factory=set)
    tracer: Tracer = field(default_factory=default_tracer)

    def extract(self, state: AgentState) -> AgentState:
        """Ask the model for the invoice's fields. A reply it cannot read is noted, not raised."""
        with self.tracer.start_as_current_span("extract") as span:
            user_prompt = JOB.user_prompt(state["invoice_text"])
            response = self.client.complete(JOB.system_prompt(), user_prompt)
            try:
                extraction = JOB.parse(response.text)
            except ModelError as error:
                reason = str(error).splitlines()[0]
                span.set_attribute("understudy.read_error", reason)
                return {"response": response, "extraction": None, "read_error": reason}
            return {"response": response, "extraction": extraction, "read_error": ""}

    def validate(self, state: AgentState) -> AgentState:
        """List every reason this invoice cannot be paid without a person looking first."""
        with self.tracer.start_as_current_span("validate") as span:
            problems = self.find_problems(state)
            span.set_attribute("understudy.problems", problems)
            return {"problems": problems}

    def find_problems(self, state: AgentState) -> list[str]:
        """The checker's rejections, plus the business rules: the approval limit and duplicates."""
        extraction = state["extraction"]
        if extraction is None:
            return [f"The reply could not be read: {state['read_error']}"]
        problems = []
        for result in check_extraction(extraction, state["invoice_text"], self.today):
            if not result.passed:
                problems.append(f"{result.field}: {result.reason}")
        if extraction.grand_total > self.approval_limit:
            problems.append(
                f"grand_total {extraction.grand_total} is above the {self.approval_limit} limit"
            )
        if (extraction.seller_gstin, extraction.invoice_number) in self.paid:
            problems.append(f"invoice {extraction.invoice_number} from this seller is already paid")
        return problems

    def categorize(self, state: AgentState) -> AgentState:
        """Ask the model which expense category a clean invoice belongs to."""
        with self.tracer.start_as_current_span("categorize") as span:
            question = category_question(state["extraction"])
            response = self.client.complete(CATEGORY_PROMPT, question)
            category = read_category(response.text)
            span.set_attribute("understudy.category", category)
            return {
                "category": category,
                "later_cost_usd": response.cost_usd,
            }

    def write_note(self, state: AgentState) -> AgentState:
        """Ask the model to explain to the reviewer why this invoice was held."""
        with self.tracer.start_as_current_span("write_note") as span:
            question = note_question(state["extraction"], state["problems"])
            response = self.client.complete(NOTE_PROMPT, question)
            note = read_note(response.text, state["problems"])
            span.set_attribute("understudy.review_note", note)
            return {
                "review_note": note,
                "later_cost_usd": response.cost_usd,
            }

    def approve(self, state: AgentState) -> AgentState:
        """Record the invoice as paid, so the same invoice sent again is caught."""
        with self.tracer.start_as_current_span("approve"):
            extraction = state["extraction"]
            self.paid.add((extraction.seller_gstin, extraction.invoice_number))
            return {"decision": Decision.APPROVED}

    def send_to_review(self, state: AgentState) -> AgentState:
        """Leave the invoice for a person; its problems say what to look at."""
        with self.tracer.start_as_current_span("review"):
            return {"decision": Decision.NEEDS_REVIEW}


def next_step(state: AgentState) -> str:
    """After validate: a clean invoice is filed and approved, anything else goes to review."""
    if state["problems"]:
        return "write_note"
    return "categorize"


def build_graph(agent: PayablesAgent) -> CompiledStateGraph:
    """Wire the steps together: extract, validate, then file and approve, or explain and hold."""
    builder = StateGraph(AgentState)
    builder.add_node("extract", agent.extract)
    builder.add_node("validate", agent.validate)
    builder.add_node("categorize", agent.categorize)
    builder.add_node("approve", agent.approve)
    builder.add_node("write_note", agent.write_note)
    builder.add_node("review", agent.send_to_review)
    builder.add_edge(START, "extract")
    builder.add_edge("extract", "validate")
    builder.add_conditional_edges("validate", next_step, ["categorize", "write_note"])
    builder.add_edge("categorize", "approve")
    builder.add_edge("write_note", "review")
    builder.add_edge("approve", END)
    builder.add_edge("review", END)
    return builder.compile()


def run_agent(
    graph: CompiledStateGraph,
    invoice_text: str,
    invoice_id: str = "",
    tracer: Tracer | None = None,
) -> AgentState:
    """Run one invoice through the agent, inside one span that the steps' spans hang from."""
    tracer = tracer or default_tracer()
    with tracer.start_as_current_span(f"invoke_agent {AGENT_NAME}") as span:
        span.set_attributes(
            {
                "gen_ai.operation.name": "invoke_agent",
                "gen_ai.agent.name": AGENT_NAME,
                "understudy.invoice_id": invoice_id,
            }
        )
        state = graph.invoke({"invoice_text": invoice_text})
        span.set_attribute("understudy.decision", str(state["decision"]))
        return state
