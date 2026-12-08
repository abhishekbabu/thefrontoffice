"""Tests for whether the other side would take a trade: `domain/models/acceptance.py`.

The league below is a real one's: ten teams of thirteen, each player's perceived rank the median of the
platform's own rank, his season's rank and his average draft pick, and the five trades its managers completed.
"""

import math
from dataclasses import replace

import pytest

from thefrontoffice.domain.models import (
    DEFAULT_CURVE,
    DEFAULT_WEIGHTS,
    REFUSAL_WEIGHT,
    FactorWeights,
    NameFactors,
    PastTrade,
    PerceivedMarket,
    PriceCurve,
    blended,
    by_names,
    judge,
    side_price,
)
from thefrontoffice.domain.models.acceptance import (
    DEFAULT_GAP,
    LEAST_AVAILABLE,
    LEAST_GAP,
    MOST_GAP,
    NEED_CREDIT,
    OLD,
    YOUNG,
)

SIGNALS = {
    "ware": (75, 77.1, 47),
    "kyrie": (39, 44.9, 49),
    "dosunmu": (55, 110.5, 18),
    "fox": (94, 80.9, 111),
    "booker": (20, 24.7, 20),
    "barrett": (115, 110.0, 238),
    "peterson": (91, 105.8, 42),
    "murray": (116, 67.2, 231),
    "lavine": (92, 102.8, 112),
    "kawhi": (60, 37.1, 342),
    "porter": (40, 61.4, 63),
    "adebayo": (25, 27.8, 19),
    "coward": (53, 85.0, 16),
    "tatum": (6, 8.0, 21),
    "bane": (62, 53.4, 43),
    "johnson": (16, 12.6, 71),
}
"""Each player's rank by the platform, his season's rank, and his average pick."""

COMPLETED = (
    (("ware",), ("kyrie",)),
    (("dosunmu", "fox"), ("booker",)),
    (("barrett", "peterson"), ("murray",)),
    (("lavine",), ("kawhi",)),
    (("porter",), ("adebayo",)),
)
"""The trades the league's managers accepted, each side as one team gave it."""

RANKS = {player: rank for player, signals in SIGNALS.items() if (rank := blended(signals)) is not None}
LEAGUE = PerceivedMarket(ranks=RANKS, rostered=130, completed=COMPLETED)


def _judged(
    they_give: tuple[str, ...],
    they_get: tuple[str, ...],
    *,
    perceived: PerceivedMarket | None = LEAGUE,
    their_points: float = 0.2,
    least: float = 0.1,
    out_of_it: bool = False,
    unit: str = "categories",
    their_playoffs_change: float = 0.0,
):
    return judge(
        perceived,
        they_give=they_give,
        they_get=they_get,
        their_points=their_points,
        their_least=least,
        their_playoffs_change=their_playoffs_change,
        out_of_it=out_of_it,
        unit=unit,
    )


def test_a_perceived_rank_is_the_median_of_the_platforms_signals() -> None:
    assert blended((6, 8.0, 21)) == 8.0
    assert blended((60, 342)) == 201.0
    assert blended(()) is None


def test_a_name_is_priced_by_its_place_falling_by_e_every_quarter_of_those_rostered() -> None:
    market = PerceivedMarket(ranks={"first": 1.0, "deep": 33.5}, rostered=130)

    assert market.price("first") == 1.0
    assert market.price("deep") == pytest.approx(math.exp(-1.0))
    assert market.price("nobody") == pytest.approx(math.exp(-4.0 * 129 / 130))


def test_a_side_is_its_best_name_and_half_of_each_other() -> None:
    market = PerceivedMarket(ranks={"a": 1.0, "b": 1.0}, rostered=100)

    assert market.side(["a", "b"]) == pytest.approx(1.5)
    assert market.side([]) == 0.0


def test_every_trade_the_league_completed_passes_the_filter_its_trades_set() -> None:
    assert LEAGUE.accepted and LEAGUE.tolerated == max(LEAGUE.accepted)
    for first, second in COMPLETED:
        assert by_names(LEAGUE, first, second) != "long_shot"
        assert by_names(LEAGUE, second, first) != "long_shot"


def test_without_completed_trades_the_tolerance_is_assumed_and_clamped_with_them() -> None:
    assert PerceivedMarket(ranks=RANKS, rostered=130).tolerated == DEFAULT_GAP
    assert not PerceivedMarket(ranks=RANKS, rostered=130).accepted
    even = PerceivedMarket(ranks=RANKS, rostered=130, completed=((("bane",), ("coward",)),))
    lopsided = PerceivedMarket(ranks=RANKS, rostered=130, completed=((("tatum",), ("murray",)),))
    unknown = PerceivedMarket(ranks=RANKS, rostered=130, completed=((("nobody",), ("tatum",)),))
    assert even.tolerated == LEAST_GAP
    assert lopsided.tolerated == MOST_GAP
    assert unknown.tolerated == DEFAULT_GAP


def test_a_late_name_for_a_first_round_one_is_a_long_shot_whatever_their_weeks_gain() -> None:
    found = _judged(("tatum",), ("coward",), their_points=0.5)

    assert found.likelihood == "long_shot"
    assert found.gap is not None and found.tolerated is not None and found.gap > found.tolerated
    assert len(found.reasons) == 5


def test_names_a_round_apart_with_a_lineup_that_gains_are_likely() -> None:
    assert _judged(("bane",), ("coward",)).likelihood == "likely"
    assert _judged(("porter",), ("coward",)).likelihood == "likely"


def test_a_gap_inside_the_leagues_widest_is_a_maybe() -> None:
    gap = LEAGUE.gap(["adebayo"], ["coward"])
    assert LEAGUE.tolerated / 2 < gap <= LEAGUE.tolerated

    assert _judged(("adebayo",), ("coward",)).likelihood == "maybe"


@pytest.mark.parametrize(
    ("their_points", "likelihood"), [(0.2, "likely"), (0.0, "maybe"), (-0.05, "maybe"), (-0.2, "long_shot")]
)
def test_a_manager_in_the_race_weighs_his_lineups_weeks(their_points: float, likelihood: str) -> None:
    found = _judged(("bane",), ("coward",), their_points=their_points)

    assert found.likelihood == likelihood


def test_a_manager_out_of_the_race_weighs_only_names() -> None:
    assert _judged(("bane",), ("coward",), their_points=-0.5, out_of_it=True).likelihood == "likely"
    assert _judged(("tatum",), ("coward",), their_points=0.5, out_of_it=True).likelihood == "long_shot"


def test_a_points_league_reads_weeks_alone_where_no_names_are_priced() -> None:
    assert _judged(("y",), ("x",), perceived=None, their_points=12.0, least=10.0, unit="pts").likelihood == "likely"
    assert _judged(("y",), ("x",), perceived=None, their_points=4.0, least=10.0, unit="pts").likelihood == "maybe"
    lost = _judged(("y",), ("x",), perceived=None, their_points=-15.0, least=10.0, unit="pts")
    assert lost.likelihood == "long_shot" and lost.gap is None and lost.tolerated is None


def test_their_playoff_chance_is_said_beside_a_lineup_that_does_not_gain_and_never_decides() -> None:
    gaining = _judged(("bane",), ("coward",), their_playoffs_change=-0.1)
    flat = _judged(("bane",), ("coward",), their_points=0.0, their_playoffs_change=-0.1)

    assert gaining.likelihood == "likely" and len(gaining.reasons) == 4
    assert flat.likelihood == "maybe" and len(flat.reasons) == 5


def test_a_sides_best_name_is_said_to_the_next_ten_up() -> None:
    assert LEAGUE.top(["tatum"]) == "top-10"
    assert LEAGUE.top(["coward", "fox"]) == "top-60"
    assert LEAGUE.top(["nobody"]) == "unranked"


def test_names_alone_say_nothing_where_none_are_priced() -> None:
    assert by_names(None, ["tatum"], ["coward"]) == "likely"
    assert by_names(PerceivedMarket(ranks={}, rostered=130), ["tatum"], ["coward"]) == "likely"


# ── each trade on its own day's ranks, on a fitted curve ─────────────────


def test_a_completed_trade_is_priced_on_the_ranks_of_its_day() -> None:
    today = PerceivedMarket(ranks={"a": 10.0, "b": 100.0}, rostered=130, completed=((("a",), ("b",)),))
    dated = replace(today, completed_ranks=({"a": 40.0, "b": 45.0},))

    assert dated.accepted[0] < today.accepted[0]
    assert dated.trade_ranks() == [([40.0], [45.0])]


def test_a_trade_with_no_ranks_of_its_day_falls_back_on_todays() -> None:
    market = PerceivedMarket(
        ranks={"a": 10.0, "b": 100.0}, rostered=130, completed=((("a",), ("b",)),), completed_ranks=({},)
    )

    assert market.trade_ranks() == [([10.0], [100.0])]


def test_a_steeper_curve_widens_every_gap_and_more_depth_narrows_one_for_two() -> None:
    market = PerceivedMarket(ranks={"star": 5.0, "x": 40.0, "y": 45.0}, rostered=130)
    steep = replace(market, curve=PriceCurve(spread=7.0))
    deep = replace(market, curve=PriceCurve(depth=0.75))

    assert steep.gap(["star"], ["x"]) > market.gap(["star"], ["x"])
    assert deep.gap(["star"], ["x", "y"]) < market.gap(["star"], ["x", "y"])
    assert side_price([5.0, 40.0], 130, PriceCurve(depth=0.0)) == pytest.approx(market.price("star"))


def test_the_curves_reason_then_the_weights_come_last_and_say_whether_each_was_fit() -> None:
    weights = FactorWeights(trades=14, refused=1, fitted=True, held_out=0.71, by_hand=0.64)
    fitted = replace(LEAGUE, curve=PriceCurve(spread=5.0, trades=12, leagues=3, fitted=True, weights=weights))

    assert _judged(("bane",), ("coward",), perceived=fitted).reasons[-2:] == [fitted.curve.reason, weights.reason]
    assert fitted.curve.reason != DEFAULT_CURVE.reason != replace(DEFAULT_CURVE, trades=5).reason


@pytest.mark.parametrize(
    ("weights", "fitted", "scored"),
    [
        (FactorWeights(trades=14, fitted=True, held_out=0.71, by_hand=0.64), True, True),
        (FactorWeights(trades=14, held_out=0.6, by_hand=0.64), False, True),
        (FactorWeights(trades=3), False, False),
        (DEFAULT_WEIGHTS, False, False),
    ],
    ids=["fit", "fit lost", "too few", "none"],
)
def test_the_weights_reason_says_whether_the_fit_stood_and_how_both_scored(
    weights: FactorWeights, fitted: bool, scored: bool
) -> None:
    assert weights.reason.startswith("weights fit") is fitted
    assert ("71%" in weights.reason or "60%" in weights.reason) is scored


def test_the_weights_reason_gives_each_scores_range_and_the_trades_and_offers_it_rests_on() -> None:
    weights = FactorWeights(
        trades=14, refused=3, held_out=0.55, by_hand=0.56, held_out_range=(0.41, 0.68), by_hand_range=(0.47, 0.66)
    )

    assert all(figure in weights.reason for figure in ("41%", "68%", "47%", "66%", "14", "3"))


def test_a_weight_at_nought_moves_no_name_and_is_not_said() -> None:
    off = FactorWeights(form_pull=0.0, age_pull=0.0, injury=0.0, need_credit=0.0)
    factors = {"coward": NameFactors(name="Coward", out_weeks=4.0, form_rank=20.0, age=22, fills=frozenset({"BLK"}))}
    plain = replace(LEAGUE, factors=factors, weeks_left=8, needs={"t": frozenset({"BLK"})})
    flat = replace(plain, curve=replace(DEFAULT_CURVE, weights=off))

    assert flat.price("coward") == pytest.approx(LEAGUE.price("coward")) != plain.price("coward")
    assert flat.gap(["bane"], ["coward"], "t") == pytest.approx(LEAGUE.gap(["bane"], ["coward"], "t"))
    assert flat.why(["bane"], ["coward"], "t") == [] != plain.why(["bane"], ["coward"], "t")


# ── why a manager takes the smaller name ──────────────────────────────────


def test_a_name_out_hurt_keeps_only_the_share_of_the_weeks_left_he_plays() -> None:
    market = PerceivedMarket(ranks={"a": 10.0}, rostered=130, weeks_left=10)
    hurt = replace(market, factors={"a": NameFactors(name="A", out_weeks=4.0)})
    gone = replace(market, factors={"a": NameFactors(name="A", out_weeks=10.0)})

    assert hurt.price("a") == pytest.approx(0.6 * market.price("a"))
    assert gone.price("a") == pytest.approx(LEAST_AVAILABLE * market.price("a"))
    assert len(hurt.why(["a"], [])) == 1


def test_form_far_from_the_name_moves_it_part_way_and_a_near_one_not_at_all() -> None:
    market = PerceivedMarket(ranks={"a": 80.0}, rostered=130)
    hot = replace(market, factors={"a": NameFactors(form_rank=30.0)})
    close = replace(market, factors={"a": NameFactors(form_rank=70.0)})

    assert market.price("a") < hot.price("a") < PerceivedMarket(ranks={"a": 30.0}, rostered=130).price("a")
    assert close.price("a") == market.price("a")
    assert hot.why(["a"], []) and not close.why(["a"], [])


def test_a_young_riser_is_bought_up_and_an_ageing_veteran_sold_down() -> None:
    market = PerceivedMarket(ranks={"a": 50.0}, rostered=130)
    young = replace(market, factors={"a": NameFactors(age=YOUNG)})
    old = replace(market, factors={"a": NameFactors(age=OLD)})
    prime = replace(market, factors={"a": NameFactors(age=27)})

    assert old.price("a") < prime.price("a") == market.price("a") < young.price("a")


def test_a_player_filling_their_weak_margins_shrinks_the_gap_they_cross() -> None:
    market = PerceivedMarket(
        ranks={"big": 30.0, "fit": 60.0},
        rostered=130,
        factors={"fit": NameFactors(fills=frozenset({"BLK", "REB", "FG%"}))},
        needs={"them": frozenset({"BLK", "REB", "FG%"}), "full": frozenset({"PTS"})},
    )

    assert market.filled(["fit"], "them") == ["BLK", "FG%"]
    assert market.gap(["big"], ["fit"], "them") == pytest.approx(market.gap(["big"], ["fit"]) - 2 * NEED_CREDIT)
    assert market.gap(["big"], ["fit"], "full") == market.gap(["big"], ["fit"])


KYRIE_WARE = replace(
    LEAGUE,
    weeks_left=15,
    factors={
        "kyrie": NameFactors(name="Irving", form_rank=40.0, age=34),
        "ware": NameFactors(name="Ware", form_rank=39.0, age=22, fills=frozenset({"BLK", "TO"})),
        "coward": NameFactors(name="Coward", out_weeks=1 / 7, form_rank=38.0, age=23),
        "tatum": NameFactors(name="Tatum", form_rank=36.0, age=28, fills=frozenset({"3PTM", "PTS", "AST"})),
    },
)
"""League 478.l.69598 on 2026-12-07: Kyrie Irving, 34, a top-50 name playing like one; Kel'el Ware, 22, a top-80
name playing top-40 and blocking shots; Cedric Coward, a rookie; Jayson Tatum, back and a top-40 lately."""


@pytest.mark.parametrize(("they_give", "they_get"), [(("kyrie",), ("ware",)), (("ware",), ("kyrie",))])
def test_kyrie_for_ware_reads_as_the_reasonable_trade_it_was_from_either_side(
    they_give: tuple[str, ...], they_get: tuple[str, ...]
) -> None:
    found = _judged(they_give, they_get, perceived=KYRIE_WARE, out_of_it=True)

    assert found.likelihood in ("likely", "maybe")
    assert found.gap is not None and abs(found.gap) < abs(LEAGUE.gap(they_give, they_get))
    assert len(found.reasons) > len(_judged(they_give, they_get, out_of_it=True).reasons)


def test_coward_for_tatum_is_still_a_long_shot_whatever_tatums_month() -> None:
    assert _judged(("tatum",), ("coward",), perceived=KYRIE_WARE, out_of_it=True).likelihood == "long_shot"


def test_an_injury_inferred_from_games_missed_says_so() -> None:
    told = NameFactors(name="Coward", out_weeks=2.0)
    market = replace(LEAGUE, factors={"coward": replace(told, inferred=True)}, weeks_left=8)

    said = market.why(["bane"], ["coward"])

    assert said == ["Coward out ~2 wks, inferred"]
    assert replace(market, factors={"coward": told}).why(["bane"], ["coward"]) == ["Coward out ~2 wks"]


def test_a_trade_made_counts_fully_and_an_offer_gone_by_how_it_went() -> None:
    made = PastTrade(sides=(("a",), ("b",)), teams=("x", "y"), ranks={})

    assert made.weight == 1.0
    assert replace(made, accepted=False, refusal="countered").weight == REFUSAL_WEIGHT["countered"] < 1.0
