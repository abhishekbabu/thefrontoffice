"""Tests for keeping each gameweek's xP as it stood at the deadline: `premier_league/pregame.py`."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from support.fpl import game, player
from support.stores import FakeProjectionLog

from thefrontoffice.adapters.outbound.competitions.premier_league.pregame import pairs, record, season_of
from thefrontoffice.adapters.outbound.platforms.fpl.types import Gameweek, Player

FIRST = datetime(2026, 8, 14, 17, 30, tzinfo=UTC)
WEEKS = [Gameweek(id=i, name=f"Gameweek {i}", deadline=FIRST + timedelta(weeks=i - 1)) for i in range(1, 5)]
"""Four gameweeks a week apart; the season is the year of the first deadline."""


def _xp(pid: int, xp: float) -> Player:
    return replace(player(pid, "MID", 5.0), expected_points=xp)


def test_each_players_xp_is_kept_for_the_gameweek_whose_deadline_is_next() -> None:
    log = FakeProjectionLog()

    record(log, WEEKS, [_xp(1, 6.2), _xp(2, 0.0)], FIRST + timedelta(days=3))

    assert log.weeks == {("2026", 2): {"1": 6.2}}


def test_a_later_read_before_the_deadline_replaces_the_earlier_and_one_that_moves_nothing_writes_nothing() -> None:
    log = FakeProjectionLog({("2026", 2): {"1": 6.2, "2": 3.0}})
    before = FIRST + timedelta(days=6)

    record(log, WEEKS, [_xp(1, 4.0)], before)
    assert log.weeks[("2026", 2)] == {"1": 4.0, "2": 3.0}

    log.weeks.clear()
    record(log, WEEKS, [], before)
    assert log.weeks == {}


def test_nothing_is_kept_once_the_last_deadline_has_passed() -> None:
    log = FakeProjectionLog()

    record(log, WEEKS, [_xp(1, 6.2)], WEEKS[-1].deadline + timedelta(hours=1))

    assert log.weeks == {}
    assert season_of([]) == ""


def test_each_finished_gameweek_is_his_points_beside_the_xp_kept_for_it_a_double_summed() -> None:
    weeks = [replace(w, finished=w.id <= 3) for w in WEEKS]
    log = FakeProjectionLog({("2026", 1): {"7": 5.0}, ("2026", 2): {"7": 9.0}, ("2026", 4): {"7": 4.0}})
    games = [game(1, 2), game(2, 6), game(2, 8), game(3, 12), game(4, 3)]

    # Gameweek 3 had no xP kept; gameweek 4 is not finished.
    assert pairs(log, weeks, 7, games) == [(2.0, 5.0), (14.0, 9.0)]
