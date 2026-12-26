import json
from pathlib import Path

from understudy.calls import (
    call_inputs,
    input_id,
    is_real_call,
    latest_answers,
    new_calls,
    pick_for_review,
    read_logs,
)
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.job import JOB
from understudy.schemas import Trace


def make_call(text: str, output: str = "{}", **metadata: str) -> Trace:
    return Trace(
        model="big",
        input=text,
        output=output,
        latency_ms=0,
        input_tokens=0,
        output_tokens=0,
        cost_usd=0,
        metadata={"step": "trained", **metadata},
    )


def write_lines(path: Path, *lines: str) -> Path:
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_a_log_needs_only_an_input(tmp_path: Path) -> None:
    path = write_lines(tmp_path / "log.jsonl", '{"input": "INVOICE 1"}', "")
    [trace], problems = read_logs(path, JOB)
    assert (trace.input, trace.output, trace.model) == ("INVOICE 1", "", "unknown")
    assert trace.metadata == {"step": "trained"}
    assert problems == []


def test_common_differences_between_logs_are_accepted(tmp_path: Path) -> None:
    row = {
        "input": JOB.user_prompt("INVOICE 1"),
        "output": {"invoice_number": "7"},
        "metadata": {"customer": 42},
        "team": "payables",
    }
    [trace], _ = read_logs(write_lines(tmp_path / "log.jsonl", json.dumps(row)), JOB)
    assert trace.input == "INVOICE 1"
    assert json.loads(trace.output) == {"invoice_number": "7"}
    assert trace.metadata["customer"] == "42"


def test_unreadable_lines_are_named_and_skipped(tmp_path: Path) -> None:
    path = write_lines(tmp_path / "log.jsonl", "not json", '{"output": "x"}', '{"input": "ok"}')
    traces, problems = read_logs(path, JOB)
    assert len(traces) == 1
    assert problems[0].startswith("line 1, the line")
    assert problems[1].startswith("line 2, input")


def test_a_whole_agents_log_is_sorted_into_steps(tmp_path: Path) -> None:
    system = {"role": "system", "content": JOB.system_prompt()}
    invoice = {"role": "user", "content": JOB.user_prompt("INVOICE 1")}
    greeting = {"role": "user", "content": "Say hello"}
    tool = {"type": "function", "function": {"name": "pay"}}
    rows = [
        {"messages": [system, invoice], "output": {"cgst": "1"}},
        {"messages": [greeting], "output": "Hello"},
        {"messages": [greeting], "tools": [tool], "output": [{"name": "pay"}]},
    ]
    path = write_lines(tmp_path / "log.jsonl", *[json.dumps(row) for row in rows])
    [trained, plain, tooled], problems = read_logs(path, JOB)
    assert problems == []
    assert (trained.input, trained.metadata["step"]) == ("INVOICE 1", "trained")
    assert json.loads(plain.input) == [greeting]
    assert plain.metadata == {"step": "other", "tools": ""}
    assert (tooled.metadata["tools"], tooled.output) == ("pay", '[{"name": "pay"}]')


def test_a_log_may_name_its_steps(tmp_path: Path) -> None:
    row = {"step": "tag", "messages": [{"role": "user", "content": "Hi"}], "output": "Hello"}
    [trace], problems = read_logs(write_lines(tmp_path / "log.jsonl", json.dumps(row)), JOB)
    assert problems == []
    assert trace.metadata["step_name"] == "tag"


def test_the_same_call_is_only_new_once() -> None:
    first, second = make_call("a"), make_call("b")
    assert new_calls([first], [make_call("a"), second, make_call("b")]) == [second]


def test_inputs_are_unique_and_only_from_the_trained_step() -> None:
    calls = [make_call("a"), make_call("a", "{1}"), make_call("b", step="other")]
    [item] = call_inputs(calls, [])
    assert (item.id, item.layout_id, item.text) == (input_id("a"), "real", "a")


def test_a_generated_invoice_keeps_its_layout_when_it_arrives_as_a_call() -> None:
    invoice = generate_invoices(1, seed=1, layout="L11")[0]
    [item] = call_inputs([make_call(invoice.text)], [invoice])
    assert (item.id, item.layout_id) == (invoice.id, "L11")


def test_the_review_starts_from_the_newest_answer() -> None:
    calls = [make_call("a", "old"), make_call("a", "new"), make_call("a", "")]
    assert latest_answers(calls)["a"].output == "new"


def test_the_review_sample_is_stable_and_skips_what_is_taken() -> None:
    inputs = call_inputs([make_call(str(number)) for number in range(20)], [])
    picked = pick_for_review(inputs, {"3", "4"}, 5)
    assert picked == pick_for_review(list(reversed(inputs)), {"3", "4"}, 5)
    assert len(picked) == 5
    assert not {"3", "4"} & {item.text for item in picked}
    # Not simply the first ones in the log.
    assert [item.text for item in picked] != ["0", "1", "2", "5", "6"]


def test_real_calls_are_told_apart_by_id() -> None:
    assert is_real_call(make_call("a", invoice_id=input_id("a")))
    assert not is_real_call(make_call("a", invoice_id="agent-1"))
