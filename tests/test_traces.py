from pathlib import Path

from understudy.schemas import CheckResult
from understudy.traces import append_jsonl, input_hash, read_jsonl, write_jsonl


def test_write_then_read_round_trip(tmp_path: Path) -> None:
    rows = [CheckResult(field="cgst", passed=True), CheckResult(field="igst", passed=False)]
    path = tmp_path / "nested" / "rows.jsonl"
    write_jsonl(path, rows)
    assert read_jsonl(path, CheckResult) == rows


def test_missing_file_reads_as_empty(tmp_path: Path) -> None:
    assert read_jsonl(tmp_path / "missing.jsonl", CheckResult) == []


def test_append_adds_rows(tmp_path: Path) -> None:
    path = tmp_path / "rows.jsonl"
    append_jsonl(path, CheckResult(field="a", passed=True))
    append_jsonl(path, CheckResult(field="b", passed=True))
    assert [row.field for row in read_jsonl(path, CheckResult)] == ["a", "b"]


def test_input_hash_is_stable_and_sensitive() -> None:
    first = input_hash("model", "system", "user")
    assert first == input_hash("model", "system", "user")
    assert first != input_hash("other-model", "system", "user")
    assert first != input_hash("model", "system", "user!")
