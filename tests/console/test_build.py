from pathlib import Path

from understudy.config import Config, ModelSettings
from understudy.console.build import build_console, load_console, save_console
from understudy.evaluate import check_traces
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.paths import checked_path, evals_dir, invoices_path
from understudy.schemas import FailureCluster, MiningReport, Trace
from understudy.traces import write_jsonl

INVOICE = generate_invoices(1, seed=3)[0]


def make_config(tmp_path: Path) -> Config:
    student = ModelSettings(provider="openai_compat", model_id="s", label="Student")
    config = Config(models={"student": student})
    config.pipeline.data_dir = tmp_path / "data"
    config.pipeline.runs_dir = tmp_path / "runs"
    return config


def test_an_empty_project_still_builds(tmp_path: Path) -> None:
    data = build_console(make_config(tmp_path))
    assert data.models == [] and data.runs == [] and data.failures == []
    assert data.replay is None


def test_a_failure_shows_what_was_said_and_what_was_right(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    wrong = INVOICE.answer.model_copy(update={"invoice_number": "#WRONG"})
    trace = Trace(
        model="student",
        input=INVOICE.text,
        output=wrong.model_dump_json(),
        latency_ms=1,
        input_tokens=1,
        output_tokens=1,
        cost_usd=0,
        metadata={"invoice_id": INVOICE.id},
    )
    checked, _ = check_traces(JOB, [trace], {})
    write_jsonl(invoices_path(config), [INVOICE])
    write_jsonl(checked_path(config, "student"), checked)
    cluster = FailureCluster(
        slug="01-hash",
        name="Hash kept",
        description="",
        answers=1,
        failed_fields={"invoice_number": 1},
        layouts={},
        invoice_ids=[INVOICE.id],
    )
    folder = evals_dir(config) / "student"
    folder.mkdir(parents=True)
    report = MiningReport(model="student", checked=1, rejected=1, clusters=[cluster])
    (folder / "clusters.json").write_text(report.model_dump_json())
    group = build_console(config).failures[0]
    failed = group.examples[0].fields[0]
    assert group.set_name == "student/01-hash"
    assert (failed.value, failed.expected) == ("#WRONG", INVOICE.answer.invoice_number)


def test_snapshot_saves_and_loads(tmp_path: Path) -> None:
    assert load_console(tmp_path) is None
    data = build_console(make_config(tmp_path))
    save_console(data, tmp_path)
    assert load_console(tmp_path) == data
