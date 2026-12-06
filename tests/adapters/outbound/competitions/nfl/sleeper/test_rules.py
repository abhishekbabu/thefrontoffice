"""Tests for when a player on a Sleeper league's waivers clears: `nfl/sleeper/rules.py`."""

from datetime import date, timedelta

import pytest

from thefrontoffice.adapters.outbound.competitions.nfl.sleeper.rules import Waivers, clears

WEDNESDAY = 2
SAT, SUN, MON, TUE, WED = (date(2026, 11, 28) + timedelta(days=d) for d in range(5))
"""Saturday 28 November 2026 to the Wednesday after, when waivers run."""
THU = date(2026, 11, 26)
WEEKLY = Waivers(run_day=WEDNESDAY, clear_days=2)


def test_the_run_after_a_day_is_the_next_waiver_day_or_the_next_night_in_a_daily_league() -> None:
    assert WEEKLY.run_after(SUN) == WED
    assert WEEKLY.run_after(WED) == WED + timedelta(days=7)
    assert Waivers(run_day=None, daily=True).run_after(SUN) == MON
    assert Waivers(run_day=None).run_after(SUN) is None


def test_a_dropped_player_clears_his_clear_days_after_the_drop_whatever_the_weekday() -> None:
    assert clears(WEEKLY, dropped=THU, played=[], games=[SUN + timedelta(days=7)], today=THU) == SAT


def test_a_drop_whose_clear_days_have_passed_is_a_free_agent() -> None:
    assert clears(WEEKLY, dropped=THU, played=[], games=[], today=SAT) is None


def test_a_dropped_player_whose_game_kicks_off_before_he_clears_waits_for_the_run_after_it() -> None:
    assert clears(WEEKLY, dropped=SAT, played=[], games=[SUN], today=SAT) == WED


@pytest.mark.parametrize(("today", "expected"), [(SUN, WED), (TUE, WED), (WED, None)])
def test_a_free_agent_whose_game_kicked_off_is_locked_on_waivers_until_the_next_run(
    today: date, expected: date | None
) -> None:
    assert clears(WEEKLY, dropped=None, played=[SUN], games=[], today=today) == expected


def test_a_free_agent_whose_game_is_still_to_come_can_be_added_at_once() -> None:
    assert clears(WEEKLY, dropped=None, played=[SUN - timedelta(days=7)], games=[SUN], today=SAT) is None


def test_a_daily_league_locks_a_player_only_until_the_night_after_his_game() -> None:
    daily = Waivers(run_day=None, daily=True, clear_days=1)

    assert clears(daily, dropped=None, played=[SUN], games=[], today=SUN) == MON


def test_without_clear_days_a_drop_waits_for_the_first_run_after_it() -> None:
    weekly = Waivers(run_day=WEDNESDAY)

    assert clears(weekly, dropped=THU, played=[], games=[], today=SAT) == WED
    assert clears(weekly, dropped=THU - timedelta(days=7), played=[], games=[], today=SAT) is None


@pytest.mark.parametrize(
    ("waivers", "dropped", "played", "games", "today"),
    [
        (Waivers(run_day=None), THU, [], [], SAT),
        (Waivers(run_day=None, clear_days=2), None, [SUN], [], SUN),
        (Waivers(run_day=None, clear_days=2), SAT, [], [SUN], SAT),
    ],
    ids=["drop", "lock", "drop then lock"],
)
def test_a_window_that_needs_a_run_day_nobody_gives_is_not_guessed(
    waivers: Waivers, dropped: date | None, played: list[date], games: list[date], today: date
) -> None:
    assert clears(waivers, dropped=dropped, played=played, games=games, today=today) is None
