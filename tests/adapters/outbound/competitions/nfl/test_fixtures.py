"""Tests for a club's weeks left and how each opponent defends a position: `nfl/fixtures.py`."""

from collections.abc import Sequence

import pytest
from support.nfl import SLEEPER_USER_ID, game_line, sched, week_of

from thefrontoffice.adapters.outbound.competitions.matchups import MATCHUP_SWING, Matchup
from thefrontoffice.adapters.outbound.competitions.nfl.fixtures import Fixture, Fixtures, outlook
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame, SleeperLeague, SleeperRoster

LEAGUE = SleeperLeague(
    league_id="L1",
    name="Sunday Money",
    season="2026",
    total_rosters=4,
    scoring_format="pts_ppr",
    roster_positions=["RB", "DEF", "BN"],
    playoff_week_start=15,
    playoff_teams=4,
)
"""Two one-week rounds from week 15: the season ends in week 16."""

SCHEDULE = [
    sched(13, "2026-12-06", "BUF", "NYJ"),
    sched(14, "2026-12-13", "KC", "MIA"),
    sched(15, "2026-12-20", "MIA", "BUF"),
    sched(16, "2026-12-27", "BUF", "KC"),
    sched(17, "2027-01-03", "NYJ", "BUF"),
]
"""Buffalo at home in 13, on bye in 14, away in 15 and home in 16; week 17 is past the league's final."""

LINES = [
    # Miami gives running backs 20 a game, Kansas City 10, the Jets 5.
    *(game_line(f"m{w}", w, position="RB", team="NE", opponent="MIA", pts_ppr=20.0) for w in (1, 2)),
    *(game_line(f"k{w}", w, position="RB", team="LV", opponent="KC", pts_ppr=10.0) for w in (1, 2)),
    *(game_line(f"j{w}", w, position="RB", team="DEN", opponent="NYJ", pts_ppr=5.0) for w in (1, 2)),
]


def _fixtures(schedule: Sequence[ScheduledGame] = SCHEDULE, week: int = 13) -> Fixtures:
    roster = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=[], starter_ids=[])
    state = week_of(LEAGUE, roster, [], {}, week=week, lines=LINES)
    games: dict[int, list[Game]] = {}
    for game in schedule:
        games.setdefault(game.week, []).append(game)
    return Fixtures(state, games)


def test_a_clubs_weeks_run_from_this_one_through_the_leagues_final_each_saying_where_and_whom() -> None:
    weeks = _fixtures().of("BUF", "RB")

    assert [(f.week, f.versus) for f in weeks] == [(13, "vs NYJ"), (14, "bye"), (15, "@ MIA"), (16, "vs KC")]


def test_the_fantasy_playoff_weeks_are_marked() -> None:
    assert [f.week for f in _fixtures().of("BUF", "RB") if f.playoffs] == [15, 16]
    assert [f.week for f in _fixtures().playoffs("BUF", "RB")] == [15, 16]


def test_each_opponents_figure_is_its_own_record_though_it_plays_nobody_this_week() -> None:
    """Miami has no game in week 13; its week-15 figure is still what it gives running backs."""
    [miami] = [f for f in _fixtures().of("BUF", "RB") if f.opponent == "MIA"]

    assert miami.matchup is not None
    assert miami.matchup.allowed == 20.0
    assert miami.matchup.rank == 1


def test_a_bye_has_no_matchup() -> None:
    [bye] = [f for f in _fixtures().of("BUF", "RB") if f.week == 14]

    assert (bye.opponent, bye.matchup) == ("", None)


def test_a_week_the_schedule_lists_no_games_for_is_left_out_rather_than_called_a_bye() -> None:
    schedule = [game for game in SCHEDULE if game.week != 14]

    assert [f.week for f in _fixtures(schedule).of("BUF", "RB")] == [13, 15, 16]


def test_a_player_on_no_club_has_no_weeks() -> None:
    assert _fixtures().of("", "RB") == []


def test_no_week_is_left_once_the_leagues_final_is_past() -> None:
    assert _fixtures(week=17).of("BUF", "RB") == []


def _week(opponent: str, rank: int = 1, defenses: int = 3) -> Fixture:
    matchup = (
        Matchup(opponent=opponent, position="RB", allowed=10.0, rank=rank, defenses=defenses) if opponent else None
    )
    return Fixture(week=15, opponent=opponent, home=True, playoffs=True, matchup=matchup)


def test_the_outlook_is_kindest_against_the_softest_defenses() -> None:
    assert outlook([_week("MIA", rank=1)]) == pytest.approx(1 + MATCHUP_SWING)
    assert outlook([_week("NYJ", rank=3)]) == pytest.approx(1 - MATCHUP_SWING)


def test_a_bye_counts_nought_in_the_outlook() -> None:
    assert outlook([_week("MIA", rank=1), _week("")]) == pytest.approx((1 + MATCHUP_SWING) / 2)


def test_a_game_against_a_defense_with_no_record_counts_even() -> None:
    unrecorded = Fixture(week=15, opponent="KC", home=True, playoffs=True, matchup=None)

    assert outlook([unrecorded]) == 1.0


def test_no_weeks_have_no_outlook() -> None:
    assert outlook([]) is None
