"""Tests for the season's shared models: `domain/models/season.py`."""

from datetime import date

import pytest

from thefrontoffice.domain.models import TradeWindow


@pytest.mark.parametrize(
    ("passed", "under_way", "over", "closure"),
    [
        (True, True, True, "deadline_passed"),
        (False, False, False, "no_season"),
        (False, True, True, "season_over"),
        (False, True, False, None),
    ],
)
def test_the_window_names_the_reason_a_manager_acts_on_first(
    passed: bool, under_way: bool, over: bool, closure: str | None
) -> None:
    window = TradeWindow.reading(
        deadline=date(2026, 11, 22), deadline_passed=passed, season_under_way=under_way, regular_season_over=over
    )

    assert (window.open, window.closed_because, window.deadline) == (closure is None, closure, date(2026, 11, 22))
