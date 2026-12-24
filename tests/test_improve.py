import tomllib
from pathlib import Path

import pytest

from understudy.config import Config, load_config
from understudy.improve import (
    ImproveError,
    ImproveRun,
    add_candidate,
    next_student,
    promote,
    pull_request_body,
)
from understudy.schemas import FailureCluster, GateLine, GateVerdict, GoLiveCheck, GoLiveVerdict

REAL_TOML = Path("understudy.toml").read_text(encoding="utf-8")
CONFIG = load_config()
CURRENT = CONFIG.router.student


def test_next_student_counts_up() -> None:
    assert next_student("student", ["student"]) == "student-v2"
    assert next_student("student-v3", ["student-v3"]) == "student-v4"
    assert next_student("student-v9", ["student-v9"]) == "student-v10"


def test_next_student_skips_one_that_was_already_turned_away() -> None:
    assert next_student("student-v3", ["student-v3", "student-v4"]) == "student-v5"


def test_candidate_is_added_but_not_yet_live() -> None:
    config = Config.model_validate(tomllib.loads(add_candidate(REAL_TOML, CONFIG, "student-new")))
    added = config.models["student-new"]
    assert added.model_id == "understudy-student-new"
    assert added.timeout_seconds == config.models[CURRENT].timeout_seconds
    assert config.training.output_dir == Path("runs/student-new")
    assert config.router.student == CURRENT


def test_promote_changes_only_the_router() -> None:
    changed = promote(REAL_TOML, "student-new")
    before, after = REAL_TOML.splitlines(), changed.splitlines()
    assert [line for line in after if line not in before] == ['student = "student-new"']


def test_adding_the_same_student_twice_is_refused() -> None:
    with pytest.raises(ImproveError, match="already"):
        add_candidate(REAL_TOML, CONFIG, CURRENT)


def test_a_missing_setting_is_refused() -> None:
    with pytest.raises(ImproveError, match="found 0"):
        promote("[router]\n", "student-new")


def test_pull_request_body_shows_the_evidence() -> None:
    cluster = FailureCluster(
        slug="01-old-number",
        name="Old invoice number copied",
        description="",
        answers=9,
        failed_fields={"invoice_number": 9},
        layouts={"L17": 5},
        invoice_ids=["a", "b", "c", "d", "e"],
    )
    run = ImproveRun(
        current="student-v3", candidate="student-v4", traffic=40, rejected=9, clusters=[cluster]
    )
    check = GoLiveCheck(name="Checker pass rate", value=0.99, minimum=0.75, passed=True)
    line = GateLine(set_name="exam", invoices=150, current=0.9, candidate=0.95, passed=True)
    verdict = GateVerdict(
        current="student-v3",
        candidate="student-v4",
        lines=[line],
        go_live=GoLiveVerdict(model="student-v4", checks=[check], passed=True),
        passed=True,
    )
    body = pull_request_body(run, verdict)
    assert "| Old invoice number copied | 9 | 5 | 4 |" in body
    assert "| exam | 150 | 90.0% | 95.0% |" in body
    assert "Every invoice is synthetic" in body
