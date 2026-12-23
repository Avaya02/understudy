import pytest

from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.mining import (
    choose_labels,
    eval_set,
    failed_field_counts,
    failure_text,
    fallback_name,
    make_slug,
    mine_failures,
    name_cluster,
    parse_cluster_name,
)
from understudy.models.base import ModelError, ModelResponse
from understudy.schemas import CheckedTrace, CheckResult, Trace

INVOICES = generate_invoices(6, seed=4)


def rejected(invoice_index: int, field: str) -> CheckedTrace:
    invoice = INVOICES[invoice_index]
    trace = Trace(
        model="student",
        input=invoice.text,
        output="{}",
        latency_ms=1,
        input_tokens=1,
        output_tokens=1,
        cost_usd=0.0,
        metadata={"invoice_id": invoice.id},
    )
    checks = [
        CheckResult(field=field, passed=False, reason=f"{field} is wrong"),
        CheckResult(field="cgst", passed=True),
    ]
    return CheckedTrace(trace=trace, checks=checks, passed=False)


class FakeEmbedder:
    """Puts invoice_number failures at one point and date failures at another."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        for index, text in enumerate(texts):
            wobble = index * 0.01
            if "invoice_number" in text:
                vectors.append([1.0, wobble, 0.0])
            else:
                vectors.append([0.0, wobble, 1.0])
        return vectors


class FakeNamer:
    def __init__(self, reply: str = '{"name": "Number prefix kept", "description": "Bad."}'):
        self.name = "namer"
        self.reply = reply

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        return ModelResponse(self.reply, 10, 10, 1, 0.001)


class BrokenNamer:
    name = "broken"

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        raise ModelError("namer is down")


def test_failure_text_holds_the_reasons_and_the_invoice_start() -> None:
    text = failure_text(JOB, rejected(0, "invoice_number"))
    assert "invoice_number: the reply could not be read. invoice_number is wrong" in text
    assert "cgst" not in text.split("Invoice:")[0]
    assert INVOICES[0].text[:50] in text


def test_failure_text_shows_the_value_the_model_gave() -> None:
    checked = rejected(0, "invoice_number")
    answer = INVOICES[0].answer.model_copy(update={"invoice_number": "#GST-1"})
    trace = checked.trace.model_copy(update={"output": answer.model_dump_json()})
    text = failure_text(JOB, checked.model_copy(update={"trace": trace}))
    assert 'invoice_number = "#GST-1": invoice_number is wrong' in text


def test_two_clear_groups_get_two_labels() -> None:
    vectors = [[1.0, 0.0], [0.99, 0.01], [0.98, 0.02], [0.0, 1.0], [0.01, 0.99], [0.02, 0.98]]
    labels = choose_labels(vectors, max_clusters=4)
    assert labels[0] == labels[1] == labels[2]
    assert labels[3] == labels[4] == labels[5]
    assert labels[0] != labels[3]


def test_too_few_failures_make_one_cluster() -> None:
    assert choose_labels([[1.0, 0.0], [0.0, 1.0]], max_clusters=8) == [0, 0]


def test_failed_field_counts_most_common_first() -> None:
    members = [rejected(0, "invoice_date"), rejected(1, "igst"), rejected(2, "igst")]
    assert failed_field_counts(members) == {"igst": 2, "invoice_date": 1}


def test_namer_reply_is_parsed_and_costed() -> None:
    cluster_name, cost = name_cluster(JOB, FakeNamer(), [rejected(0, "invoice_number")])
    assert cluster_name.name == "Number prefix kept"
    assert cost == 0.001


def test_namer_reply_without_json_raises() -> None:
    with pytest.raises(ModelError, match="no JSON"):
        name_cluster(JOB, FakeNamer("no json here"), [rejected(0, "invoice_date")])


def test_fallback_name_comes_from_the_top_field() -> None:
    members = [rejected(0, "invoice_date"), rejected(1, "invoice_date"), rejected(2, "igst")]
    assert fallback_name(members).name == "invoice_date failures"


def test_broken_namer_is_reported_and_clusters_keep_a_fallback_name() -> None:
    failures = [rejected(0, "invoice_date")]
    result = mine_failures(JOB, failures, FakeEmbedder(), BrokenNamer(), 4, {})
    assert result.clusters[0].cluster.name == "invoice_date failures"
    assert result.naming_errors == ["namer is down"]


def test_parse_cluster_name_rejects_a_reply_without_a_name() -> None:
    with pytest.raises(ModelError, match="not a name"):
        parse_cluster_name('{"description": "only this"}')


def test_slug_is_ranked_and_file_safe() -> None:
    assert make_slug(1, "Invoice # kept, in L12!") == "01-invoice-kept-in-l12"


def test_eval_set_keeps_each_invoice_once_and_skips_unknown_ones() -> None:
    members = [rejected(0, "igst"), rejected(0, "igst"), rejected(1, "igst")]
    invoices = eval_set(members, {INVOICES[0].id: INVOICES[0]})
    assert invoices == [INVOICES[0]]


def test_mine_failures_finds_the_two_groups_and_their_eval_sets() -> None:
    failures = [rejected(0, "invoice_number"), rejected(1, "invoice_number")]
    failures += [rejected(2, "invoice_number"), rejected(3, "invoice_date")]
    failures += [rejected(4, "invoice_date")]
    invoices_by_id = {invoice.id: invoice for invoice in INVOICES}
    result = mine_failures(JOB, failures, FakeEmbedder(), FakeNamer(), 4, invoices_by_id)
    clusters = [mined.cluster for mined in result.clusters]
    assert [cluster.answers for cluster in clusters] == [3, 2]
    assert clusters[0].failed_fields == {"invoice_number": 3}
    assert clusters[1].failed_fields == {"invoice_date": 2}
    assert clusters[0].slug.startswith("01-")
    assert result.clusters[1].invoices == [INVOICES[3], INVOICES[4]]
    assert sum(clusters[0].layouts.values()) == 3
    assert result.cost_usd == 0.002
    assert result.naming_errors == []


def test_split_keeps_half_of_each_cluster_for_training() -> None:
    failures = [rejected(index, "invoice_number") for index in range(5)]
    by_id = {invoice.id: invoice for invoice in INVOICES}
    result = mine_failures(JOB, failures, FakeEmbedder(), None, 2, by_id, split=True)
    kept = [invoice.id for mined in result.clusters for invoice in mined.invoices]
    for mined in result.clusters:
        assert len(mined.invoices) == (mined.cluster.answers + 1) // 2
    assert len(kept) == len(set(kept))
