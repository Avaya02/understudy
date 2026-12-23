from pathlib import Path

import pytest

from understudy.config import Config, load_config
from understudy.eval_sets import (
    EvalSetError,
    eval_set_names,
    exam_invoices,
    freeze_exam,
    frozen_exam_names,
    load_eval_set,
    reserved_texts,
    training_invoices,
)
from understudy.jobs.gst_invoice.generator import generate_invoices
from understudy.jobs.gst_invoice.layouts import LAYOUTS
from understudy.paths import evals_dir, invoices_path
from understudy.traces import write_jsonl

REPO_CONFIG = load_config(Path(__file__).parent.parent / "understudy.toml")
INVOICES = generate_invoices(3 * len(LAYOUTS), seed=6)


@pytest.fixture
def config(tmp_path: Path) -> Config:
    """The real settings, with data/ in a temporary folder and three exam invoices."""
    pipeline = REPO_CONFIG.pipeline.model_copy(
        update={"data_dir": tmp_path, "heldout_layouts": ["L01", "L02", "L03"], "eval_count": 3}
    )
    config = REPO_CONFIG.model_copy(update={"pipeline": pipeline})
    write_jsonl(invoices_path(config), INVOICES)
    return config


def test_exam_takes_the_same_number_from_each_layout() -> None:
    exam = exam_invoices(INVOICES, ["L10", "L13"], count=4)
    assert [invoice.layout_id for invoice in exam] == ["L10", "L10", "L13", "L13"]


def test_freeze_saves_todays_exam_as_an_eval_set(config: Config) -> None:
    exam = freeze_exam(config, "exam-v1")
    assert len(exam) == 3
    assert frozen_exam_names(config) == ["frozen/exam-v1"]
    assert load_eval_set(config, "frozen/exam-v1") == exam


def test_a_frozen_exam_cannot_be_replaced(config: Config) -> None:
    freeze_exam(config, "exam-v1")
    with pytest.raises(EvalSetError, match="never changed"):
        freeze_exam(config, "exam-v1")


def test_sets_are_named_by_folder_and_only_frozen_ones_are_exams(config: Config) -> None:
    write_jsonl(evals_dir(config) / "student" / "01-hash.jsonl", INVOICES[:1])
    freeze_exam(config, "exam-v1")
    assert eval_set_names(config) == ["frozen/exam-v1", "student/01-hash"]
    assert frozen_exam_names(config) == ["frozen/exam-v1"]


def test_unknown_set_lists_the_known_ones(config: Config) -> None:
    freeze_exam(config, "exam-v1")
    with pytest.raises(EvalSetError, match="frozen/exam-v1"):
        load_eval_set(config, "missing")


def test_training_skips_heldout_layouts_and_eval_set_invoices(config: Config) -> None:
    write_jsonl(evals_dir(config) / "student" / "01-hash.jsonl", [INVOICES[11]])
    allowed = training_invoices(INVOICES, ["L13"], reserved_texts(config))
    assert INVOICES[11] not in allowed
    assert "L13" not in {invoice.layout_id for invoice in allowed}
    assert len(allowed) == len(INVOICES) - 3 - 1
