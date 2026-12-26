"""The whole path for someone else's calls: import, confirm an exam, teach the rest, score."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from understudy.cli import app
from understudy.commands import mining, shared
from understudy.commands.calls import readable
from understudy.config import Config, load_config
from understudy.console.build import build_console
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.schema import Invoice
from understudy.mining import MiningResult
from understudy.models.base import ModelClient, ModelResponse
from understudy.schemas import ChatExample
from understudy.traces import read_jsonl

REPO_ROOT = Path(__file__).parent.parent.parent
INVOICES = generate_invoices(20, seed=9)
ANSWERS = {invoice.text: invoice.answer for invoice in INVOICES}
REVIEWED = Path("data/evals/real/reviewed.jsonl")
FAILURES = Path("data/evals/real/failures.jsonl")
runner = CliRunner()


class FakeModel:
    """Knows every right answer. The student is made to get some of them wrong."""

    def __init__(self, name: str) -> None:
        self.name = name

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        answer = ANSWERS[JOB.input_text(user_prompt)]
        if self.name.startswith("student"):
            answer = answer.model_copy(update={"invoice_number": "NOT-THERE"})
        return ModelResponse(answer.model_dump_json(), 10, 5, 1, 0.0)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder with only the settings and someone else's log: no generator, no answer keys."""
    shutil.copy(REPO_ROOT / "understudy.toml", tmp_path)
    monkeypatch.chdir(tmp_path)

    def fake_client(config: Config, name: str) -> ModelClient:
        return FakeModel(name)

    monkeypatch.setattr(shared, "client_or_stop", fake_client)
    monkeypatch.setattr(mining, "client_or_stop", fake_client)
    rows = [{"input": text, "output": answer.model_dump_json()} for text, answer in ANSWERS.items()]
    lines = [json.dumps(row) for row in rows]
    (tmp_path / "log.jsonl").write_text("\n".join(lines), encoding="utf-8")
    return tmp_path


def run(*arguments: str, keys: str = "", exit_code: int = 0) -> str:
    """Run one command, typing keys into its prompts, and return what it printed."""
    result = runner.invoke(app, list(arguments), input=keys)
    assert result.exit_code == exit_code, result.output
    return " ".join(result.output.split())


def use_reviewed_exam(project: Path) -> None:
    path = project / "understudy.toml"
    text = path.read_text()
    path.write_text(text.replace('exam_set = ""', 'exam_set = "real/reviewed"'))


def test_calls_without_answer_keys_become_an_exam_and_training_data(project: Path) -> None:
    output = run("import", "log.jsonl")
    assert "20 new calls" in output
    assert "accepts 20 of the 20 answers" in output
    assert "0 new calls, 20 already saved" in run("import", "log.jsonl")

    assert "Choose the exam before training" in run("teach", "--source", "calls", exit_code=1)
    assert "Confirmed 5" in run("review", "--count", "5", keys="\n" * 5)
    exam = read_jsonl(REVIEWED, Invoice)
    assert all(row.answer == ANSWERS[row.text] for row in exam)

    run("teach", "--source", "calls")
    run("check")
    run("curate")
    files = ["train", "validation"]
    trained = [row for name in files for row in read_jsonl(curated(name), ChatExample)]
    assert len(trained) == 15
    trained_texts = {JOB.input_text(row.messages[1].content) for row in trained}
    assert not trained_texts & {row.text for row in exam}

    use_reviewed_exam(project)
    student = load_config().router.student
    assert "invoices fully right 0.0%" in run("eval", "--model", student)
    assert "invoices fully right 100.0%" in run("eval", "--model", "gemini")
    run("report")

    # Everything left was trained on, so it can no longer be a fair test.
    assert "No calls left to confirm" in run("review", exit_code=1)


def curated(name: str) -> Path:
    return Path("data/curated") / f"{name}.jsonl"


def test_a_bigger_exam_makes_the_old_score_out_of_date(project: Path) -> None:
    run("import", "log.jsonl")
    run("review", "--count", "2", keys="\n\n")
    use_reviewed_exam(project)
    run("eval", "--model", "gemini")
    run("report")
    run("review", "--count", "1", keys="\n")
    assert "No scores on today's exam" in run("report", exit_code=1)


def test_a_reviewer_can_fix_skip_and_stop(project: Path) -> None:
    run("import", "log.jsonl")
    keys = "1\nFIXED/001\n\n" + "s\n" + "99\nq\n"
    output = run("review", "--count", "4", keys=keys)
    assert "Confirmed 1, skipped 1" in output
    assert "Not a choice: 99" in output
    assert [row.answer.invoice_number for row in read_jsonl(REVIEWED, Invoice)] == ["FIXED/001"]


def test_an_answer_of_the_wrong_shape_is_asked_again(project: Path) -> None:
    run("import", "log.jsonl")
    keys = "2\nyesterday\n\n" + "2\n2026-12-01\n\n"
    output = run("review", "--count", "1", keys=keys)
    assert "invoice_date:" in output
    [row] = read_jsonl(REVIEWED, Invoice)
    assert str(row.answer.invoice_date) == "2026-12-01"


def test_an_input_nobody_answered_can_be_typed_in(project: Path) -> None:
    invoice = INVOICES[0]
    (project / "one.jsonl").write_text(json.dumps({"input": invoice.text}), encoding="utf-8")
    run("import", "one.jsonl")
    values = invoice.answer.model_dump(mode="json")
    keys = ""
    for number, name in enumerate(JOB.fields, start=1):
        value = values[name]
        text = "null" if value is None else value
        keys += f"{number}\n{json.dumps(value) if isinstance(value, list) else text}\n"
    run("review", keys=keys + "\n")
    [row] = read_jsonl(REVIEWED, Invoice)
    assert row.answer == invoice.answer


def test_improve_on_real_calls_waits_for_confirmed_failures(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mining, "mine_failures", lambda *arguments: MiningResult())
    monkeypatch.setattr("understudy.commands.improve.train_on_modal", stop_here)
    old_tests = Path("data/evals") / load_config().router.student / "01-old.jsonl"
    old_tests.parent.mkdir(parents=True)
    old_tests.write_text(INVOICES[0].model_dump_json() + "\n", encoding="utf-8")

    run("import", "log.jsonl")
    output = run("improve", "--source", "calls", exit_code=1)
    assert "review --failed" in output
    # At most half of the 19 open failures become tests; the rest are left to learn from.
    assert "Confirmed 9" in run("review", "--failed", "--count", "50", keys="\n" * 20)
    assert len(read_jsonl(FAILURES, Invoice)) == 9
    assert old_tests.exists()

    result = runner.invoke(app, ["improve", "--source", "calls"])
    assert str(result.exception) == "reached training"


def stop_here(*arguments: object) -> None:
    raise RuntimeError("reached training")


def test_nothing_from_real_calls_reaches_the_public_snapshot(project: Path) -> None:
    run("import", "log.jsonl")
    run("review", "--count", "3", keys="\n\n\n")
    snapshot = build_console(load_config()).model_dump_json()
    assert not any(json.dumps(text)[1:-1] in snapshot for text in ANSWERS)


def test_a_list_reads_as_one_line_per_row() -> None:
    assert readable([{"name": "Cement", "rate": "18"}, {"name": "Wire", "rate": None}]) == (
        "Cement | 18\nWire | None"
    )


def test_real_calls_cannot_be_scored_without_a_review(project: Path) -> None:
    run("import", "log.jsonl")
    output = run("eval", "--model", "gemini", "--source", "calls", exit_code=1)
    assert "no answer keys" in output


def test_scan_finds_the_step_worth_replacing_in_a_whole_agents_log(project: Path) -> None:
    rows = []
    for number in range(12):
        sort = {"role": "system", "content": "Sort the ticket."}
        write = {"role": "system", "content": "Write a [kind] reply."}
        ticket = {"role": "user", "content": f"Ticket {number}"}
        rows.append({"messages": [sort, ticket], "output": "billing"})
        rows.append(
            {"messages": [write, ticket], "output": f"Dear customer, we are sorry {number}"}
        )
    lines = [json.dumps(row) for row in rows]
    (project / "agent.jsonl").write_text("\n".join(lines), encoding="utf-8")
    assert "Next: understudy scan" in run("import", "agent.jsonl")
    output = run("scan")
    assert 'Start with "Sort the ticket."' in output
    assert "24 calls had no cost" in output
    # Rich must not read [kind] as styling.
    assert "[kind]" in output
    assert (project / "runs" / "scan.json").exists()


def test_scan_without_calls_says_what_to_run(project: Path) -> None:
    assert "No answered calls yet" in run("scan", exit_code=1)
