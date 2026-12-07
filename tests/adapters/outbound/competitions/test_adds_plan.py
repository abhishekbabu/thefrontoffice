"""What a league of weekly adds hands the planner, whatever the sport: the weeks, each pickup over the drops he gains
most over, the weekly limit, and the weeks scored jointly."""

from collections.abc import Sequence

from thefrontoffice.adapters.outbound.competitions import adds_plan
from thefrontoffice.adapters.outbound.competitions.adds_plan import Person
from thefrontoffice.application.planning import plan_moves
from thefrontoffice.domain.models import MoveBudget

WORTH = {"star": 30.0, "weak": 2.0, "spare": 1.0, "a": 10.0, "b": 9.0, "c": 4.0}
"""What each player adds in a week he is in the lineup."""

SLOTS = 2
"""Starters a week: Star and one more."""


def _value(k: int, ids: Sequence[str]) -> float:
    """A two-slot lineup: the best two of the roster, every week alike; anyone unnamed adds 5."""
    return sum(sorted((WORTH.get(pid, 5.0) for pid in ids), reverse=True)[:SLOTS])


def _inputs(pickups: Sequence[str], drops: Sequence[str] = ("weak", "spare"), limit: int = 2):
    return adds_plan.inputs(
        [8, 9],
        ["star", "weak", "spare"],
        [Person(pid, pid.upper()) for pid in pickups],
        [Person(pid, pid.title()) for pid in drops],
        _value,
        limit=limit,
        budget=[MoveBudget(kind="adds", amount=1, limit=limit)],
    )


def test_two_pickups_for_one_slot_count_once() -> None:
    """A and B each gain alone (10 and 9 over Weak's 2), but the lineup has room for one of them."""
    inputs = _inputs(["a", "b"])
    gains = {m.move_id: m.gains for m in inputs.candidates}
    assert gains["a:weak"] == [8.0, 8.0] and gains["b:spare"] == [7.0, 7.0]

    plan = plan_moves(inputs)

    assert inputs.lineups is not None
    assert inputs.lineups.expected(0, {"a:weak", "b:spare"}, "") == 30 + 10
    assert plan.best.gain == 16  # A alone, both weeks: B beside him adds nothing
    assert sum(len(step.moves) for step in plan.best.steps) == 1


def test_a_pair_that_gains_nothing_is_never_offered_and_the_best_come_first() -> None:
    inputs = _inputs(["c", "a"])

    assert [m.move_id for m in inputs.candidates] == ["a:spare", "a:weak", "c:spare", "c:weak"]


def test_no_one_drop_is_offered_past_its_share() -> None:
    pickups = [f"p{i}" for i in range(adds_plan.PER_DROP + 2)]

    inputs = _inputs(pickups, drops=("weak",))

    assert len(inputs.candidates) == adds_plan.PER_DROP


def test_the_limit_comes_back_each_week_and_never_carries_over() -> None:
    inputs = _inputs(["a"], limit=3)

    assert (inputs.allowance.kind, inputs.allowance.amount, inputs.allowance.limit, inputs.allowance.hit) == (
        "adds",
        3,
        3,
        0,
    )
    assert (inputs.renewal.per_period, inputs.renewal.rolls) == (3, False)
    assert [p.label for p in inputs.periods] == ["Week 8", "Week 9"]
    assert [p.base for p in inputs.periods] == [32.0, 32.0]


def test_with_no_weeks_or_no_adds_there_is_nothing_to_plan() -> None:
    assert _inputs(["a"], limit=0).periods == []
    assert adds_plan.nothing(2, []).candidates == []
