import tomllib
from pathlib import Path

from understudy.config import Config
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelResponse
from understudy.report import load_latest_report
from understudy.router.demo import (
    RateLimiter,
    build_samples,
    known_failures,
    load_samples,
    make_answer,
    server_settings,
    write_snapshot,
)
from understudy.scan import SCAN_FILE
from understudy.schemas import Report, Trace
from understudy.traces import append_jsonl

INVOICE = generate_invoices(1, seed=5)[0]
GOOD_REPLY = INVOICE.answer.model_dump_json()
WRONG_REPLY = INVOICE.answer.model_copy(update={"invoice_number": "X-1"}).model_dump_json()


def response(text: str) -> ModelResponse:
    return ModelResponse(text, 10, 5, 20, 0.0)


def test_answer_card_marks_checker_and_correctness() -> None:
    card = make_answer(
        JOB, "Student", "student", response(WRONG_REPLY), INVOICE.text, INVOICE.answer, False
    )
    by_field = {field.field: field for field in card.fields}
    assert card.passed is False
    assert by_field["invoice_number"].checker_passed is False
    assert by_field["invoice_number"].correct is False
    assert by_field["seller_gstin"].correct is True


def test_answer_card_without_a_key_leaves_correctness_unknown() -> None:
    card = make_answer(JOB, "Student", "student", response(GOOD_REPLY), INVOICE.text, None, False)
    assert card.passed is True
    assert all(field.correct is None for field in card.fields)


def test_unparseable_answer_fails_every_field() -> None:
    card = make_answer(
        JOB, "Student", "student", response("not json"), INVOICE.text, INVOICE.answer, False
    )
    assert card.extraction is None
    assert not any(field.checker_passed for field in card.fields)


def test_samples_carry_saved_answers_from_traces(tmp_path: Path) -> None:
    trace = Trace(
        model="qwen-2b",
        input=INVOICE.text,
        output=WRONG_REPLY,
        latency_ms=900,
        input_tokens=10,
        output_tokens=5,
        cost_usd=0.0,
        metadata={"invoice_id": INVOICE.id},
    )
    append_jsonl(tmp_path / "qwen-2b.jsonl", trace)
    models = {"qwen-2b": "Base", "gemini": "Big"}
    sample = build_samples(JOB, [INVOICE], tmp_path, models)[0]
    assert [answer.model for answer in sample.saved_answers] == ["qwen-2b"]
    assert sample.saved_answers[0].cached is True
    assert sample.saved_answers[0].latency_ms == 900


def test_rate_limiter_allows_up_to_the_limit_per_window() -> None:
    limiter = RateLimiter(limit=2, window_seconds=60)
    assert limiter.allow("a", now=0)
    assert limiter.allow("a", now=1)
    assert not limiter.allow("a", now=2)
    assert limiter.allow("b", now=2)
    assert limiter.allow("a", now=61)


def test_snapshot_holds_samples_latest_report_and_latest_replay(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    for run_id in ["20260101-000000", "20260202-000000"]:
        (runs_dir / run_id).mkdir(parents=True)
        (runs_dir / run_id / "report.json").write_text(
            Report(run_id=run_id, scores=[], total_cost_usd=0).model_dump_json()
        )
    replays = runs_dir / "router" / "replays"
    replays.mkdir(parents=True)
    (replays / "replay-1.json").write_text("{}")
    (replays / "replay-2.json").write_text("{}")
    snapshot_dir = tmp_path / "demo-data"
    (snapshot_dir / "stale").mkdir(parents=True)
    samples = build_samples(JOB, [INVOICE], tmp_path, {})
    write_snapshot(samples, runs_dir, snapshot_dir)
    assert load_latest_report(snapshot_dir).run_id == "20260202-000000"
    assert [path.name for path in (snapshot_dir / "router" / "replays").iterdir()] == [
        "replay-2.json"
    ]
    assert load_samples(snapshot_dir / "demo")[INVOICE.id].id == INVOICE.id
    assert not (snapshot_dir / "stale").exists()


def test_server_settings_point_at_the_snapshot_and_the_ollama_container() -> None:
    real = Path("understudy.toml").read_text(encoding="utf-8")
    config = Config.model_validate(tomllib.loads(server_settings(real, Path("demo-data"))))
    assert config.pipeline.runs_dir == Path("demo-data")
    assert config.get_model(config.router.student).base_url == "http://ollama:11434/v1"


def test_known_failures_are_the_answers_the_checker_rejects(tmp_path: Path) -> None:
    good, bad = generate_invoices(2, seed=6)
    replies = {good.id: good.answer, bad.id: bad.answer.model_copy(update={"igst": "1.23"})}
    for invoice in [good, bad]:
        trace = Trace(
            model="student",
            input=invoice.text,
            output=replies[invoice.id].model_dump_json(),
            latency_ms=1,
            input_tokens=1,
            output_tokens=1,
            cost_usd=0,
            metadata={"invoice_id": invoice.id},
        )
        append_jsonl(tmp_path / "student.jsonl", trace)
    assert known_failures(JOB, [good, bad], tmp_path, "student") == [bad]


def test_the_scan_is_published_only_when_asked(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    (runs_dir / SCAN_FILE).write_text("{}", encoding="utf-8")
    write_snapshot([], runs_dir, tmp_path / "public")
    assert not (tmp_path / "public" / SCAN_FILE).exists()
    write_snapshot([], runs_dir, tmp_path / "public", with_scan=True)
    assert (tmp_path / "public" / SCAN_FILE).exists()
