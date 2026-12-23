import tarfile
from pathlib import Path

import pytest
import typer

from understudy.commands import improve
from understudy.config import load_config
from understudy.improve import ImproveRun


def test_collect_refuses_results_of_another_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    config = load_config().model_copy(deep=True)
    config.pipeline.runs_dir = tmp_path
    improve.save_run(
        config,
        ImproveRun(current="student", candidate="student-v2", traffic=10, rejected=10, clusters=[]),
    )
    monkeypatch.setattr(improve, "modal", lambda arguments, next_step: None)
    old_score = tmp_path / "student-v1.json"
    old_score.write_text("{}", encoding="utf-8")
    latest = improve.folder_for(config, "student-v2") / "latest"
    latest.mkdir()
    with tarfile.open(latest / "results.tar.gz", "w:gz") as archive:
        archive.add(old_score, "runs/scores/student-v1.json")
    with pytest.raises(typer.Exit):
        improve.collect_results(config, "student-v2")
    assert "no finished results for student-v2" in capsys.readouterr().out
