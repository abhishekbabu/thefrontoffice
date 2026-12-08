"""Tests for fitting how far a manager moves a name for what he weighs beside it: `application/weighting.py`.

Each world below is a league whose managers, every trade, made the most even one-for-one swap their two rosters
allowed under a known set of weights — in a category league of ten teams of thirteen, whose needs are categories,
and a points league of twelve teams of ten, whose needs are positions — so a fit can be checked against the weights
that made the trades.
"""

import random
from dataclasses import replace

import pytest

from thefrontoffice.application import weighting
from thefrontoffice.application.weighting import WEIGHTS, case_loss, cases, fit, fit_weights, interval, score
from thefrontoffice.domain.models import (
    DEFAULT_CURVE,
    DEFAULT_WEIGHTS,
    REFUSAL_WEIGHT,
    FactorWeights,
    NameFactors,
    PastTrade,
    PerceivedMarket,
    Refusal,
)

TRUE = FactorWeights(form_pull=0.5, age_pull=0.3, injury=1.5, need_credit=0.1)
"""Every weight at its bound, far from the hand-set values."""


def _world(
    seed: int, trades: int, *, rostered: int, size: int, margins: tuple[str, ...], truth: FactorWeights = TRUE
) -> PerceivedMarket:
    rng = random.Random(seed)
    market = PerceivedMarket(ranks={}, rostered=rostered, curve=replace(DEFAULT_CURVE, weights=truth))
    history = []
    for t in range(trades):
        ranks: dict[str, float] = {}
        factors: dict[str, NameFactors] = {}
        rosters: tuple[list[str], list[str]] = ([], [])
        for side, roster in enumerate(rosters):
            for k in range(size):
                pid = f"{t}.{side}.{k}"
                rank = rng.uniform(1, rostered)
                ranks[pid] = rank
                factors[pid] = NameFactors(
                    out_weeks=rng.choice([0.0, 0.0, 0.0, 4.0]),
                    form_rank=rank * rng.choice([0.3, 0.5, 1.0, 2.0, 3.0]),
                    age=rng.choice([21, 22, 26, 28, 30, 33, 35]),
                    fills=frozenset(rng.sample(margins, 1)),
                )
                roster.append(pid)
        needs = {"x": frozenset(margins[:1]), "y": frozenset(margins[1:2])}
        day = replace(market, ranks=ranks, factors=factors, weeks_left=10, needs=needs)
        made = min(
            ((a, b) for a in rosters[0] for b in rosters[1]),
            key=lambda ab: max(day.gap([ab[0]], [ab[1]], "x"), day.gap([ab[1]], [ab[0]], "y")),
        )
        history.append(
            PastTrade(
                sides=((made[0],), (made[1],)),
                teams=("x", "y"),
                ranks=ranks,
                factors=factors,
                rosters=(tuple(rosters[0]), tuple(rosters[1])),
                weeks_left=10,
                needs=needs,
            )
        )
    return PerceivedMarket(ranks={}, rostered=rostered, history=tuple(history))


CATEGORY = _world(1, 20, rostered=130, size=13, margins=("BLK", "AST", "REB"))
POINTS = _world(2, 20, rostered=120, size=10, margins=("C", "PG", "SF"))


@pytest.mark.parametrize("world", [CATEGORY, POINTS], ids=["category", "points"])
def test_trades_made_even_under_other_weights_fit_toward_them_and_beat_the_hand_set_ones_held_out(
    world: PerceivedMarket,
) -> None:
    weights = fit_weights([world], DEFAULT_CURVE)

    assert weights.fitted and weights.trades == 20 and weights.refused == 0
    assert weights.held_out is not None and weights.by_hand is not None and weights.held_out > weights.by_hand
    moved = [abs(w.read(weights) - w.read(TRUE)) < abs(w.read(DEFAULT_WEIGHTS) - w.read(TRUE)) for w in WEIGHTS]
    assert sum(moved) >= 2
    assert weights.reason.startswith("weights fit")


def test_trades_made_under_the_hand_set_weights_keep_them_and_say_how_both_scored() -> None:
    world = _world(3, 10, rostered=130, size=13, margins=("BLK", "AST"), truth=DEFAULT_WEIGHTS)

    weights = fit_weights([world], DEFAULT_CURVE)

    assert not weights.fitted
    assert [w.read(weights) for w in WEIGHTS] == [w.read(DEFAULT_WEIGHTS) for w in WEIGHTS]
    assert weights.held_out is not None and weights.by_hand is not None and weights.held_out <= weights.by_hand
    assert weights.reason.startswith("weights set by hand: a fit scored")


@pytest.mark.parametrize("world", [CATEGORY, POINTS], ids=["category", "points"])
def test_each_held_out_score_carries_its_range_over_resamples_of_the_evidence(world: PerceivedMarket) -> None:
    weights = fit_weights([world], DEFAULT_CURVE)

    for scored, spread in ((weights.held_out, weights.held_out_range), (weights.by_hand, weights.by_hand_range)):
        assert scored is not None and spread is not None
        assert 0.0 <= spread[0] <= scored <= spread[1] <= 1.0
    assert str(weights.trades) in weights.reason


def test_a_resampled_range_narrows_as_the_evidence_grows_and_is_the_same_every_time() -> None:
    few = [1.0, 0.0] * 5
    many = [1.0, 0.0] * 50

    [(low, high)] = interval(few)
    [(low_many, high_many)] = interval(many)

    assert low < 0.5 < high and high_many - low_many < high - low
    assert interval(few) == interval(few)
    # A piece weighing nothing moves no draw; a draw of nothing but it is passed over.
    assert interval([1.0, 0.0], weights=[1.0, 0.0]) == ((1.0, 1.0),)


def test_too_little_evidence_keeps_the_hand_set_weights_and_counts_it() -> None:
    few = PerceivedMarket(ranks={}, rostered=130, history=CATEGORY.history[: weighting.MIN_EVIDENCE - 1])

    weights = fit_weights([few], DEFAULT_CURVE)

    assert weights == replace(DEFAULT_WEIGHTS, trades=weighting.MIN_EVIDENCE - 1)
    assert "too few" in weights.reason


def test_a_trade_without_its_days_rosters_is_no_evidence_but_an_earlier_seasons_is() -> None:
    bare = replace(CATEGORY.history[0], rosters=((), ()))
    market = PerceivedMarket(
        ranks={},
        rostered=130,
        history=(bare,),
        earlier=(PerceivedMarket(ranks={}, rostered=120, history=POINTS.history[:2]),),
    )

    found = cases([market])

    assert [case.rostered for case in found] == [120, 120]
    assert all(case.alternatives for case in found)


def test_alternatives_swap_one_player_for_a_teammate_near_his_rank() -> None:
    past = PastTrade(
        sides=(("a",), ("b",)),
        teams=("x", "y"),
        ranks={"a": 10.0, "a2": 12.0, "far": 100.0, "b": 20.0, "b2": 25.0},
        rosters=(("a", "a2", "far"), ("b", "b2")),
    )

    [case] = cases([PerceivedMarket(ranks={}, rostered=130, history=(past,))])

    assert set(case.alternatives) == {(("a2",), ("b",)), (("a",), ("b2",))}


def test_an_offer_turned_down_reads_well_only_where_the_side_refusing_it_would_give_up_more() -> None:
    lopsided = PastTrade(
        sides=(("late",), ("star",)),
        teams=("x", "y"),
        ranks={"late": 120.0, "star": 3.0},
        accepted=False,
        refusal="declined",
    )
    even = replace(lopsided, ranks={"late": 30.0, "star": 29.0})
    market = PerceivedMarket(ranks={}, rostered=130, history=(lopsided, even))

    sharp, close = cases([market])

    assert score(sharp, DEFAULT_WEIGHTS, DEFAULT_CURVE) == 1.0 and score(close, DEFAULT_WEIGHTS, DEFAULT_CURVE) == 0.0
    assert case_loss(sharp, DEFAULT_WEIGHTS, DEFAULT_CURVE) < case_loss(close, DEFAULT_WEIGHTS, DEFAULT_CURVE)
    assert fit_weights([market], DEFAULT_CURVE).refused == 2


def test_every_fitted_weight_stays_within_its_bounds() -> None:
    fitted = fit(cases([CATEGORY, POINTS]), DEFAULT_CURVE)

    assert all(0.0 <= w.read(fitted) <= w.bound for w in WEIGHTS)
    assert all(w.grid[0] == 0.0 and w.grid[-1] == w.bound for w in WEIGHTS)


@pytest.mark.parametrize(
    ("refusal", "counted"),
    [("declined", 1.0), ("countered", 0.5), ("unknown", 0.5), ("withdrawn", 0.0), ("expired", 0.0), ("vetoed", 0.0)],
)
def test_an_offer_gone_counts_as_plainly_as_it_was_refused(refusal: Refusal, counted: float) -> None:
    offer = PastTrade(
        sides=(("late",), ("star",)), teams=("x", "y"), ranks={"late": 120.0, "star": 3.0}, accepted=False
    )
    market = PerceivedMarket(ranks={}, rostered=130, history=(replace(offer, refusal=refusal),))

    found = cases([market])

    assert [case.past.weight for case in found] == ([counted] if counted else [])
    assert REFUSAL_WEIGHT[refusal] == counted


def test_a_half_counted_offer_weighs_half_in_the_fit_and_its_score() -> None:
    made = CATEGORY.history[: weighting.MIN_EVIDENCE]
    refused = PastTrade(
        sides=(("late",), ("star",)), teams=("x", "y"), ranks={"late": 120.0, "star": 3.0}, accepted=False
    )
    full = fit_weights([replace(CATEGORY, history=(*made, replace(refused, refusal="declined")))], DEFAULT_CURVE)
    half = fit_weights([replace(CATEGORY, history=(*made, replace(refused, refusal="countered")))], DEFAULT_CURVE)

    assert full.by_hand is not None and half.by_hand is not None and full.by_hand > half.by_hand
    assert full.refused == half.refused == 1
