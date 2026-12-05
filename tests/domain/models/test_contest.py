"""Tests for how a margin's chance reads: `domain/models/contest.py`."""

import pytest

from thefrontoffice.domain.models import locked, standing


@pytest.mark.parametrize(("win", "expected"), [(0.1, "lost"), (0.15, "close"), (0.5, "close"), (0.86, "safe")])
def test_a_margin_stands_by_its_chance(win: float, expected: str) -> None:
    assert standing(win) == expected


@pytest.mark.parametrize(("win", "expected"), [(0.0, True), (0.02, True), (0.5, False), (0.99, True)])
def test_a_margin_near_certain_either_way_is_locked(win: float, expected: bool) -> None:
    assert locked(win) is expected
