"""Tests for the season played as the league's matchups hold it: `nfl/results.py`, through the provider's port."""

from dataclasses import replace

import pytest
from support.nfl import at_week, nfl_provider

from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import SleeperMatchup

SLOTS = ["QB", "RB", "FLEX", "BN"]


def week(mine_points: float, theirs: float, starters: list[str], scored: dict[str, float]) -> list[SleeperMatchup]:
    return [
        SleeperMatchup(roster_id=1, matchup_id=3, points=mine_points, starters=starters, players_points=scored),
        SleeperMatchup(roster_id=2, matchup_id=3, points=theirs),
    ]


def test_every_week_finished_scores_each_team_beside_whom_it_played() -> None:
    client = at_week(3)
    client.weekly_matchups = {
        1: week(100.0, 90.0, [], {}),
        2: [*week(80.0, 95.0, [], {}), SleeperMatchup(roster_id=3, matchup_id=None, points=70.0)],
    }

    found = nfl_provider(client).season_results("L1")

    assert [w.week for w in found.weeks] == [1, 2]
    scores = {s.team_id: s for s in found.weeks[1].scores}
    assert (scores["1"].points, scores["1"].opponent) == (80.0, "2")
    assert scores["3"].opponent == ""
    assert found.mine == "1" and set(found.names) == {"1", "2"}
    assert found.unit == "pts"


def test_your_lineup_is_set_against_the_best_from_the_players_you_held_by_what_each_scored() -> None:
    client = at_week(2)
    client.league = replace(client.league, roster_positions=SLOTS)
    # You started the bad back, who scored 3, over the good one, who scored 15.
    client.weekly_matchups = {1: week(25.0, 20.0, ["qb1", "rb2", ""], {"qb1": 22.0, "rb1": 15.0, "rb2": 3.0})}

    found = nfl_provider(client).season_results("L1")

    assert found.lineups is not None
    (lineup,) = found.lineups
    assert (lineup.week, lineup.scored, lineup.best) == (1, 25, 40)
    assert [(b.player, b.lost) for b in lineup.benched] == [("Good RB", 15.0)]


def test_a_week_that_would_not_load_fails_the_season_rather_than_reading_as_a_bye() -> None:
    client = at_week(3)
    client.unloaded_weeks = {2}

    with pytest.raises(SleeperAPIError):
        nfl_provider(client).season_results("L1")


def test_the_playoffs_are_left_out() -> None:
    client = at_week(4)
    client.league = replace(client.league, playoff_week_start=2)
    client.weekly_matchups = {1: week(1.0, 2.0, [], {})}

    found = nfl_provider(client).season_results("L1")

    assert [w.week for w in found.weeks] == [1]


def test_a_league_playing_its_median_says_so() -> None:
    client = at_week(2)
    client.league = replace(client.league, median_game=True)
    client.weekly_matchups = {1: week(1.0, 2.0, [], {})}

    assert nfl_provider(client).season_results("L1").median


def test_a_player_in_a_reserve_slot_is_no_start_the_best_lineup_could_have_made() -> None:
    client = at_week(2)
    client.league = replace(client.league, roster_positions=SLOTS)
    client.rosters = [replace(client.rosters[0], reserve_ids=["rb1"]), *client.rosters[1:]]
    client.weekly_matchups = {1: week(25.0, 20.0, ["qb1", "rb2", ""], {"qb1": 22.0, "rb1": 15.0, "rb2": 3.0})}

    (lineup,) = nfl_provider(client).season_results("L1").lineups or ()

    assert (lineup.scored, lineup.best, lineup.benched) == (25, 25, ())


def test_a_reserve_you_started_that_week_was_active_then() -> None:
    client = at_week(2)
    client.league = replace(client.league, roster_positions=SLOTS)
    client.rosters = [replace(client.rosters[0], reserve_ids=["rb2"]), *client.rosters[1:]]
    client.weekly_matchups = {1: week(25.0, 20.0, ["qb1", "rb2", ""], {"qb1": 22.0, "rb1": 15.0, "rb2": 3.0})}

    (lineup,) = nfl_provider(client).season_results("L1").lineups or ()

    assert lineup.best == 40
