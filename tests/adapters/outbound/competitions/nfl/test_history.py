"""Tests for a player's season in the league: `nfl/history.py`."""

import re
from dataclasses import replace
from datetime import UTC, datetime

from support.nfl import FakeSleeper, league_client, nfl_provider

from thefrontoffice.adapters.outbound.competitions.nfl.history import FREE_AGENT
from thefrontoffice.adapters.outbound.platforms.sleeper.types import DraftPick, SleeperMatchup, Transaction
from thefrontoffice.domain.models import ActivityRow, PlayerDetail


def _detail(client: FakeSleeper, player_id: str) -> PlayerDetail:
    return nfl_provider(client).player("L1", player_id)


def _history(client: FakeSleeper, player_id: str) -> list[str]:
    """The draft line under the History tab."""
    [group] = [g for g in _detail(client, player_id).groups if g.tab == "History"]
    return [s.value for s in group.stats]


def _moves(client: FakeSleeper, player_id: str) -> list[ActivityRow]:
    return _detail(client, player_id).moves


def _drafted(client: FakeSleeper) -> FakeSleeper:
    client.league = replace(client.league, draft_id="D1", total_rosters=12)
    client.draft_picks = [DraftPick(player_id="qb1", roster_id=2, round=3, pick_no=31)]
    return client


def test_the_drawer_says_whose_roster_he_is_on() -> None:
    client = league_client()

    assert _detail(client, "qb1").owner == "Me"
    assert _detail(client, "rb2").owner != _detail(client, "qb1").owner
    assert _detail(client, "wr9").owner == FREE_AGENT
    assert [_detail(client, pid).available for pid in ("qb1", "rb2", "wr9")] == [False, False, True]
    assert [_detail(client, pid).owner_id for pid in ("qb1", "wr9")] == ["1", ""]


def test_his_draft_pick_is_placed_in_its_round_and_names_who_made_it() -> None:
    """Sleeper numbers picks across the whole draft: the 31st of a 12-team draft is round 3's 7th."""
    client = _drafted(league_client())
    [drafted] = _history(client, "qb1")

    by = _detail(client, "rb2").owner  # roster 2's, who made the pick
    assert by in drafted
    assert [int(n) for n in re.findall(r"\d+", drafted.replace(by, ""))] == [3, 7, 31]  # round, pick in it, overall


def test_a_player_the_draft_passed_over_reads_as_undrafted() -> None:
    assert _history(_drafted(league_client()), "rb1") == ["Undrafted"]


def test_each_move_is_the_leagues_own_activity_row_oldest_first() -> None:
    client = league_client(
        transactions={
            1: [Transaction(kind="free_agent", roster_ids=[2], adds={"qb1": 2}, drops={}, when=1)],
            2: [Transaction(kind="trade", roster_ids=[1, 2], adds={"qb1": 1}, drops={"qb1": 2}, when=3)],
            3: [Transaction(kind="waiver", roster_ids=[2], adds={}, drops={"rb1": 2}, when=4, bid=7)],
        }
    )
    client.week = 3
    moves = _moves(client, "qb1")

    assert [m.what for m in moves] == ["Free agent", "Trade"]
    assert "↔" in moves[1].who  # both sides, as Activity names them
    assert {m.player_id for m in moves[1].moves} == {"qb1"}


def test_a_claim_carries_its_bid_and_a_drop_names_who_let_him_go() -> None:
    client = league_client(
        transactions={
            1: [Transaction(kind="waiver", roster_ids=[1], adds={"rb1": 1}, drops={"rb2": 1}, when=1, bid=12)]
        }
    )
    client.week = 1

    [claim] = _moves(client, "rb1")
    assert claim.bid == "$12"
    assert claim.bid_value is None  # the league keeps no waiver budget, so no blind bid decided it
    [drop] = _moves(client, "rb2")
    assert drop.who == "Me"


def test_a_week_that_will_not_load_is_left_out_rather_than_failing_the_drawer() -> None:
    client = league_client(
        transactions={2: [Transaction(kind="free_agent", roster_ids=[1], adds={"qb1": 1}, drops={}, when=2)]}
    )
    client.week = 2
    client.unloaded_weeks = {1}
    detail = _detail(client, "qb1")

    assert len(detail.moves) == 1
    assert detail.moves_tab in detail.tabs


def test_a_player_is_found_by_part_of_his_name_with_position_club_and_owner() -> None:
    found = nfl_provider(league_client()).search_players("L1", "star")

    assert [ref.player_id for ref in found] == ["qb1"]
    assert found[0].detail.endswith("Me")


def test_an_empty_search_finds_nobody() -> None:
    assert nfl_provider(league_client()).search_players("L1", "  ") == []


# ── your trades ─────────────────────────────────────────────────────────


def _traded() -> FakeSleeper:
    """Week 4: in week 2 you gave RB1 for their QB9; week 3 is played, week 4 under way."""
    trade = Transaction(kind="trade", roster_ids=[1, 2], adds={"qb9": 1, "rb1": 2}, drops={}, when=1_763_000_000_000)
    pickup = Transaction(kind="free_agent", roster_ids=[1], adds={"wr9": 1}, drops={}, when=1_763_000_000_001)
    client = league_client(transactions={2: [trade, pickup]})
    client.week = 4
    client.weekly_matchups = {
        2: [SleeperMatchup(roster_id=1, matchup_id=1, players_points={"rb1": 30.0})],
        3: [
            SleeperMatchup(roster_id=1, matchup_id=1, players_points={"qb9": 21.0}),
            SleeperMatchup(roster_id=2, matchup_id=1, players_points={"rb1": 9.0}),
        ],
        4: [SleeperMatchup(roster_id=1, matchup_id=1, players_points={"qb9": 4.5})],
    }
    return client


def test_a_trade_you_made_is_logged_with_both_sides_points_in_the_weeks_since() -> None:
    [trade] = nfl_provider(_traded()).trades_made("L1").trades

    assert (trade.team_id, trade.gave.player_ids, trade.got.player_ids) == ("2", ["rb1"], ["qb9"])
    assert (trade.got.scored, trade.got.games) == (25.5, 2)
    # Week 2's 30 points were his before the trade went through.
    assert (trade.gave.scored, trade.gave.games) == (9.0, 1)
    assert trade.when.tzinfo is not None and trade.verdict is None


def test_a_trade_between_two_other_teams_is_not_yours_to_log() -> None:
    client = league_client(
        transactions={2: [Transaction(kind="trade", roster_ids=[2, 3], adds={"rb2": 3}, drops={}, when=1)]}
    )

    assert nfl_provider(client).trades_made("L1").trades == []


def test_the_move_log_is_the_whole_seasons_activity_oldest_first_with_every_team() -> None:
    claim = Transaction(kind="waiver", roster_ids=[2], adds={"wr9": 2}, drops={}, when=1_763_000_000_000, bid=9)
    client = league_client(
        transactions={
            1: [Transaction(kind="free_agent", roster_ids=[1], adds={"rb1": 1}, drops={}, when=1_762_000_000_000)],
            3: [claim, Transaction(kind="commissioner", roster_ids=[3], adds={"te9": 3}, drops={}, when=1)],
        }
    )
    client.week = 3
    client.unloaded_weeks = {2}
    client.league = replace(client.league, waiver_budget=100)

    log = nfl_provider(client).move_log("L1")

    assert log.weeks == 3
    assert [m.what for m in log.moves] == ["Free agent", "Waiver"]
    assert log.moves[0].bid_value is None  # a free-agent add, which no bid decided
    assert (log.moves[1].bid_value, log.moves[1].at) == (9, datetime(2025, 11, 13, 2, 13, 20, tzinfo=UTC))
    assert [m.team_id for m in log.moves[1].moves] == ["2"]  # the roster, as a table row addresses it
    assert [t.name for t in log.teams if t.is_mine] == ["Me"] and len(log.teams) == len(client.rosters)
    assert {t.team_id for t in log.teams} == {str(r.roster_id) for r in client.rosters}
