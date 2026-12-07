"""The multi-period move planner's search, on hand-built inputs: free moves, rolling, hits, money, room and boosts."""

import math
from collections.abc import Set
from dataclasses import dataclass

import pytest

from thefrontoffice.application.planning import plan_moves, span, threshold
from thefrontoffice.domain.models import (
    Boost,
    CandidateMove,
    MoveBudget,
    MovePlan,
    MoveRenewal,
    PlanInputs,
    PlanPeriod,
)

BASE = 50.0


def move(name: str, gains: list[float], *, cost: int = 0, joins: str = "", leaves: str = "") -> CandidateMove:
    """`name` in for `out-name`: one move with its own players, so moves clash only when a test says so."""
    return CandidateMove(
        move_id=name,
        title=f"{name} for out-{name}",
        add_id=name,
        add_name=name,
        drop_id=f"out-{name}",
        drop_name=f"out-{name}",
        gains=gains,
        cost=cost,
        joins=joins,
        leaves=leaves,
    )


def inputs(
    *moves: CandidateMove,
    weeks: int = 4,
    free: int = 1,
    hit: int = 4,
    boosts: list[Boost] | None = None,
    funds: int | None = None,
    renewal: MoveRenewal | None = None,
    chip: str | None = None,
    room: dict[str, int] | None = None,
) -> PlanInputs:
    allowance = MoveBudget(kind="transfers", amount=free, hit=hit, chip=chip)
    return PlanInputs(
        periods=[PlanPeriod(period=15 + i, label=f"GW{15 + i}", base=BASE) for i in range(weeks)],
        candidates=list(moves),
        allowance=allowance,
        renewal=renewal or MoveRenewal(per_period=1, cap=5, rolls=True),
        boosts=boosts or [],
        funds=funds,
        room=room or {},
        budget=[allowance],
    )


def schedule(plan: MovePlan) -> list[list[str]]:
    """Each period's moves in the best plan, by id."""
    return [[m.move_id for m in step.moves] for step in plan.best.steps]


def test_with_nothing_worth_moving_every_period_keeps_its_free_move_and_expects_the_roster_as_it_stands() -> None:
    plan = plan_moves(inputs())

    assert plan.best.gain == 0
    assert [(s.free, s.rolled, s.expected) for s in plan.best.steps] == [
        (1, True, BASE),
        (2, True, BASE),
        (3, True, BASE),
        (4, True, BASE),
    ]


def test_a_move_worth_making_is_made_in_the_first_period_and_held_for_the_rest() -> None:
    plan = plan_moves(inputs(move("a", [2, 2, 2, 2])))

    assert schedule(plan) == [["a"], [], [], []]
    assert plan.best.gain == 8
    assert [s.expected for s in plan.best.steps] == [BASE + 2] * 4


def test_a_free_move_is_kept_a_period_to_make_two_free_when_both_are_worth_more_from_then() -> None:
    """Each costs three now and gains five a period after: rolling makes both in GW16 for nothing (+30), where one
    a period makes the second a period late (+25)."""
    plan = plan_moves(inputs(move("a", [-3, 5, 5, 5]), move("b", [-3, 5, 5, 5])))

    assert schedule(plan) == [[], ["a", "b"], [], []]
    first, second = plan.best.steps[:2]
    assert (first.rolled, second.free, second.hits) == (True, 2, 0)
    assert plan.best.gain == 30


def test_a_hit_is_taken_only_where_the_move_gains_more_than_it_costs() -> None:
    worth_it = plan_moves(inputs(move("a", [6, 6, 6, 6]), move("b", [5, 5, 5, 5])))
    not_worth_it = plan_moves(inputs(move("a", [6, 6, 6, 6]), move("b", [1, 1, 1, 1])))

    assert schedule(worth_it)[0] == ["a", "b"]
    assert worth_it.best.steps[0].hits == 4
    assert worth_it.best.gain == 24 + 20 - 4
    assert schedule(not_worth_it)[:2] == [["a"], ["b"]]
    assert all(s.hits == 0 for s in not_worth_it.best.steps)


def test_no_period_takes_more_than_one_hit() -> None:
    plan = plan_moves(inputs(*(move(n, [9, 9, 9, 9]) for n in "abcd")))

    assert len(plan.best.steps[0].moves) == 2


def test_where_a_move_past_the_free_ones_is_refused_none_is_made() -> None:
    """A weekly add limit: one a week, no hit to pay past it, and an add unused is not carried."""
    adds = MoveRenewal(per_period=1, rolls=False)
    plan = plan_moves(inputs(*(move(n, [4, 4, 4, 4]) for n in "abc"), hit=0, renewal=adds))

    assert [len(m) for m in schedule(plan)] == [1, 1, 1, 0]
    assert all(s.free == 1 for s in plan.best.steps)


def test_free_moves_bank_no_higher_than_the_cap() -> None:
    plan = plan_moves(inputs(free=5))

    assert [s.free for s in plan.best.steps] == [5, 5, 5, 5]


def test_a_move_the_bank_cannot_pay_for_waits_for_one_that_frees_the_money() -> None:
    plan = plan_moves(
        inputs(move("dear", [5, 5, 5, 5], cost=10), move("cheap", [3, 3, 3, 3], cost=-8), funds=2, free=2)
    )

    assert schedule(plan)[0] == ["dear", "cheap"]


def test_a_move_beyond_the_money_is_never_made() -> None:
    plan = plan_moves(inputs(move("dear", [5, 5, 5, 5], cost=10), funds=2))

    assert schedule(plan) == [[], [], [], []]


def test_two_moves_into_a_full_group_are_never_both_made() -> None:
    plan = plan_moves(
        inputs(
            move("a", [5, 5, 5, 5], joins="LIV", leaves="ARS"),
            move("b", [4, 4, 4, 4], joins="LIV", leaves="ARS"),
            room={"LIV": 1, "ARS": 0},
            free=2,
        )
    )

    assert sum(len(m) for m in schedule(plan)) == 1


def test_moves_sharing_a_player_are_never_both_made() -> None:
    a = move("a", [5, 5, 5, 5])
    also_a = move("a2", [4, 4, 4, 4]).model_copy(update={"add_id": "a"})

    assert sum(len(m) for m in schedule(plan_moves(inputs(a, also_a, free=2)))) == 1


def test_a_boost_goes_on_the_period_it_adds_most_in_and_only_once() -> None:
    bench = Boost(name="Bench Boost", periods=[15, 16, 17, 18], gains=[2, 3, 12, 4])
    plan = plan_moves(inputs(boosts=[bench]))

    assert [s.boost for s in plan.best.steps] == ["", "", "Bench Boost", ""]
    assert plan.best.steps[2].expected == BASE + 12
    assert plan.best.gain == 12


def test_a_boost_is_never_played_outside_its_window() -> None:
    bench = Boost(name="Bench Boost", periods=[15, 16], gains=[2, 3, 12, 4])

    assert [s.boost for s in plan_moves(inputs(boosts=[bench])).best.steps] == ["", "Bench Boost", "", ""]


def test_one_boost_a_period() -> None:
    bench = Boost(name="Bench Boost", periods=[15, 16, 17, 18], gains=[0, 0, 9, 0])
    captain = Boost(name="Triple Captain", periods=[15, 16, 17, 18], gains=[0, 0, 8, 7])

    boosts = [s.boost for s in plan_moves(inputs(boosts=[bench, captain])).best.steps]

    assert boosts == ["", "", "Bench Boost", "Triple Captain"]


def test_a_boost_freeing_moves_makes_several_for_nothing_and_leaves_the_bank_be() -> None:
    wildcard = Boost(name="Wildcard", periods=[15, 16, 17, 18], frees_moves=True)
    plan = plan_moves(inputs(*(move(n, [4, 4, 4, 4]) for n in "abc"), boosts=[wildcard]))

    first, second = plan.best.steps[:2]
    assert (first.boost, len(first.moves), first.hits) == ("Wildcard", 3, 0)
    assert second.free == 1
    assert plan.best.gain == 48


def test_a_boost_rebuilding_the_roster_makes_no_move_and_leaves_the_bank_and_later_periods_be() -> None:
    """A Free Hit for the one gameweek its fifteen is worth anything in."""
    free_hit = Boost(name="Free Hit", periods=[15, 16, 17, 18], gains=[1, 1, 14, 1], rebuilds=True)
    plan = plan_moves(inputs(move("a", [2, 2, 2, 2]), boosts=[free_hit]))

    step = plan.best.steps[2]
    assert (step.boost, step.moves, step.expected) == ("Free Hit", [], BASE + 14)
    assert plan.best.steps[3].free == step.free
    assert plan.best.gain == 8 + 14 - 2


def test_a_chip_already_played_on_the_first_period_frees_its_moves() -> None:
    plan = plan_moves(inputs(*(move(n, [4, 4, 4, 4]) for n in "abc"), chip="Wildcard"))

    first = plan.best.steps[0]
    assert (first.boost, len(first.moves), first.hits) == ("Wildcard", 3, 0)


def test_transfer_now_makes_every_move_in_the_first_period_and_plays_no_boost() -> None:
    bench = Boost(name="Bench Boost", periods=[15, 16, 17, 18], gains=[0, 0, 12, 0])
    plan = plan_moves(inputs(move("a", [-3, 5, 5, 5]), move("b", [-3, 5, 5, 5]), boosts=[bench]))

    assert plan.now is not None
    assert [len(s.moves) for s in plan.now.steps] == [2, 0, 0, 0]
    assert all(not s.boost for s in plan.now.steps)
    assert plan.now.gain == 24 - 4
    assert plan.best.gain > plan.now.gain


def test_alternatives_are_other_schedules_that_still_gain() -> None:
    plan = plan_moves(inputs(move("a", [3, 3, 3, 3]), move("b", [2, 2, 2, 2])))

    assert 0 < len(plan.alternatives) <= 2
    best = schedule(plan)
    for option in plan.alternatives:
        assert [[m.move_id for m in s.moves] for s in option.steps] != best
        assert 0 < option.gain <= plan.best.gain


def test_with_no_periods_left_there_is_nothing_to_plan() -> None:
    plan = plan_moves(inputs(weeks=0, funds=8).model_copy(update={"funds_label": "£0.8m"}))

    assert (plan.span, plan.best.steps, plan.now, plan.funds) == ("", [], None, "£0.8m")
    assert [b.kind for b in plan.budget] == ["transfers"]


def test_the_span_runs_from_the_first_label_to_the_last_number() -> None:
    periods = inputs().periods

    assert span(periods) == "GW15–18"
    assert span(periods[:1]) == "GW15"


def test_a_boost_with_weeks_past_the_plan_is_played_only_where_it_beats_keeping_it() -> None:
    ordinary = Boost(name="Bench Boost", periods=[15, 16, 17, 18], gains=[3, 3.2, 3.4, 3.1], later=20)
    double = Boost(name="Bench Boost", periods=[15, 16, 17, 18], gains=[3, 3.2, 9, 3.1], later=20)

    assert [s.boost for s in plan_moves(inputs(boosts=[ordinary])).best.steps] == ["", "", "", ""]
    assert [s.boost for s in plan_moves(inputs(boosts=[double])).best.steps] == ["", "", "Bench Boost", ""]


@dataclass(frozen=True)
class OneSlot:
    """Lineups where every move's player fills the same one place: only the best of them starts, and a Bench Boost
    adds `bench`, or `stronger` in period 2 once move "a" has pushed a starter to the bench."""

    gains: dict[str, float]
    bench: float = 2.0
    stronger: float = 2.0

    def expected(self, k: int, moves: Set[str], boost: str) -> float:
        started = max((self.gains[m] for m in moves), default=0.0)
        played = (self.stronger if "a" in moves and k == 2 else self.bench) if boost == "Bench Boost" else 0.0
        return BASE + started + played


def test_moves_scored_jointly_count_two_players_for_one_place_once() -> None:
    """Added up, both forwards gain 5 a week; re-picking the eleven, the second never starts."""
    planned = inputs(move("a", [5, 5, 5, 5]), move("b", [4, 4, 4, 4]), free=2)

    added = plan_moves(planned)
    joint = plan_moves(planned.model_copy(update={"lineups": OneSlot(gains={"a": 5, "b": 4})}))

    assert sum(len(m) for m in schedule(added)) == 2
    assert schedule(joint) == [["a"], [], [], []]
    assert joint.best.gain == 20
    assert [s.expected for s in joint.best.steps] == [BASE + 5] * 4


def test_a_boost_is_valued_on_the_roster_the_moves_leave() -> None:
    """Flat as the roster stands, the Bench Boost stands out in period 2 only once move "a" strengthens the bench."""
    bench = Boost(name="Bench Boost", periods=[15, 16, 17, 18], gains=[2, 2, 2, 2], later=20)
    planned = inputs(move("a", [5, 5, 5, 5]), boosts=[bench])

    alone = plan_moves(planned.model_copy(update={"lineups": OneSlot(gains={"a": 0.0})}))
    moved = plan_moves(planned.model_copy(update={"lineups": OneSlot(gains={"a": 5.0}, stronger=9.0)}))

    assert [s.boost for s in alone.best.steps] == ["", "", "", ""]
    assert [s.boost for s in moved.best.steps] == ["", "", "Bench Boost", ""]
    assert moved.best.steps[2].expected == BASE + 5 + 9


def test_a_boost_issued_twice_is_played_once_per_issue() -> None:
    first = Boost(name="Bench Boost", key="bb:1", periods=[15, 16], gains=[3, 3, 3, 3])
    second = Boost(name="Bench Boost", key="bb:2", periods=[17, 18], gains=[3, 3, 3, 3])

    played = [s.boost for s in plan_moves(inputs(boosts=[first, second])).best.steps]

    assert played.count("Bench Boost") == 2


def test_free_moves_that_do_not_carry_over_are_never_rolled() -> None:
    adds = MoveRenewal(per_period=2, rolls=False)

    assert not any(s.rolled for s in plan_moves(inputs(free=2, hit=0, renewal=adds)).best.steps)


def test_the_threshold_is_what_the_best_of_the_weeks_left_is_expected_to_add() -> None:
    ordinary = [3, 3.2, 3.4, 3.1]

    assert threshold(ordinary, 1) == pytest.approx(3.15)
    assert 3.4 < threshold(ordinary, 20) < 9
    assert threshold(ordinary, 20) > threshold(ordinary, 4)
    assert threshold([3, 3.2, 9, 3.1], 20) < 9
    assert threshold([2, 2, 2, 2], 20) == 2
    assert threshold([5], 20) == math.inf


def test_the_plan_carries_the_allowance_it_was_rationed_by_and_its_unit() -> None:
    adds = inputs(free=2, hit=0, renewal=MoveRenewal(per_period=2, rolls=False)).model_copy(update={"unit": "value"})
    adds = adds.model_copy(update={"allowance": adds.allowance.model_copy(update={"kind": "adds", "limit": 2})})

    plan = plan_moves(adds)

    assert plan.allowance is not None and plan.allowance.kind == "adds"
    assert plan.unit == "value"
