"""Tests for a player's range and the start it picks given the odds: `domain/models/ranges.py`.

The rule is the same whatever a league measures, so each case runs on a points
league's ranges (fantasy points a week) and a category league's (value a week).
"""

import pytest

from thefrontoffice.domain.models import EVEN, ScoreRange, preferred, stance, turned

POINTS = {
    # A boom-or-bust receiver against a steady one: lower median, higher ceiling, lower floor.
    "boom": ScoreRange(floor=6.0, median=10.9, ceiling=19.0),
    "steady": ScoreRange(floor=7.0, median=11.4, ceiling=13.0),
}
CATEGORIES = {
    # The same shapes in a category league's value a week.
    "boom": ScoreRange(floor=-1.5, median=2.1, ceiling=6.4),
    "steady": ScoreRange(floor=0.8, median=2.6, ceiling=3.9),
}
FORMATS = pytest.mark.parametrize("ranges", [POINTS, CATEGORIES], ids=["points", "categories"])


def test_behind_chases_and_ahead_protects() -> None:
    assert stance(0.24) == "chase"
    assert stance(0.76) == "protect"


def test_near_an_even_week_the_median_decides() -> None:
    assert stance(0.5) is None
    assert stance(0.5 - EVEN) is None and stance(0.5 + EVEN) is None


@FORMATS
def test_behind_the_higher_ceiling_starts(ranges: dict[str, ScoreRange]) -> None:
    assert preferred(ranges["steady"], ranges["boom"], 0.24) is ranges["boom"]


@FORMATS
def test_ahead_the_higher_floor_starts(ranges: dict[str, ScoreRange]) -> None:
    assert preferred(ranges["boom"], ranges["steady"], 0.76) is ranges["steady"]


@FORMATS
def test_an_even_week_starts_the_higher_median(ranges: dict[str, ScoreRange]) -> None:
    assert preferred(ranges["boom"], ranges["steady"], 0.5) is ranges["steady"]


@FORMATS
def test_a_lower_median_start_is_turned_by_the_odds_only_when_behind(ranges: dict[str, ScoreRange]) -> None:
    boom, steady = ranges["boom"], ranges["steady"]

    assert turned(boom, steady, 0.24) == "chase"
    assert turned(boom, steady, 0.76) is None
    assert turned(boom, steady, 0.5) is None


@FORMATS
def test_a_start_the_median_already_picks_is_never_turned(ranges: dict[str, ScoreRange]) -> None:
    assert turned(ranges["steady"], ranges["boom"], 0.76) is None
    assert turned(ranges["steady"], ranges["boom"], 0.24) is None


def test_ahead_a_lower_median_start_is_turned_for_a_higher_floor() -> None:
    safe = ScoreRange(floor=9.0, median=10.0, ceiling=11.0)
    wild = ScoreRange(floor=2.0, median=10.5, ceiling=22.0)

    assert turned(safe, wild, 0.8) == "protect"


def test_a_level_end_falls_to_the_median_and_then_to_the_first() -> None:
    low = ScoreRange(floor=5.0, median=8.0, ceiling=15.0)
    high = ScoreRange(floor=5.0, median=9.0, ceiling=15.0)

    assert preferred(low, high, 0.24) is high
    assert preferred(low, low.model_copy(), 0.24) is low
