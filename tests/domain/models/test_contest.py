"""Tests for how a margin's chance reads: `domain/models/contest.py`."""

import pytest

from thefrontoffice.domain.models import SWING, locked, pushed, standing


@pytest.mark.parametrize(("win", "expected"), [(0.1, "lost"), (0.15, "close"), (0.5, "close"), (0.86, "safe")])
def test_a_margin_stands_by_its_chance(win: float, expected: str) -> None:
    assert standing(win) == expected


@pytest.mark.parametrize(("win", "expected"), [(0.0, True), (0.02, True), (0.5, False), (0.99, True)])
def test_a_margin_near_certain_either_way_is_locked(win: float, expected: bool) -> None:
    assert locked(win) is expected


def test_a_category_is_pushed_your_way_only_by_a_rise_past_the_forecasts_noise() -> None:
    before = {"PTS": 0.5, "REB": 0.5, "AST": 0.5}

    assert pushed(before, {"PTS": 0.5 + SWING, "REB": 0.51, "AST": 0.3, "STL": 0.9}) == ["PTS"]
