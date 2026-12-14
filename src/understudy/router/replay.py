"""Replay invoices through a running router and sum up what it did."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import httpx

from understudy.evaluate import parse_or_none, score_fields
from understudy.models.prompts import build_system_prompt, build_user_prompt
from understudy.router.schemas import ChatCompletion, RouterStats, RoutingInfo
from understudy.schemas import Invoice

REPLAY_TIMEOUT_SECONDS = 300.0


class ReplayError(Exception):
    """Raised when a replay produced nothing to summarize."""


@dataclass(frozen=True)
class Outcome:
    """One replayed request: what the router did, and whether the served answer was right."""

    info: RoutingInfo
    served_correct: bool


def send_one(http_client: httpx.Client, url: str, run_id: str, invoice: Invoice) -> Outcome:
    """Send one invoice to the router as an OpenAI chat request and score the answer it served."""
    payload = {
        "model": "understudy",
        "messages": [
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": build_user_prompt(invoice.text)},
        ],
    }
    response = http_client.post(url, json=payload, headers={"x-understudy-run": run_id})
    response.raise_for_status()
    completion = ChatCompletion.model_validate(response.json())
    served = parse_or_none(completion.choices[0].message.content)
    scores = score_fields(served, invoice.answer)
    return Outcome(info=completion.understudy, served_correct=all(scores.values()))


def replay(
    invoices: list[Invoice],
    router_url: str,
    run_id: str,
    workers: int,
    on_progress: Callable[[], None] | None = None,
) -> tuple[list[Outcome], int]:
    """Send every invoice through the router. Returns the outcomes and the count of errors."""
    url = f"{router_url.rstrip('/')}/v1/chat/completions"
    outcomes = []
    errors = 0
    with httpx.Client(timeout=REPLAY_TIMEOUT_SECONDS) as http_client:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(send_one, http_client, url, run_id, invoice) for invoice in invoices
            ]
            for future in as_completed(futures):
                try:
                    outcomes.append(future.result())
                except httpx.HTTPError:
                    errors += 1
                if on_progress:
                    on_progress()
    return outcomes, errors


def share(count: float, total: int) -> float | None:
    """count / total, or None when there is nothing to divide by."""
    return count / total if total else None


def summarize(run_id: str, outcomes: list[Outcome], errors: int) -> RouterStats:
    """Totals for one replay: who served, how often the student failed, how often they agreed."""
    if not outcomes:
        raise ReplayError("No request got an answer. Is the router running? Try: understudy serve")
    infos = [outcome.info for outcome in outcomes]
    count = len(infos)
    student_tried = [info for info in infos if info.student_passed is not None]
    compared = [info.agreement for info in infos if info.agreement is not None]
    rejected = sum(1 for info in student_tried if not info.student_passed)
    fallback_rate = share(rejected, len(student_tried))
    fully_agreed = sum(1 for value in compared if value == 1.0)
    return RouterStats(
        run_id=run_id,
        mode=infos[0].mode,
        requests=count + errors,
        errors=errors,
        student_served_rate=sum(1 for info in infos if info.served_by == "student") / count,
        fallback_rate=0.0 if fallback_rate is None else fallback_rate,
        agreement_rate=share(fully_agreed, len(compared)),
        field_agreement=share(sum(compared), len(compared)),
        served_correct_rate=sum(outcome.served_correct for outcome in outcomes) / count,
        mean_latency_ms=sum(info.latency_ms for info in infos) / count,
        total_cost_usd=sum(info.cost_usd for info in infos),
    )


def save_stats(stats: RouterStats, replays_dir: Path) -> Path:
    """Write runs/router/replays/<run_id>.json and return its path."""
    path = replays_dir / f"{stats.run_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(stats.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_latest_stats(replays_dir: Path) -> RouterStats | None:
    """The newest replay summary, or None when no replay has run."""
    paths = sorted(replays_dir.glob("*.json"))
    if not paths:
        return None
    return RouterStats.model_validate_json(paths[-1].read_text(encoding="utf-8"))
