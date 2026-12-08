"""Tests for whether the other side would take a trade: `domain/models/acceptance.py`.

The league below is a real one's: ten teams of thirteen, each player's perceived rank the median of the
platform's own rank, his season's rank and his average draft pick, and the five trades its managers completed.
"""

import math

import pytest

from thefrontoffice.domain.models import PerceivedMarket, blended, by_names, judge
from thefrontoffice.domain.models.acceptance import DEFAULT_GAP, LEAST_GAP, MOST_GAP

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
    assert len(found.reasons) == 3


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

    assert gaining.likelihood == "likely" and len(gaining.reasons) == 2
    assert flat.likelihood == "maybe" and len(flat.reasons) == 3


def test_a_sides_best_name_is_said_to_the_next_ten_up() -> None:
    assert LEAGUE.top(["tatum"]) == "top-10"
    assert LEAGUE.top(["coward", "fox"]) == "top-60"
    assert LEAGUE.top(["nobody"]) == "unranked"


def test_names_alone_say_nothing_where_none_are_priced() -> None:
    assert by_names(None, ["tatum"], ["coward"]) == "likely"
    assert by_names(PerceivedMarket(ranks={}, rostered=130), ["tatum"], ["coward"]) == "likely"
