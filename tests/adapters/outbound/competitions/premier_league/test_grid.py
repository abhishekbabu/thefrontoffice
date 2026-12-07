"""Tests for FPL's fixture ticker as a schedule grid: `premier_league/grid.py` and `FPLProvider.schedule_grid`."""

from datetime import UTC, datetime

import pytest
from support.fpl import SQUAD_PLAYERS, player, provider

from thefrontoffice.adapters.outbound.competitions.premier_league import grid
from thefrontoffice.adapters.outbound.platforms.fpl.types import Club, Fixture, Gameweek
from thefrontoffice.domain.errors import NotFoundError

GAMEWEEKS = [Gameweek(id=i, name=f"Gameweek {i}", deadline=datetime(2026, 12, i, tzinfo=UTC)) for i in (16, 17, 18)]

FIXTURES = [
    # GW16: ARS host LIV (hard for ARS, 4; middling for LIV, 3).
    Fixture(event=16, home="ARS", away="LIV", home_difficulty=4, away_difficulty=3),
    # GW17: MCI play twice, ARS and LIV blank.
    Fixture(event=17, home="MCI", away="TOT", home_difficulty=2, away_difficulty=5),
    Fixture(event=17, home="BOU", away="MCI", home_difficulty=4, away_difficulty=1),
    # GW18: LIV at ARS; a match of another gameweek is left out.
    Fixture(event=18, home="LIV", away="ARS", home_difficulty=2, away_difficulty=5),
    Fixture(event=30, home="ARS", away="TOT", home_difficulty=2, away_difficulty=2),
]

CLUBS = ["ARS", "BOU", "LIV", "MCI", "TOT", "WOL"]


def test_a_ticker_has_a_column_per_gameweek_and_a_row_per_club_playing_or_not() -> None:
    ticker = grid.ticker(GAMEWEEKS, FIXTURES, CLUBS)

    assert [(p.key, p.label) for p in ticker.periods] == [("16", "GW16"), ("17", "GW17"), ("18", "GW18")]
    assert [r.club for r in ticker.rows] == CLUBS
    assert (ticker.period, ticker.numbered, ticker.idle, ticker.positions) == ("gameweek", True, "blank", [])
    assert [f.label for f in ticker.figures] == ["Σ", "Blank", "×2"]
    wol = next(r for r in ticker.rows if r.club == "WOL")
    assert wol.games == [[], [], []]


def test_each_match_carries_fpls_difficulty_for_the_side_playing_it_a_double_each_rated_apart() -> None:
    ticker = grid.ticker(GAMEWEEKS, FIXTURES, CLUBS)
    ars = next(r for r in ticker.rows if r.club == "ARS")
    mci = next(r for r in ticker.rows if r.club == "MCI")

    [home] = ars.games[0]
    assert (home.opponent, home.home, home.strength[0].rank, home.strength[0].scale) == ("LIV", True, 4, 5)
    assert [(g.opponent, g.home, g.strength[0].rank) for g in mci.games[1]] == [("TOT", True, 2), ("BOU", False, 1)]


@pytest.mark.parametrize(
    ("difficulty", "tone"), [(1, "good"), (2, "good"), (3, "neutral"), (4, "warning"), (5, "warning")]
)
def test_a_difficulty_is_toned_as_fpl_colours_it(difficulty: int, tone: str) -> None:
    [strength] = grid.strength(difficulty)

    assert (strength.tone, strength.detail) == (tone, f"FDR {difficulty}")


def test_an_unrated_match_carries_no_strength() -> None:
    assert grid.strength(0) == []


def test_a_row_sums_its_difficulty_and_counts_its_blanks_and_doubles() -> None:
    ticker = grid.ticker(GAMEWEEKS, FIXTURES, CLUBS)
    figures = {r.club: r.figures for r in ticker.rows}

    assert figures["ARS"] == {"Σ": 9, "Blank": 1, "×2": 0}
    assert figures["MCI"] == {"Σ": 3, "Blank": 2, "×2": 1}


def test_the_squads_clubs_are_marked_with_how_many_players_each_side_has_on_them() -> None:
    squads = (
        [player(1, "GKP", 4.0, team="ARS"), player(2, "MID", 5.0, team="ARS")],
        [player(3, "FWD", 6.0, team="MCI")],
    )

    ticker = grid.ticker(GAMEWEEKS, FIXTURES, CLUBS, squads)
    held = {r.club: (r.yours, r.theirs) for r in ticker.rows}

    assert (held["ARS"], held["MCI"], held["TOT"]) == ((2, 0), (0, 1), (0, 0))


def test_the_provider_shows_six_gameweeks_from_the_one_asked_with_your_squads_clubs() -> None:
    found = provider(
        season_fixtures=[Fixture(event=10, home="ARS", away="TOT", home_difficulty=2, away_difficulty=4)],
        clubs=[Club(short_name="ARS", name="Arsenal", code=3), Club(short_name="TOT", name="Spurs", code=6)],
    ).schedule_grid("900", 10)

    assert [p.label for p in found.periods] == ["GW10", "GW11", "GW12", "GW13", "GW14", "GW15"]
    ars = next(r for r in found.rows if r.club == "ARS")
    assert ars.games[0][0].opponent == "TOT"
    assert ars.yours == sum(1 for p in SQUAD_PLAYERS.values() if p.team == "ARS")


def test_the_provider_opens_on_the_gameweek_in_focus_and_refuses_one_outside_the_season() -> None:
    found = provider().schedule_grid("900")

    assert found.periods and found.periods[0].key.isdigit()
    with pytest.raises(NotFoundError):
        provider().schedule_grid("900", 99)
