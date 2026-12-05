"""Tests for a basketball player's fantasy playoff weeks: `nba/playoffs.py`."""

import pytest

from thefrontoffice.adapters.outbound.competitions.matchups import MATCHUP_SWING, Matchup
from thefrontoffice.adapters.outbound.competitions.nba.playoffs import Placed, PlayoffWeek, runs
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame


def _game(day: str, home: str, away: str) -> ScheduledGame:
    return ScheduledGame(week=0, date=day, home=home, away=away)


WEEKS = [
    PlayoffWeek(
        21,
        [
            _game("2027-03-15", "BOS", "NYK"),
            _game("2027-03-16", "LAL", "BOS"),
            _game("2027-03-17", "NYK", "LAL"),
            _game("2027-03-18", "BOS", "LAL"),
        ],
    ),
    PlayoffWeek(22, [_game("2027-03-22", "NYK", "LAL")]),
]
"""BOS plays three games then none, LAL four, NYK three: a median club plays three."""


def test_a_club_with_more_playoff_games_runs_stronger() -> None:
    found = runs(WEEKS, [Placed("bos", "BOS"), Placed("lal", "LAL")], {})

    assert [p.games for p in found["bos"].periods] == [3, 0]
    assert (found["bos"].games, found["lal"].games) == (3, 4)
    assert found["bos"].strength == pytest.approx(1.0)
    assert found["lal"].strength == pytest.approx(4 / 3)


def test_each_game_is_weighed_by_how_its_opponent_defends_his_position() -> None:
    soft = Matchup(opponent="NYK", position="PG", allowed=30.0, rank=1, defenses=30)

    found = runs(WEEKS, [Placed("bos", "BOS", "PG")], {("NYK", "PG"): soft})

    assert found["bos"].strength == pytest.approx((2 + 1 + MATCHUP_SWING) / 3)


def test_a_player_on_no_club_or_no_weeks_left_has_no_run() -> None:
    assert runs(WEEKS, [Placed("fa", "")], {}) == {}
    assert runs([], [Placed("bos", "BOS")], {}) == {}
