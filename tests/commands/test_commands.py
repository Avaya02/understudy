import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from understudy.cli import app
from understudy.commands.data import add_to_existing
from understudy.config import load_config
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.schema import Invoice
from understudy.schemas import ModelScore
from understudy.traces import read_jsonl

REPO_ROOT = Path(__file__).parent.parent.parent
runner = CliRunner()


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty project folder with the real settings, so no test touches the real data/."""
    shutil.copy(REPO_ROOT / "understudy.toml", tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(*arguments: str) -> str:
    """Run one command and return what it printed; it must succeed."""
    result = runner.invoke(app, list(arguments))
    assert result.exit_code == 0, result.output
    return result.output


def test_every_command_is_listed() -> None:
    output = run("--help")
    for command in ["generate", "teach", "check", "curate", "eval", "gate", "serve", "mine"]:
        assert command in output


def test_adding_the_same_batch_twice_changes_nothing() -> None:
    batch = generate_invoices(3, seed=12, layout="L12")
    once = add_to_existing([], batch, 12, "L12")
    assert once[0].id == "L12-seed12-00000"
    assert add_to_existing(once, batch, 12, "L12") == once


def test_generate_add_keeps_the_invoices_already_there(project: Path) -> None:
    run("generate", "--count", "30")
    first = read_jsonl(project / "data" / "invoices.jsonl", Invoice)
    run("generate", "--count", "5", "--seed", "9", "--layout", "L12", "--add")
    both = read_jsonl(project / "data" / "invoices.jsonl", Invoice)
    assert both[:30] == first
    assert len(both) == 35


def test_regex_goes_from_exam_to_report_card(project: Path) -> None:
    run("generate", "--count", "30")
    run("eval", "--model", "regex")
    run("report")
    assert len(list((project / "runs").glob("*/report.json"))) == 1


def test_a_limited_eval_does_not_save_a_score(project: Path) -> None:
    run("generate", "--count", "30")
    run("eval", "--model", "regex", "--limit", "3")
    assert not (project / "runs" / "scores" / "regex.json").exists()


def test_gate_without_scores_says_what_to_run(project: Path) -> None:
    run("generate", "--count", "30")
    result = runner.invoke(app, ["gate", "--candidate", "student-v2"])
    assert result.exit_code == 1
    current = load_config().router.student
    assert f"eval --model {current}" in " ".join(result.output.split())


def test_a_score_from_an_older_exam_is_left_out(project: Path) -> None:
    run("generate", "--count", "30")
    run("eval", "--model", "regex")
    path = project / "runs" / "scores" / "regex.json"
    score = ModelScore.model_validate_json(path.read_text())
    old = score.model_copy(update={"layout_accuracy": {"L01": 1.0}})
    path.write_text(old.model_dump_json())
    result = runner.invoke(app, ["report"])
    assert result.exit_code == 1
    assert "older exam" in result.output
