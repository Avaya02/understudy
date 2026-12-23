import asyncio

import pytest

from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelError, ModelResponse
from understudy.router.modes import Router, agreement, in_canary
from understudy.router.schemas import Mode

INVOICE = generate_invoices(1, seed=3)[0]
GOOD_REPLY = INVOICE.answer.model_dump_json()
WRONG_NUMBER_REPLY = INVOICE.answer.model_copy(update={"invoice_number": "X-1"}).model_dump_json()


class FakeClient:
    """Answers every prompt with the same text, or fails, and counts its calls."""

    def __init__(self, name: str, reply: str = GOOD_REPLY, fail: bool = False) -> None:
        self.name = name
        self.reply = reply
        self.fail = fail
        self.calls = 0

    async def acomplete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        self.calls += 1
        if self.fail:
            raise ModelError(f"{self.name} is down")
        cost = 0.001 if self.name == "big" else 0.0
        return ModelResponse(self.reply, 100, 50, 10, cost)


def route(router: Router):
    return asyncio.run(router.route("system", INVOICE.text))


def make_router(mode: Mode, student: FakeClient, big: FakeClient, share: float = 0.1) -> Router:
    return Router(JOB, student=student, big=big, mode=mode, canary_share=share)


def test_off_mode_calls_only_the_big_model() -> None:
    student, big = FakeClient("student"), FakeClient("big")
    routed = route(make_router(Mode.OFF, student, big))
    assert routed.info.served_by == "big"
    assert routed.info.student_passed is None
    assert (student.calls, big.calls) == (0, 1)


def test_full_mode_serves_a_student_answer_that_passes() -> None:
    student, big = FakeClient("student"), FakeClient("big")
    routed = route(make_router(Mode.FULL, student, big))
    assert routed.info.served_by == "student"
    assert routed.info.fallback is False
    assert routed.info.cost_usd == 0.0
    assert big.calls == 0


def test_full_mode_falls_back_when_the_checker_rejects() -> None:
    student, big = FakeClient("student", WRONG_NUMBER_REPLY), FakeClient("big")
    routed = route(make_router(Mode.FULL, student, big))
    assert routed.info.served_by == "big"
    assert routed.info.fallback is True
    assert routed.info.failed_fields == ["invoice_number"]
    assert routed.response.text == GOOD_REPLY


def test_full_mode_falls_back_when_the_student_is_down() -> None:
    student, big = FakeClient("student", fail=True), FakeClient("big")
    routed = route(make_router(Mode.FULL, student, big))
    assert routed.info.fallback is True
    assert "student is down" in routed.info.student_error


def test_big_model_failure_raises() -> None:
    student, big = FakeClient("student", WRONG_NUMBER_REPLY), FakeClient("big", fail=True)
    with pytest.raises(ModelError):
        route(make_router(Mode.FULL, student, big))


def test_shadow_serves_big_and_records_agreement() -> None:
    student, big = FakeClient("student", WRONG_NUMBER_REPLY), FakeClient("big")
    routed = route(make_router(Mode.SHADOW, student, big))
    assert routed.info.served_by == "big"
    assert routed.response.text == GOOD_REPLY
    assert routed.info.student_passed is False
    assert routed.info.agreement == pytest.approx(10 / 11)
    assert (student.calls, big.calls) == (1, 1)


def test_shadow_survives_a_student_failure() -> None:
    student, big = FakeClient("student", fail=True), FakeClient("big")
    routed = route(make_router(Mode.SHADOW, student, big))
    assert routed.info.served_by == "big"
    assert routed.info.agreement is None
    assert routed.info.student_error


def test_canary_share_zero_and_one() -> None:
    assert not in_canary("any request", 0.0)
    assert in_canary("any request", 1.0)


def test_canary_is_stable_and_roughly_the_right_share() -> None:
    keys = [f"request {number}" for number in range(2000)]
    first = [in_canary(key, 0.1) for key in keys]
    assert first == [in_canary(key, 0.1) for key in keys]
    assert 0.07 < sum(first) / len(keys) < 0.13


def test_canary_mode_routes_by_hash() -> None:
    student, big = FakeClient("student"), FakeClient("big")
    routed = route(make_router(Mode.CANARY, student, big, share=1.0))
    assert routed.info.served_by == "student"
    routed = route(make_router(Mode.CANARY, student, big, share=0.0))
    assert routed.info.served_by == "big"


def test_agreement_is_none_when_big_answer_is_unusable() -> None:
    assert agreement(JOB, GOOD_REPLY, "not json") is None
    assert agreement(JOB, GOOD_REPLY, GOOD_REPLY) == 1.0
