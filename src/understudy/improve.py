"""The pieces of the improve loop that need no model: naming, settings edits and the write-up."""

import re
from collections.abc import Iterable

from pydantic import Field

from understudy.config import Config
from understudy.paths import Source
from understudy.schemas import FailureCluster, GateVerdict, StrictModel

NAME_PATTERN = re.compile(r"^(.*?)(?:-v(\d+))?$")


class ImproveError(Exception):
    """Raised when understudy.toml cannot be edited the way improve needs."""


class ImproveRun(StrictModel):
    """What one improve run did, saved as runs/improve/<candidate>/run.json."""

    current: str
    candidate: str
    source: Source = Source.AGENT
    traffic: int = Field(ge=0)
    rejected: int = Field(ge=0)
    clusters: list[FailureCluster]
    # Known only after training.
    gpu_minutes: float = 0.0
    gpu_cost_usd: float = 0.0
    train_examples: int = 0
    train_examples_from_traffic: int = 0


def next_student(current: str, known: Iterable[str]) -> str:
    """student-v3 -> student-v4, or the next free number if v4 was already tried."""
    match = NAME_PATTERN.match(current)
    version = int(match.group(2) or 1) + 1
    while f"{match.group(1)}-v{version}" in known:
        version += 1
    return f"{match.group(1)}-v{version}"


def add_candidate(toml_text: str, config: Config, candidate: str) -> str:
    """Return understudy.toml with the new student added after the current one."""
    if f"[models.{candidate}]" in toml_text:
        raise ImproveError(f"{candidate} is already in understudy.toml.")
    current = config.router.student
    settings = config.get_model(current)
    section = (
        f"\n# Trained by understudy improve on the failures of {current}.\n"
        f"[models.{candidate}]\n"
        f'label = "Student, trained by understudy improve"\n'
        f'provider = "{settings.provider}"\n'
        f'model_id = "understudy-{candidate}"\n'
        f'base_url = "{settings.base_url}"\n'
        f"timeout_seconds = {settings.timeout_seconds:g}\n"
    )
    pattern = re.compile(rf"^\[models\.{re.escape(current)}\]\n(?:[^\[\n].*\n)+", re.MULTILINE)
    match = pattern.search(toml_text)
    if match is None:
        raise ImproveError(f"No [models.{current}] section in understudy.toml.")
    toml_text = toml_text[: match.end()] + section + toml_text[match.end() :]
    return replace_setting(toml_text, "output_dir", f"runs/{candidate}")


def promote(toml_text: str, candidate: str) -> str:
    """Return understudy.toml with the router pointed at the new student."""
    return replace_setting(toml_text, "student", candidate)


def replace_setting(toml_text: str, key: str, value: str) -> str:
    """Change one string setting in place, so comments and order survive."""
    pattern = re.compile(rf'^{key} = "[^"]*"$', re.MULTILINE)
    changed, count = pattern.subn(f'{key} = "{value}"', toml_text)
    if count != 1:
        raise ImproveError(f'Expected one line like {key} = "..." and found {count}.')
    return changed


def pull_request_body(run: ImproveRun, verdict: GateVerdict) -> str:
    """The evidence a person needs to decide on the merge."""
    inputs = "the agent's invoices"
    origin = "- Every invoice is synthetic."
    if run.source == Source.CALLS:
        inputs = "real calls"
        origin = "- A person confirmed the answers to the real calls used as tests."
    lines = [
        f"`understudy improve` trained **{run.candidate}** on the failures of **{run.current}**, "
        "and it passed the eval gate. Merging points the router at it. Nothing changes until then.",
        "",
        "## What was failing",
        f"The checker rejected {run.rejected} of the {run.traffic} answers {run.current} gave to "
        f"{inputs}.",
        "",
        "| Failure | Rejected | Kept as tests | Left to learn from |",
        "| --- | ---: | ---: | ---: |",
    ]
    for cluster in run.clusters:
        tests = len(cluster.invoice_ids)
        lines.append(
            f"| {cluster.name} | {cluster.answers} | {tests} | {cluster.answers - tests} |"
        )
    lines += ["", "## Invoices fully right", ""]
    lines += [f"| Eval set | Invoices | {run.current} | {run.candidate} |"]
    lines += ["| --- | ---: | ---: | ---: |"]
    for line in verdict.lines:
        shares = f"{line.current:.1%} | {line.candidate:.1%}"
        lines.append(f"| {line.set_name} | {line.invoices} | {shares} |")
    lines += ["", "## Go-live bar", "", "| Check | Measured | Minimum |", "| --- | ---: | ---: |"]
    for check in verdict.go_live.checks:
        lines.append(f"| {check.name} | {check.value:.1%} | {check.minimum:.0%} |")
    lines += [
        "",
        "## How it was trained",
        f"{run.train_examples} examples, {run.train_examples_from_traffic} of them from "
        f"{inputs}. The teacher wrote every answer and only answers that passed the "
        f"checker were used. GPU time {run.gpu_minutes:.0f} minutes, about "
        f"${run.gpu_cost_usd:.2f}.",
        "",
        "## Limits",
        origin,
        "- No tested invoice was trained on, but the new eval sets hold the same invoice styles "
        "as the new training examples. Styles never trained on are tested by the held-out exam.",
        "",
        "## After merging",
        "Restart the router. The new model must already be in Ollama as "
        f"`understudy-{run.candidate}`.",
    ]
    return "\n".join(lines)
