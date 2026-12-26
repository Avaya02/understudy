import json
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from understudy.config import Config, DemoSettings, ModelSettings, PipelineSettings
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelError, ModelResponse
from understudy.report import build_report, save_report
from understudy.router.app import create_app
from understudy.router.demo import SAMPLES_FILE, build_samples
from understudy.router.modes import Router
from understudy.router.replay import save_stats
from understudy.router.schemas import Mode, RouterStats
from understudy.scan import SCAN_FILE, ScanReport
from understudy.schemas import ModelScore, Trace
from understudy.traces import write_jsonl

INVOICE = generate_invoices(1, seed=4)[0]
GOOD_REPLY = INVOICE.answer.model_dump_json()


class FakeClient:
    def __init__(self, name: str, fail: bool = False) -> None:
        self.name = name
        self.fail = fail
        self.calls = 0

    async def acomplete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        self.calls += 1
        if self.fail:
            raise ModelError(f"{self.name} is down")
        return ModelResponse(GOOD_REPLY, 100, 50, 10, 0.0)

    async def astream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        self.calls += 1
        yield GOOD_REPLY[:20]
        if self.fail:
            raise ModelError(f"{self.name} is down at http://internal")
        yield GOOD_REPLY[20:]


def make_config(tmp_path: Path, tries_per_minute: int = 10) -> Config:
    local = ModelSettings(provider="openai_compat", model_id="m", base_url="http://x/v1")
    return Config(
        models={"student": local, "gemini": local},
        pipeline=PipelineSettings(data_dir=tmp_path / "data", runs_dir=tmp_path / "runs"),
        demo=DemoSettings(tries_per_minute=tries_per_minute),
    )


def make_client(config: Config, student: FakeClient, mode: Mode | None = Mode.FULL) -> TestClient:
    router = None
    if mode is not None:
        router = Router(JOB, student, FakeClient("gemini"), mode, 0.1)
    return TestClient(create_app(config, student, router))


def chat_body() -> dict:
    return {
        "model": "anything",
        "messages": [
            {"role": "system", "content": "Extract."},
            {"role": "user", "content": JOB.user_prompt(INVOICE.text)},
        ],
    }


def test_demo_only_refuses_chat_completions(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student"), mode=None)
    assert client.post("/v1/chat/completions", json=chat_body()).status_code == 503
    assert client.get("/health").json() == {"status": "ok", "mode": "demo-only"}


def test_try_pasted_text_runs_only_the_student(tmp_path: Path) -> None:
    student = FakeClient("student")
    client = make_client(make_config(tmp_path), student, mode=None)
    response = client.post("/api/try", json={"text": INVOICE.text})
    assert response.status_code == 200
    body = response.json()
    assert body["student"]["passed"] is True
    assert body["comparisons"] == []
    assert body["answer"] is None
    assert student.calls == 1


def test_try_sample_scores_fields_and_reuses_the_answer(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    samples = build_samples(JOB, [INVOICE], tmp_path / "data" / "traces", {})
    write_jsonl(tmp_path / "runs" / "demo" / SAMPLES_FILE, samples)
    student = FakeClient("student")
    client = make_client(config, student, mode=None)
    assert client.get("/api/samples").json()[0]["id"] == INVOICE.id
    first = client.post("/api/try", json={"sample_id": INVOICE.id}).json()
    second = client.post("/api/try", json={"sample_id": INVOICE.id}).json()
    assert all(field["correct"] for field in first["student"]["fields"])
    assert (first["student"]["cached"], second["student"]["cached"]) == (False, True)
    assert student.calls == 1


def test_try_unknown_sample_and_empty_text(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student"), mode=None)
    assert client.post("/api/try", json={"sample_id": "nope"}).status_code == 404
    assert client.post("/api/try", json={"text": "   "}).status_code == 422


def test_try_is_rate_limited(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path, tries_per_minute=2), FakeClient("student"))
    codes = [client.post("/api/try", json={"text": INVOICE.text}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_try_reports_a_down_student(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student", fail=True), mode=None)
    assert client.post("/api/try", json={"text": INVOICE.text}).status_code == 503


def read_lines(response: httpx.Response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines()]


def test_live_try_sends_the_answer_as_written_then_checked(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student"), mode=None)
    lines = read_lines(client.post("/api/try/stream", json={"text": INVOICE.text}))
    assert "".join(line["text"] for line in lines[:-1]) == GOOD_REPLY
    result = lines[-1]["result"]
    assert result["student"]["passed"] is True
    assert result["student"]["cached"] is False
    assert result["answer"] is None


def test_live_try_ends_with_a_safe_message_when_the_student_dies(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student", fail=True), mode=None)
    lines = read_lines(client.post("/api/try/stream", json={"text": INVOICE.text}))
    assert list(lines[-1]) == ["error"]
    assert "internal" not in lines[-1]["error"]


def test_live_try_is_rate_limited_and_checks_its_input(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path, tries_per_minute=1), FakeClient("student"))
    assert client.post("/api/try/stream", json={"text": "  "}).status_code == 422
    codes = []
    for _ in range(2):
        codes.append(client.post("/api/try/stream", json={"text": INVOICE.text}).status_code)
    assert codes == [200, 429]


def test_scan_is_404_until_it_exists(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student"), mode=None)
    assert client.get("/api/scan").status_code == 404
    path = tmp_path / "runs" / SCAN_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    report = ScanReport(calls=0, cost_usd=0, estimated_costs=0, steps=[])
    path.write_text(report.model_dump_json(), encoding="utf-8")
    assert client.get("/api/scan").json()["steps"] == []


def test_report_and_stats_are_404_until_they_exist(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    client = make_client(config, FakeClient("student"))
    assert client.get("/api/report/latest").status_code == 404
    assert client.get("/api/router/stats").status_code == 404
    score = ModelScore(
        model="student",
        invoices_scored=1,
        overall_accuracy=1.0,
        field_accuracy={},
        mean_latency_ms=1.0,
        cost_usd=0.0,
    )
    save_report(build_report([score]), config.pipeline.runs_dir)
    stats = RouterStats(
        run_id="replay-1",
        mode=Mode.SHADOW,
        requests=1,
        errors=0,
        student_served_rate=0.0,
        fallback_rate=0.0,
        mean_latency_ms=1.0,
        total_cost_usd=0.0,
    )
    save_stats(stats, config.pipeline.runs_dir / "router" / "replays")
    report = client.get("/api/report/latest").json()
    assert report["report"]["scores"][0]["model"] == "student"
    assert "student" in report["labels"]
    assert client.get("/api/router/stats").json()["run_id"] == "replay-1"


def test_a_saved_answer_is_shown_first_and_a_live_run_replaces_it(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    trace = Trace(
        model="student",
        input=INVOICE.text,
        output=GOOD_REPLY,
        latency_ms=3400,
        input_tokens=1,
        output_tokens=1,
        cost_usd=0,
        metadata={"invoice_id": INVOICE.id},
    )
    traces_dir = tmp_path / "data" / "traces"
    write_jsonl(traces_dir / "student.jsonl", [trace])
    samples = build_samples(JOB, [INVOICE], traces_dir, {"student": "Student"})
    write_jsonl(tmp_path / "runs" / "demo" / SAMPLES_FILE, samples)
    student = FakeClient("student")
    client = make_client(config, student, mode=None)
    saved = client.post("/api/try", json={"sample_id": INVOICE.id}).json()
    assert (saved["student"]["cached"], saved["student"]["latency_ms"]) == (True, 3400)
    assert saved["comparisons"] == []
    assert student.calls == 0
    live = client.post("/api/try", json={"sample_id": INVOICE.id, "live": True}).json()
    assert live["student"]["cached"] is False
    assert student.calls == 1


def test_console_is_404_until_exported(tmp_path: Path) -> None:
    client = make_client(make_config(tmp_path), FakeClient("student"), mode=None)
    assert client.get("/api/console").status_code == 404
