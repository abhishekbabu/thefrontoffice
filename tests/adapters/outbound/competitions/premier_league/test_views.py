"""Tests for how an FPL player reads as a row: his squad and market columns."""

from datetime import UTC, date, datetime

from support.fpl import (
    DOUBTFUL_P3,
    LEAGUE_ID,
    MARKET,
    SQUAD_PLAYERS,
    player,
    provider,
)


def test_roster_rows_mark_the_captain_and_the_bench() -> None:
    rows = {c.columns["Player"]: c.columns for c in provider().roster(LEAGUE_ID)}
    assert rows["P8"]["Slot"] == "C"
    assert rows["P3"]["Slot"] == "XI"
    assert rows["P15"]["Slot"] == "BN"
    assert rows["P3"]["Price"] == "£5.0m"


def test_roster_rows_say_who_starts_and_who_sits() -> None:
    lineups = {c.columns["Player"]: c.lineup for c in provider().roster(LEAGUE_ID)}

    assert (lineups["P8"], lineups["P3"], lineups["P15"]) == ("starter", "starter", "bench")


def test_roster_rows_carry_each_players_worth_for_the_gameweek_to_come() -> None:
    """P3 projects 6.0 at home to a difficulty-2 side; P15's club blanks."""
    cards = {c.columns["Player"]: c for c in provider().roster(LEAGUE_ID)}

    assert (cards["P3"].columns["Worth"], cards["P15"].columns["Worth"]) == ("6.6", "0.0")


def test_roster_rows_report_a_doubt() -> None:
    cards = {c.columns["Player"]: c for c in provider(players=DOUBTFUL_P3).roster(LEAGUE_ID)}
    assert cards["P3"].columns["Status"] == "doubtful 50%"
    assert not cards["P3"].ruled_out  # a doubt is flagged, not counted out


def test_roster_rows_say_who_is_ruled_out() -> None:
    players = {**SQUAD_PLAYERS, 3: player(3, "DEF", 6.0, status="i", chance_of_playing=0), **MARKET}
    cards = {c.columns["Player"]: c for c in provider(players=players).roster(LEAGUE_ID)}
    assert cards["P3"].ruled_out


def test_a_flagged_players_row_carries_fpls_expected_return_and_a_fit_one_none() -> None:
    hurt = player(
        3,
        "DEF",
        6.0,
        status="i",
        chance_of_playing=0,
        news="Knee injury - Expected back 28 Nov",
        news_added=datetime(2026, 11, 16, 19, tzinfo=UTC),
    )
    cards = {c.columns["Player"]: c for c in provider(players={**SQUAD_PLAYERS, 3: hurt, **MARKET}).roster(LEAGUE_ID)}

    expected = cards["P3"].expected_return
    assert expected is not None
    assert (expected.day, expected.firm, expected.source, expected.as_of) == (
        date(2026, 11, 28),
        True,
        "FPL",
        date(2026, 11, 16),
    )
    assert cards["P8"].expected_return is None
