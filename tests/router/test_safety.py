import asyncio
from pathlib import Path

from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelResponse
from understudy.router.modes import Router
from understudy.router.safety import Alert, AlertKind, SafetySwitch, load_switch
from understudy.router.schemas import Mode
from understudy.traces import read_jsonl

INVOICE = generate_invoices(1, seed=6)[0]
GOOD = INVOICE.answer.model_dump_json()


class FakeClient:
    def __init__(self, name: str, reply: str) -> None:
        self.name = name
        self.reply = reply
        self.calls = 0

    async def acomplete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        self.calls += 1
        return ModelResponse(self.reply, 1, 1, 1, 0.0)


def make_switch(tmp_path: Path) -> SafetySwitch:
    return load_switch("student-v3", minimum=0.75, window=4, path=tmp_path / "alerts.jsonl")


def test_stays_on_while_enough_answers_pass(tmp_path: Path) -> None:
    switch = make_switch(tmp_path)
    for passed in [False, True, True, True, False, True, True, True]:
        switch.record(passed)
    assert not switch.tripped


def test_waits_for_a_full_window(tmp_path: Path) -> None:
    switch = make_switch(tmp_path)
    for _ in range(3):
        switch.record(False)
    assert not switch.tripped


def test_trips_and_writes_one_alert(tmp_path: Path) -> None:
    switch = make_switch(tmp_path)
    for passed in [True, True, False, False, False, False]:
        switch.record(passed)
    assert switch.tripped
    alerts = read_jsonl(switch.path, Alert)
    assert [alert.kind for alert in alerts] == [AlertKind.TRIPPED]
    assert alerts[0].pass_rate == 0.5


def test_a_restart_does_not_clear_it_but_a_person_can(tmp_path: Path) -> None:
    switch = make_switch(tmp_path)
    for _ in range(4):
        switch.record(False)
    restarted = make_switch(tmp_path)
    assert restarted.tripped
    restarted.clear()
    assert not make_switch(tmp_path).tripped


def test_a_new_student_starts_with_a_clean_record(tmp_path: Path) -> None:
    switch = make_switch(tmp_path)
    for _ in range(4):
        switch.record(False)
    assert not load_switch("student-v4", 0.75, 4, switch.path).tripped


def test_router_sends_everything_to_the_big_model_once_tripped(tmp_path: Path) -> None:
    student, big = FakeClient("student-v3", "not json"), FakeClient("gemini", GOOD)
    router = Router(JOB, student, big, Mode.FULL, 0.1, make_switch(tmp_path))
    prompt = JOB.user_prompt(INVOICE.text)
    infos = [asyncio.run(router.route("system", prompt)).info for _ in range(6)]
    assert student.calls == 4
    assert big.calls == 6
    assert [info.student_paused for info in infos] == [False] * 4 + [True] * 2
    assert all(info.served_by == "big" for info in infos)
