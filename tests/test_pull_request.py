import subprocess
from pathlib import Path

import pytest

from understudy.pull_request import PullRequestError, open_pull_request, run


def git(folder: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return result.stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo with a local "GitHub", and a fake gh that prints what it was asked to do."""
    for variable, value in {"NAME": "Test", "EMAIL": "test@example.com"}.items():
        monkeypatch.setenv(f"GIT_AUTHOR_{variable}", value)
        monkeypatch.setenv(f"GIT_COMMITTER_{variable}", value)
    remote, folder, tools = tmp_path / "remote.git", tmp_path / "repo", tmp_path / "bin"
    git(tmp_path, "init", "--bare", "-b", "work", str(remote))
    git(tmp_path, "init", "-b", "work", str(folder))
    (folder / "settings.toml").write_text('student = "v3"\n')
    git(folder, "add", ".")
    git(folder, "commit", "-m", "first")
    git(folder, "remote", "add", "origin", str(remote))
    git(folder, "push", "origin", "work")
    tools.mkdir()
    (tools / "gh").write_text('#!/bin/sh\necho "$@"\n')
    (tools / "gh").chmod(0o755)
    monkeypatch.setenv("PATH", f"{tools}:/usr/bin:/bin")
    monkeypatch.chdir(folder)
    return folder


def test_pushes_a_branch_and_leaves_your_files_alone(repo: Path) -> None:
    (repo / "settings.toml").write_text('student = "v3"\n# not committed yet\n')
    printed = open_pull_request(
        "settings.toml", lambda text: text.replace("v3", "v4"), "improve/v4", "Promote v4", "Why"
    )
    assert "pr create --base work --head improve/v4 --title Promote v4 --body Why" in printed
    assert git(repo, "show", "origin/improve/v4:settings.toml") == 'student = "v4"\n'
    assert "# not committed yet" in (repo / "settings.toml").read_text()
    assert git(repo, "branch", "--show-current").strip() == "work"
    assert "improve/v4" not in git(repo, "branch")


def test_a_failed_command_says_why(repo: Path) -> None:
    with pytest.raises(PullRequestError, match="git checkout nowhere failed"):
        run(["git", "checkout", "nowhere"])
