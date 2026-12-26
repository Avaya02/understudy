"""The kit must work for any job. This proves it with a second one: sorting support tickets."""

import re
from pathlib import Path

import pytest
from pydantic import BaseModel

import understudy
from understudy.config import Config, ConfigError
from understudy.curate import curate
from understudy.evaluate import check_traces, score_model
from understudy.jobs.base import Job, load_job
from understudy.router.modes import agreement, failed_fields
from understudy.schemas import CheckResult, Example, Trace

SOURCE = Path(understudy.__file__).parent
CATEGORIES = {"billing", "delivery", "other"}


class Ticket(BaseModel):
    category: str
    order_id: str


def check_ticket(answer: Ticket, text: str) -> list[CheckResult]:
    return [
        CheckResult(field="category", passed=answer.category in CATEGORIES),
        CheckResult(field="order_id", passed=answer.order_id in text),
    ]


TICKETS = Job(
    answer_model=Ticket,
    instructions="Sort this ticket. Schema: {schema}",
    request="Ticket: ",
    check=check_ticket,
)
TICKET = TICKETS.example_model(
    id="t1",
    layout_id="email",
    text="Order 881 never arrived",
    answer=Ticket(category="delivery", order_id="881"),
)
GOOD = '{"category": "delivery", "order_id": "881"}'
WRONG = '{"category": "delivery", "order_id": "999"}'


def ticket_trace(reply: str, text: str = TICKET.text) -> Trace:
    return Trace(
        model="qwen-9b",
        input=text,
        output=reply,
        latency_ms=1,
        input_tokens=1,
        output_tokens=1,
        cost_usd=0,
        metadata={"invoice_id": "t1", "layout_id": "email"},
    )


def test_prompts_come_from_the_job() -> None:
    assert "order_id" in TICKETS.system_prompt()
    assert TICKETS.input_text(TICKETS.user_prompt("hello")) == "hello"


def test_check_and_score_work_for_another_job() -> None:
    traces = [ticket_trace(GOOD), ticket_trace(WRONG)]
    checked, tally = check_traces(TICKETS, traces, {"t1": TICKET})
    assert [row.passed for row in checked] == [True, False]
    assert tally.correct == {"category": 2, "order_id": 1}
    score = score_model(TICKETS, "small", traces, {"t1": TICKET})
    assert score.fully_correct_rate == 0.5
    assert score.checker_precision == 1.0


def test_curate_works_for_another_job() -> None:
    checked, _ = check_traces(TICKETS, [ticket_trace(GOOD), ticket_trace(WRONG, "Order 5")], {})
    train, validation, _ = curate(TICKETS, checked, Config(models={}), "qwen-9b")
    assert [example.messages[2].content for example in train + validation] == [
        '{"category":"delivery","order_id":"881"}'
    ]


def test_router_checks_work_for_another_job() -> None:
    assert failed_fields(TICKETS, WRONG, TICKET.text) == ["order_id"]
    assert failed_fields(TICKETS, "not json", TICKET.text) == ["category", "order_id"]
    assert agreement(TICKETS, WRONG, GOOD) == 0.5


def test_examples_read_back_with_the_jobs_answer_type() -> None:
    row = TICKETS.example_model.model_validate_json(TICKET.model_dump_json())
    assert isinstance(row, Example)
    assert isinstance(row.answer, Ticket)


def test_unknown_job_says_so() -> None:
    with pytest.raises(ConfigError, match="No job found"):
        load_job("understudy.jobs.nothing_here")


def test_the_engine_never_imports_the_gst_job() -> None:
    # The example agent is a client of this one job, so it may.
    allowed = {"agent/graph.py", "agent/steps.py", "commands/agent.py"}
    importing = set()
    for path in SOURCE.rglob("*.py"):
        name = path.relative_to(SOURCE).as_posix()
        if name.startswith("jobs/gst_invoice/"):
            continue
        if re.search(r"^from understudy\.jobs\.gst_invoice", path.read_text(), re.MULTILINE):
            importing.add(name)
    assert importing == allowed
