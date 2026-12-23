from understudy.gate import ScorePair, gate_verdict, is_better
from understudy.schemas import GoLiveVerdict, ModelScore

CLEARED = GoLiveVerdict(model="new", checks=[], passed=True)
NOT_CLEARED = GoLiveVerdict(model="new", checks=[], passed=False)


def make_score(model: str, fully_right: float) -> ModelScore:
    return ModelScore(
        model=model,
        invoices_scored=50,
        overall_accuracy=fully_right,
        field_accuracy={},
        mean_latency_ms=1,
        cost_usd=0.0,
        fully_correct_rate=fully_right,
    )


def make_pair(name: str, current: float, candidate: float) -> ScorePair:
    return ScorePair(name, make_score("old", current), make_score("new", candidate))


def test_better_means_strictly_better_unless_both_are_perfect() -> None:
    assert is_better(0.8, 0.7)
    assert not is_better(0.7, 0.7)
    assert not is_better(0.0, 0.0)
    assert is_better(1.0, 1.0)


def test_passes_when_every_set_improves_and_the_bar_is_cleared() -> None:
    pairs = [make_pair("exam", 0.6, 0.9), make_pair("student/01-hash", 0.0, 0.8)]
    verdict = gate_verdict(pairs, CLEARED)
    assert verdict.passed is True
    assert (verdict.current, verdict.candidate) == ("old", "new")


def test_one_set_that_got_worse_blocks_the_new_student() -> None:
    pairs = [make_pair("exam", 0.9, 0.8), make_pair("student/01-hash", 0.0, 0.8)]
    verdict = gate_verdict(pairs, CLEARED)
    assert verdict.passed is False
    assert [line.passed for line in verdict.lines] == [False, True]


def test_better_everywhere_is_not_enough_below_the_bar() -> None:
    assert gate_verdict([make_pair("exam", 0.2, 0.4)], NOT_CLEARED).passed is False
