"""Tests for the season played as the league's matchups hold it: `nfl/results.py`, through the provider's port."""

from dataclasses import replace

import pytest
from support.nfl import FakeSleeper, at_week, nfl_provider
from support.stores import FakeReserveLog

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
    assert (lineup.week, lineup.scored, lineup.best, lineup.inferred) == (1, 25, 40, False)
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


def holding(client: FakeSleeper, reserve: list[str], injured: list[str]) -> FakeSleeper:
    """`client` with your roster's slots now: `reserve` in reserve or taxi, `injured` the injured-reserve ones."""
    client.league = replace(client.league, roster_positions=SLOTS)
    client.rosters = [replace(client.rosters[0], reserve_ids=reserve, ir_ids=injured), *client.rosters[1:]]
    # You started the bad back, who scored 3, over the good one, who scored 15.
    client.weekly_matchups = {1: week(25.0, 20.0, ["qb1", "rb2", ""], {"qb1": 22.0, "rb1": 15.0, "rb2": 3.0})}
    return client


def test_a_slot_kept_that_week_is_read_as_fact() -> None:
    reserves = FakeReserveLog({("L1", 1): {"rb1": True}})

    (lineup,) = nfl_provider(holding(at_week(2), [], []), reserves=reserves).season_results("L1").lineups or ()

    assert (lineup.best, lineup.benched, lineup.inferred) == (25, (), False)


def test_a_kept_active_slot_beats_the_injured_reserve_he_is_on_now() -> None:
    reserves = FakeReserveLog({("L1", 1): {"rb1": False}})
    client = holding(at_week(2), ["rb1"], ["rb1"])

    (lineup,) = nfl_provider(client, reserves=reserves).season_results("L1").lineups or ()

    assert (lineup.best, lineup.inferred) == (40, False)


def test_on_injured_reserve_now_he_was_inferred_active_the_week_he_scored() -> None:
    (lineup,) = nfl_provider(holding(at_week(2), ["rb1"], ["rb1"])).season_results("L1").lineups or ()

    assert (lineup.best, lineup.inferred) == (40, True)
    assert [(b.player, b.inferred) for b in lineup.benched] == [("Good RB", True)]


def test_on_the_taxi_squad_now_he_was_inferred_on_it_then() -> None:
    (lineup,) = nfl_provider(holding(at_week(2), ["rb1"], [])).season_results("L1").lineups or ()

    assert (lineup.scored, lineup.best, lineup.benched, lineup.inferred) == (25, 25, (), True)


def test_a_reserve_who_scored_nothing_settles_the_week_either_way() -> None:
    client = holding(at_week(2), ["rb1"], ["rb1"])
    client.weekly_matchups = {1: week(25.0, 20.0, ["qb1", "rb2", ""], {"qb1": 22.0, "rb1": 0.0, "rb2": 3.0})}

    (lineup,) = nfl_provider(client).season_results("L1").lineups or ()

    assert (lineup.best, lineup.inferred) == (25, False)


def test_a_reserve_you_started_that_week_was_active_then() -> None:
    (lineup,) = nfl_provider(holding(at_week(2), ["rb2"], ["rb2"])).season_results("L1").lineups or ()

    assert (lineup.best, lineup.inferred) == (40, False)


def test_a_bench_player_who_scored_nothing_is_inferred_only_where_a_starter_scored_below_it() -> None:
    client = holding(at_week(2), [], [])
    client.league = replace(client.league, roster_positions=["QB", "RB", "BN"])
    # Your back lost 2; the one who sat scored nothing, so whether he could have started turns the best.
    client.weekly_matchups = {1: week(20.0, 20.0, ["qb1", "rb2"], {"qb1": 22.0, "rb1": 0.0, "rb2": -2.0})}

    (lineup,) = nfl_provider(client).season_results("L1").lineups or ()

    assert (lineup.scored, lineup.best, lineup.inferred) == (20, 22, True)


def test_reading_the_league_keeps_this_weeks_slots_for_the_week_to_be_judged_by() -> None:
    reserves = FakeReserveLog()
    client = holding(at_week(3), ["rb1"], ["rb1"])

    nfl_provider(client, reserves=reserves).season_results("L1")

    assert reserves.week("L1", 3) == {"qb1": False, "rb1": True}
