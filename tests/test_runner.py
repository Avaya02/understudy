from pathlib import Path

from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.jobs.gst_invoice.schema import Invoice
from understudy.models.base import ModelError, ModelResponse
from understudy.runner import run_model
from understudy.schemas import Trace
from understudy.traces import read_jsonl


class AnswerKeyClient:
    """A fake model that replies with the true answer, and can fail on chosen invoices."""

    name = "fake"

    def __init__(self, invoices: list[Invoice], fail_ids: set[str] | None = None) -> None:
        self.answers = {invoice.text: invoice for invoice in invoices}
        self.fail_ids = fail_ids or set()
        self.calls = 0

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        self.calls += 1
        invoice = self.answers[user_prompt.split("\n\n", 1)[1]]
        if invoice.id in self.fail_ids:
            raise ModelError("server down")
        return ModelResponse(
            text=invoice.answer.model_dump_json(),
            input_tokens=100,
            output_tokens=50,
            latency_ms=5,
            cost_usd=0.001,
        )


def test_runs_every_invoice_in_order_and_saves_traces(tmp_path: Path) -> None:
    invoices = generate_invoices(6, seed=1)
    path = tmp_path / "traces.jsonl"

    traces, summary = run_model(
        JOB, AnswerKeyClient(invoices), "fake-id", invoices, path, workers=3
    )

    assert [trace.metadata["invoice_id"] for trace in traces] == [i.id for i in invoices]
    assert summary.new_calls == 6
    assert summary.cost_usd == 0.006
    assert len(read_jsonl(path, Trace)) == 6


def test_second_run_uses_the_cache(tmp_path: Path) -> None:
    invoices = generate_invoices(4, seed=1)
    path = tmp_path / "traces.jsonl"
    run_model(JOB, AnswerKeyClient(invoices), "fake-id", invoices, path)

    client = AnswerKeyClient(invoices)
    _, summary = run_model(JOB, client, "fake-id", invoices, path)

    assert client.calls == 0
    assert summary.cached == 4
    assert summary.cost_usd == 0.0


def test_failed_calls_are_counted_and_not_cached(tmp_path: Path) -> None:
    invoices = generate_invoices(3, seed=1)
    path = tmp_path / "traces.jsonl"
    client = AnswerKeyClient(invoices, fail_ids={invoices[1].id})

    traces, summary = run_model(JOB, client, "fake-id", invoices, path)

    assert summary.errors == 1
    assert traces[1].output == ""
    assert "server down" in traces[1].metadata["error"]
    assert len(read_jsonl(path, Trace)) == 2


def test_a_cached_answer_takes_the_id_it_is_asked_for(tmp_path: Path) -> None:
    [invoice] = generate_invoices(1, seed=1)
    path = tmp_path / "traces.jsonl"
    client = AnswerKeyClient([invoice])
    run_model(JOB, client, "fake-id", [invoice], path)
    [trace], _ = run_model(
        JOB, client, "fake-id", [invoice.model_copy(update={"id": "real-1"})], path
    )
    assert (client.calls, trace.metadata["invoice_id"]) == (1, "real-1")
