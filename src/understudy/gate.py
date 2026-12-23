"""The eval gate: may a newly trained student replace the current one?"""

from dataclasses import dataclass

from understudy.schemas import GateLine, GateVerdict, GoLiveVerdict, ModelScore


@dataclass(frozen=True)
class ScorePair:
    """Both students' scores on the same invoices."""

    set_name: str
    current: ModelScore
    candidate: ModelScore


def is_better(candidate: float, current: float) -> bool:
    """Strictly better, except that two perfect scores also count: there is nothing left to win."""
    return candidate > current or candidate == current == 1.0


def compare(pair: ScorePair) -> GateLine:
    """Compare the share of invoices each student got fully right on one set."""
    current = pair.current.fully_correct_rate
    candidate = pair.candidate.fully_correct_rate
    return GateLine(
        set_name=pair.set_name,
        invoices=pair.candidate.invoices_scored,
        current=current,
        candidate=candidate,
        passed=is_better(candidate, current),
    )


def gate_verdict(pairs: list[ScorePair], go_live: GoLiveVerdict) -> GateVerdict:
    """The candidate must win on every set, and clear the go-live bar."""
    lines = [compare(pair) for pair in pairs]
    return GateVerdict(
        current=pairs[0].current.model,
        candidate=pairs[0].candidate.model,
        lines=lines,
        go_live=go_live,
        passed=go_live.passed and all(line.passed for line in lines),
    )
