"""Tests for pairing the playoff weeks by the league's bracket: `competitions/nfl/bracket.py`.

Four teams from week 14 with a two-week final: the semifinals in week 14, the
final over weeks 15 and 16. Sleeper's matchups keep the regular season's
pairings in those weeks — 1 v 2 and 3 v 4 — and the bracket pairs you, roster 1,
with roster 3, the Rival.
"""

from dataclasses import replace

from support.nfl import FakeSleeper, at_week, nfl_provider

from thefrontoffice.adapters.outbound.competitions.brackets import Spot
from thefrontoffice.adapters.outbound.competitions.nfl import bracket
from thefrontoffice.adapters.outbound.competitions.nfl.rules import TWO_WEEK_FINAL
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    BracketFeed,
    BracketMatch,
    SleeperBracket,
    SleeperMatchup,
    SleeperRoster,
)

SEMIS = SleeperBracket(
    winners=[
        BracketMatch(match=1, round=1, first=1, second=3),
        BracketMatch(match=2, round=1, first=2, second=4),
        BracketMatch(match=3, round=2, first_from=BracketFeed(True, 1), second_from=BracketFeed(True, 2), place=1),
        BracketMatch(match=4, round=2, first_from=BracketFeed(False, 1), second_from=BracketFeed(False, 2), place=3),
    ]
)

SCHEDULED = [
    SleeperMatchup(roster_id=1, matchup_id=1, points=0.0),
    SleeperMatchup(roster_id=2, matchup_id=1, points=0.0),
    SleeperMatchup(roster_id=3, matchup_id=2, points=0.0),
    SleeperMatchup(roster_id=4, matchup_id=2, points=0.0),
]
"""The regular season's pairings, as Sleeper keeps them in the playoff weeks."""


def _playoffs(week: int, drawn: SleeperBracket = SEMIS) -> FakeSleeper:
    client = at_week(week)
    client.league = replace(client.league, playoff_teams=4, playoff_week_start=14, playoff_round_type=TWO_WEEK_FINAL)
    mine, theirs = client.rosters
    client.rosters = [
        mine,
        replace(theirs, owner_id="two"),
        SleeperRoster(roster_id=3, owner_id="user-2", player_ids=["rb2"], starter_ids=["rb2"], wins=4),
        SleeperRoster(roster_id=4, owner_id="four", player_ids=[], starter_ids=[], wins=1),
    ]
    client.matchups = SCHEDULED
    client.bracket = drawn
    return client


FINAL = SleeperBracket(
    winners=[
        BracketMatch(match=1, round=1, first=1, second=4, winner=1, loser=4),
        BracketMatch(match=2, round=1, first=2, second=3, winner=3, loser=2),
        BracketMatch(match=3, round=2, first_from=BracketFeed(True, 1), second_from=BracketFeed(True, 2), place=1),
    ]
)
"""The semifinals played: you against the Rival in the final, over weeks 15 and 16."""


def test_a_playoff_week_plays_the_brackets_opponent_not_the_schedules() -> None:
    nfl = nfl_provider(_playoffs(14))

    summary = nfl.summary("L1")

    assert summary.opponent is not None and summary.opponent.name == "Rival"  # not roster 2, the schedule's
    assert summary.bracket is not None
    assert (summary.bracket.round, summary.bracket.standing) == ("Semifinals", "playing")
    assert nfl.matchup_input("L1") is not None


def test_the_season_rows_name_the_brackets_opponent_and_what_is_still_to_decide() -> None:
    season = nfl_provider(_playoffs(14)).schedule("L1").season

    week14, week15 = (next(row for row in season if row.week == w) for w in (14, 15))
    assert week14.opponent == "Rival"
    assert week15.opponent == ""  # the final waits on this week's result
    assert week15.playoffs


def test_a_bye_is_said_and_not_forecast() -> None:
    drawn = SleeperBracket(
        winners=[
            BracketMatch(match=1, round=1, first=2, second=3),
            BracketMatch(match=2, round=2, first=1, second_from=BracketFeed(True, 1), place=1),
        ]
    )
    nfl = nfl_provider(_playoffs(14, drawn))

    summary = nfl.summary("L1")

    assert summary.opponent is None
    assert summary.bracket is not None and summary.bracket.standing == "bye"
    assert nfl.matchup_input("L1") is None


def test_an_opponent_another_match_decides_is_named_by_both_its_sides_and_not_forecast() -> None:
    drawn = SleeperBracket(
        winners=[
            BracketMatch(match=1, round=1, first=2, second=3),
            BracketMatch(match=2, round=2, first=1, second_from=BracketFeed(True, 1), place=1),
        ]
    )
    nfl = nfl_provider(_playoffs(15, drawn))

    summary = nfl.summary("L1")

    assert summary.opponent is None
    assert summary.bracket is not None and summary.bracket.standing == "awaiting"
    assert "Rival" in summary.bracket.note
    assert nfl.matchup_input("L1") is None


def test_a_two_week_final_is_scored_over_both_weeks() -> None:
    client = _playoffs(17, FINAL)
    client.weekly_matchups = {
        15: [SleeperMatchup(roster_id=1, matchup_id=9, points=100.0), SleeperMatchup(3, 9, points=90.0)],
        16: [SleeperMatchup(roster_id=1, matchup_id=4, points=50.0), SleeperMatchup(3, 4, points=70.0)],
    }

    season = nfl_provider(client).schedule("L1").season

    first, second = (next(row for row in season if row.week == w) for w in (15, 16))
    assert first.opponent == second.opponent == "Rival"
    assert first.outcome is None  # the final is not decided by its first week
    assert (second.result, second.outcome) == ("150.00-160.00", "lost")


def test_the_final_weeks_forecast_carries_what_its_first_week_scored() -> None:
    client = _playoffs(16, FINAL)
    client.weekly_matchups = {
        15: [SleeperMatchup(roster_id=1, matchup_id=9, points=100.0), SleeperMatchup(3, 9, points=90.0)],
    }

    matchup = nfl_provider(client).matchup_input("L1")

    assert matchup is not None
    banked = ([o.floor for o in matchup.mine if not o.remaining], [o.floor for o in matchup.theirs if not o.remaining])
    assert banked == ([100.0], [90.0])


def test_a_bracket_that_will_not_load_pairs_nobody_in_a_playoff_week() -> None:
    client = _playoffs(14)
    client.bracket_error = SleeperAPIError("down")

    summary = nfl_provider(client).summary("L1")

    assert summary.opponent is None
    assert summary.bracket is None


def test_a_regular_season_week_keeps_the_schedules_pairing() -> None:
    client = _playoffs(14)

    assert bracket.paired(SCHEDULED, client.league, SEMIS, 13) == SCHEDULED


def test_a_round_carries_nothing_into_its_first_week() -> None:
    client = _playoffs(14)

    assert bracket.carried(client, client.league, 15) == {}
    assert bracket.carried(client, client.league, 13) == {}


def test_a_round_whose_earlier_week_will_not_load_is_scored_on_its_own_week() -> None:
    client = _playoffs(16)
    client.unloaded_weeks = {15}

    assert bracket.carried(client, client.league, 16) == {}


def test_a_consolation_or_placement_match_says_so_beside_its_opponent() -> None:
    league = _playoffs(14).league
    placement = bracket.described(league, Spot("playing", 4, opponent=2, place=3), 15, {})
    consolation = bracket.described(league, Spot("playing", 1001, opponent=2, consolation=True), 14, {})

    assert placement is not None and placement.note != ""
    assert consolation is not None and consolation.consolation
    assert bracket.described(league, None, 15, {}) is None
