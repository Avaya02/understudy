"""Open a pull request that changes one file, without touching the files you are working on."""

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path


class PullRequestError(Exception):
    """Raised when git or the GitHub CLI fails."""


def run(command: list[str], folder: Path | None = None) -> str:
    """Run one command and return what it printed, or raise with its error message."""
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        reason = result.stderr.strip() or result.stdout.strip()
        raise PullRequestError(f"{' '.join(command[:3])} failed: {reason}")
    return result.stdout.strip()


def open_pull_request(
    file_name: str, change: Callable[[str], str], branch: str, title: str, body: str
) -> str:
    """Apply change to the pushed version of one file, push it as a branch, and return the link."""
    base = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    run(["git", "fetch", "origin", base])
    with tempfile.TemporaryDirectory() as temporary:
        # A worktree is a second checkout of the same repo, so your own files stay as they are.
        copy = Path(temporary) / "repo"
        run(["git", "worktree", "add", "-B", branch, str(copy), f"origin/{base}"])
        try:
            path = copy / file_name
            path.write_text(change(path.read_text(encoding="utf-8")), encoding="utf-8")
            run(["git", "commit", "--all", "--message", title], copy)
            run(["git", "push", "--force-with-lease", "origin", branch], copy)
        finally:
            run(["git", "worktree", "remove", "--force", str(copy)])
            run(["git", "branch", "--delete", "--force", branch])
    command = ["gh", "pr", "create", "--base", base, "--head", branch]
    return run([*command, "--title", title, "--body", body])
