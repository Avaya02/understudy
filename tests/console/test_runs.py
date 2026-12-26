from understudy.agent.graph import PayablesAgent, build_graph, run_agent
from understudy.agent.tracing import TRACER_NAME, TracedClient, start_tracing
from understudy.console.runs import latest_runs
from understudy.ingest import SpanRecord
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.models.base import ModelResponse
from understudy.traces import read_jsonl

INVOICE = generate_invoices(1, seed=3)[0]


class AnswerKeyClient:
    name = "student"

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        return ModelResponse(INVOICE.answer.model_dump_json(), 10, 20, 5, 0.0)


def test_a_traced_run_can_be_rebuilt(tmp_path) -> None:
    path = tmp_path / "spans.jsonl"
    provider = start_tracing(path)
    tracer = provider.get_tracer(TRACER_NAME)
    client = TracedClient(AnswerKeyClient(), tracer, "understudy-student", "openai")
    graph = build_graph(PayablesAgent(client, approval_limit=10**9, tracer=tracer))
    for invoice_id in ["a", "b"]:
        run_agent(graph, INVOICE.text, invoice_id, tracer)
    provider.shutdown()

    runs = latest_runs(JOB, read_jsonl(path, SpanRecord), limit=5)

    # The second run repeats the invoice, so the agent sends it to a person as a duplicate.
    assert [(run.invoice_id, run.decision) for run in runs] == [
        ("b", "needs_review"),
        ("a", "approved"),
    ]
    assert "already paid" in runs[0].problems[0]
    names = [step.name for step in runs[1].steps]
    chat = "chat understudy-student"
    assert names == ["extract", chat, "validate", "categorize", chat, "approve"]
    assert [step.is_model_call for step in runs[1].steps].count(True) == 2
    assert (runs[1].input_tokens, runs[1].output_tokens) == (20, 40)
    assert runs[1].input_text == INVOICE.text
    assert len(latest_runs(JOB, read_jsonl(path, SpanRecord), limit=1)) == 1
