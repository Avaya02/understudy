from pathlib import Path

import httpx
import pytest

from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.router.replay import (
    Outcome,
    ReplayError,
    load_latest_stats,
    save_stats,
    send_one,
    summarize,
)
from understudy.router.schemas import Mode, RoutingInfo

INVOICE = generate_invoices(1, seed=6)[0]


def info(
    served_by: str, student_passed: bool | None, agreement: float | None = None
) -> RoutingInfo:
    return RoutingInfo(
        mode=Mode.SHADOW,
        served_by=served_by,
        student_passed=student_passed,
        agreement=agreement,
        latency_ms=100,
        cost_usd=0.001,
    )


def test_summarize_counts_rates() -> None:
    outcomes = [
        Outcome(info("big", True, 1.0), True),
        Outcome(info("big", False, 0.5), True),
        Outcome(info("student", True), False),
        Outcome(info("big", None), True),
    ]
    stats = summarize("r", outcomes, errors=1)
    assert stats.requests == 5
    assert stats.errors == 1
    assert stats.student_served_rate == 0.25
    assert stats.fallback_rate == pytest.approx(1 / 3)
    assert stats.agreement_rate == 0.5
    assert stats.field_agreement == 0.75
    assert stats.served_correct_rate == 0.75
    assert stats.total_cost_usd == pytest.approx(0.004)


def test_summarize_with_no_answers_raises() -> None:
    with pytest.raises(ReplayError):
        summarize("r", [], errors=3)


def test_send_one_scores_the_served_answer() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-understudy-run"] == "r9"
        body = {
            "id": "chatcmpl-1",
            "created": 0,
            "model": "student",
            "choices": [
                {"message": {"role": "assistant", "content": INVOICE.answer.model_dump_json()}}
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            "understudy": info("student", True).model_dump(mode="json"),
        }
        return httpx.Response(200, json=body)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    outcome = send_one(JOB, http_client, "http://router/v1/chat/completions", "r9", INVOICE)
    assert outcome.served_correct is True
    assert outcome.info.served_by == "student"


def test_stats_save_and_load_latest(tmp_path: Path) -> None:
    assert load_latest_stats(tmp_path) is None
    first = summarize("replay-1", [Outcome(info("big", None), True)], 0)
    second = summarize("replay-2", [Outcome(info("big", None), True)], 0)
    save_stats(first, tmp_path)
    save_stats(second, tmp_path)
    assert load_latest_stats(tmp_path).run_id == "replay-2"
