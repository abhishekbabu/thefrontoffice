"""Tests for how a margin's chance reads: `domain/models/contest.py`."""

import pytest

from thefrontoffice.domain.models import SWING, ScoreRange, chased, locked, pushed, standing


@pytest.mark.parametrize(("win", "expected"), [(0.1, "lost"), (0.15, "close"), (0.5, "close"), (0.86, "safe")])
def test_a_margin_stands_by_its_chance(win: float, expected: str) -> None:
    assert standing(win) == expected


@pytest.mark.parametrize(("win", "expected"), [(0.0, True), (0.02, True), (0.5, False), (0.99, True)])
def test_a_margin_near_certain_either_way_is_locked(win: float, expected: bool) -> None:
    assert locked(win) is expected


def test_a_category_is_pushed_your_way_only_by_a_rise_past_the_forecasts_noise() -> None:
    before = {"PTS": 0.5, "REB": 0.5, "AST": 0.5}

    assert pushed(before, {"PTS": 0.5 + SWING, "REB": 0.51, "AST": 0.3, "STL": 0.9}) == ["PTS"]


# ── a start chasing a category ──────────────────────────────────────────


def _range(ceiling: float) -> ScoreRange:
    return ScoreRange(floor=0.0, median=ceiling / 2, ceiling=ceiling, unit="3PTM")


SHOOTER = {"3PTM": _range(6), "REB": _range(4), "BLK": _range(2)}
BIG = {"3PTM": _range(2), "REB": _range(12), "BLK": _range(5)}


def test_behind_in_a_close_category_the_start_with_the_higher_ceiling_in_it_chases_the_one_he_raises_most() -> None:
    chances = {"3PTM": 0.3, "REB": 0.35, "BLK": 0.2}

    assert chased(chances, SHOOTER, BIG, {"3PTM": 0.08, "REB": 0.01}) == "3PTM"
    assert chased(chances, BIG, SHOOTER, {"3PTM": -0.05, "REB": 0.04, "BLK": 0.06}) == "BLK"


@pytest.mark.parametrize("chance", [0.1, 0.5, 0.7], ids=["lost", "even", "ahead"])
def test_a_category_lost_level_or_led_is_not_chased(chance: float) -> None:
    assert chased({"3PTM": chance}, SHOOTER, BIG, {"3PTM": 0.08}) is None


def test_no_category_is_chased_without_the_higher_ceiling_in_it_or_a_rise_past_the_noise() -> None:
    assert chased({"3PTM": 0.3}, BIG, SHOOTER, {"3PTM": 0.08}) is None
    assert chased({"3PTM": 0.3}, SHOOTER, BIG, {"3PTM": SWING / 2}) is None
    assert chased({"FG%": 0.3}, SHOOTER, BIG, {"FG%": 0.08}) is None
