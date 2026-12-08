"""Tests for how a football league's managers see its players: `nfl/perceived.py`."""

import logging
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from support.logs import capture_logs
from support.nfl import FakeSleeper, game_line, proj, week_of
from support.stores import FakeRankLog

from thefrontoffice.adapters.outbound.competitions.injuries import PlayerInjuries
from thefrontoffice.adapters.outbound.competitions.nfl import perceived
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.competitions.perceived import REPORT_PREFIX, Reported
from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    DraftPick,
    NFLGameLine,
    PlayerMeta,
    ScoringFormat,
    SleeperLeague,
    SleeperMatchup,
    SleeperRoster,
    Transaction,
)

LEAGUE = SleeperLeague(
    league_id="L1",
    name="Sunday Money",
    season="2026",
    total_rosters=2,
    scoring_format="pts_ppr",
    roster_positions=["QB", "RB", "WR", "FLEX", "BN", "BN"],
    draft_id="D26",
)

PLAYERS = {
    pid: PlayerMeta(player_id=pid, name=pid, position=position)
    for pid, position in {
        "qb1": "QB",
        "qb2": "QB",
        "rb1": "RB",
        "rb2": "RB",
        "wr1": "WR",
        "wr2": "WR",
        "wr3": "WR",
    }.items()
}


def _pick(pid: str, pick_no: int, *, keeper: bool = False, amount: int = 0, rookie: bool = False) -> DraftPick:
    return DraftPick(player_id=pid, roster_id=1, round=1, pick_no=pick_no, keeper=keeper, amount=amount, rookie=rookie)


# ── which ADP ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("scoring", "slots", "dynasty", "kind"),
    [
        ("pts_ppr", ["QB", "RB", "FLEX"], False, "ppr"),
        ("pts_half_ppr", ["QB", "RB"], False, "half_ppr"),
        ("pts_std", ["QB", "RB"], False, "std"),
        ("pts_ppr", ["QB", "SUPER_FLEX"], False, "2qb"),
        ("pts_half_ppr", ["QB", "RB"], True, "dynasty_half_ppr"),
        ("pts_ppr", ["QB", "QB"], True, "dynasty_2qb"),
    ],
)
def test_the_adp_read_is_the_one_drafts_like_this_leagues_make(
    scoring: ScoringFormat, slots: list[str], dynasty: bool, kind: str
) -> None:
    league = replace(LEAGUE, scoring_format=scoring, roster_positions=slots, dynasty=dynasty)
    assert perceived.adp_kind(league) == kind


def test_adp_is_read_for_this_leagues_kind_and_none_where_it_will_not_load() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.adp = {"rb1": {"ppr": 3.5, "std": 6.6}, "k1": {"std": 140.0}}
    assert perceived.adp(client, LEAGUE) == {"rb1": 3.5}

    client.adp_error = SleeperAPIError("down")
    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        assert perceived.adp(client, LEAGUE) == {}
    assert logs.at(logging.WARNING)


# ── the league's own drafts ─────────────────────────────────────────────


def test_a_draft_places_each_player_at_his_pick_and_a_keeper_nowhere() -> None:
    """A keeper's slot is what he cost, not where the pool would have taken him."""
    order = perceived.draft_order([_pick("rb1", 1), _pick("wr1", 2, keeper=True), _pick("qb1", 3)])
    assert order == {"rb1": 1.0, "qb1": 3.0}


def test_an_auction_places_each_player_by_what_was_paid_for_him() -> None:
    order = perceived.draft_order([_pick("wr1", 1, amount=12), _pick("rb1", 2, amount=60), _pick("qb1", 3, amount=30)])
    assert order == {"rb1": 1.0, "qb1": 2.0, "wr1": 3.0}


def test_a_rookie_draft_prices_nobody_against_the_pool() -> None:
    assert perceived.draft_order([_pick("rb1", 1, rookie=True), _pick("wr1", 2, rookie=True)]) == {}


def test_a_keeper_league_reads_back_to_the_draft_that_took_a_kept_player_from_the_pool() -> None:
    league = replace(LEAGUE, previous_league_id="L25")
    client = FakeSleeper(league=league)
    client.past_leagues = {"L25": replace(LEAGUE, league_id="L25", season="2025", draft_id="D25")}
    client.drafts = {
        "D26": [_pick("wr1", 1, keeper=True), _pick("rb1", 2)],
        "D25": [_pick("wr1", 3), _pick("rb1", 9)],
    }

    assert perceived.drafted(client, league).places == {"rb1": 2.0, "wr1": 3.0}


def test_a_last_season_that_will_not_load_leaves_this_seasons_draft() -> None:
    league = replace(LEAGUE, previous_league_id="gone")
    client = FakeSleeper(league=league)
    client.draft_picks = [_pick("rb1", 2)]

    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        assert perceived.drafted(client, league).places == {"rb1": 2.0}
    assert logs.at(logging.WARNING)


def test_a_draft_that_will_not_load_is_left_out() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.draft_error = SleeperAPIError("down")

    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        assert perceived.drafted(client, LEAGUE).places == {}
    assert logs.at(logging.WARNING)


# ── a season read as a draft slot ───────────────────────────────────────


def test_a_season_is_priced_as_drafts_price_the_same_place_at_his_position() -> None:
    """The top quarterback outscores every receiver, but drafts take receivers first: so do his managers."""
    points = {"qb1": 300.0, "qb2": 250.0, "wr1": 200.0, "wr2": 220.0}
    reference = {"wr1": 2.0, "wr2": 5.0, "qb1": 30.0, "qb2": 40.0}

    assert perceived.slotted(points, {pid: m.position for pid, m in PLAYERS.items()}, reference) == {
        "qb1": 30.0,
        "qb2": 40.0,
        "wr2": 2.0,
        "wr1": 5.0,
    }


def test_a_player_deeper_than_drafts_reach_at_his_position_or_scoreless_has_no_place() -> None:
    points = {"wr1": 100.0, "wr2": 90.0, "wr3": 0.0}
    positions = {pid: m.position for pid, m in PLAYERS.items()}

    assert perceived.slotted(points, positions, {"wr1": 4.0}) == {"wr1": 4.0}


def test_without_any_draft_to_read_a_season_is_ranked_overall() -> None:
    assert perceived.slotted({"qb1": 300.0, "wr1": 200.0}, {}, {}) == {"qb1": 1.0, "wr1": 2.0}


def test_points_are_summed_over_the_weeks_played_or_those_before_one() -> None:
    by_week = {1: {"wr1": 10.0}, 2: {"wr1": 5.0, "rb1": 7.0}}
    assert perceived.through(by_week) == {"wr1": 15.0, "rb1": 7.0}
    assert perceived.through(by_week, before=2) == {"wr1": 10.0}


def test_the_rest_of_the_season_is_his_projections_summed_over_the_weeks_asked() -> None:
    projections = {14: {"wr1": proj("wr1", "wr1", "WR", 12.0)}, 15: {"wr1": proj("wr1", "wr1", "WR", 8.0)}}
    assert perceived.rest_of_season(projections, [14, 15, 16]) == {"wr1": 20.0}


# ── the median, and players missing signals ─────────────────────────────


def test_a_rank_is_the_median_of_the_signals_he_has_and_none_without_any() -> None:
    """Undrafted and without an ADP, a waiver find is read on his season and his projections alone."""
    draft, adp, season, ahead = {"rb1": 10.0}, {"rb1": 12.0}, {"rb1": 40.0, "wr3": 30.0}, {"rb1": 50.0, "wr3": 20.0}

    assert perceived.ranked({"rb1", "wr3", "qb2"}, draft, adp, season, ahead) == {"rb1": 26.0, "wr3": 25.0}


# ── the league, read whole ──────────────────────────────────────────────


def _week(week: int = 9) -> Week:
    mine = SleeperRoster(roster_id=1, owner_id="me", player_ids=["qb1", "rb1", "wr1"], starter_ids=[])
    theirs = SleeperRoster(roster_id=2, owner_id="them", player_ids=["qb2", "rb2", "wr2", "wr3"], starter_ids=[])
    state = week_of(LEAGUE, mine, [], PLAYERS, week=week)
    return replace(state, rosters=[mine, theirs], is_regular_season=True)


def test_completed_trades_are_each_side_as_one_team_gave_it_with_the_week_it_went_through() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.transactions = {
        3: [
            Transaction(kind="trade", roster_ids=[1, 2], adds={"wr2": 1, "rb1": 2, "qb1": 2}, drops={}),
            Transaction(kind="waiver", roster_ids=[1], adds={"wr3": 1}, drops={}),
            # Draft picks for a player: one side has nobody to price.
            Transaction(kind="trade", roster_ids=[1, 2], adds={"rb2": 1}, drops={}),
        ]
    }
    client.unloaded_weeks = {5}

    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        found = perceived.completed(client, _week())
    assert [(trade.sides, trade.week) for trade in found] == [((("wr2",), ("rb1", "qb1")), 3)]
    assert logs.at(logging.WARNING)


def test_the_league_is_ranked_on_its_draft_adp_season_and_projections_with_its_trades() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.draft_picks = [_pick("rb1", 1), _pick("wr1", 2), _pick("qb1", 3), _pick("rb2", 4), _pick("wr2", 5)]
    client.adp = {"rb1": {"ppr": 2.0}, "wr1": {"ppr": 4.0}, "qb1": {"ppr": 8.0}, "wr2": {"ppr": 10.0}}
    # The undrafted third receiver has outscored them all: the first receiver's place at his position.
    client.game_lines = [
        game_line("wr3", 1, position="WR", pts_ppr=30.0),
        game_line("wr1", 1, position="WR", pts_ppr=20.0),
        game_line("rb1", 1, position="RB", pts_ppr=25.0),
    ]
    client.transactions = {2: [Transaction(kind="trade", roster_ids=[1, 2], adds={"wr2": 1, "rb2": 2}, drops={})]}
    state = _week(week=3)
    projections = {4: {"wr3": proj("wr3", "wr3", "WR", 15.0), "wr1": proj("wr1", "wr1", "WR", 12.0)}}

    seen = perceived.perceived(client, state, projections, [4])

    assert seen.ranks["wr3"] == 4.0  # the first receiver's ADP, twice over
    assert seen.ranks["rb1"] == 2.0  # 1st in this draft; 2nd in drafts, the slot the first back goes at
    assert "qb2" not in seen.ranks
    assert seen.rostered == LEAGUE.roster_spots * LEAGUE.total_rosters
    assert seen.completed == ((("wr2",), ("rb2",)),)
    assert seen.weeks_left == 1


def test_a_completed_trade_is_priced_on_the_season_up_to_its_week() -> None:
    """A receiver who broke out after a trade was not a star to the managers who made it."""
    client = FakeSleeper(league=LEAGUE)
    client.adp = {"wr1": {"ppr": 4.0}, "wr2": {"ppr": 40.0}}
    client.game_lines = [
        game_line("wr1", 1, position="WR", pts_ppr=20.0),
        game_line("wr2", 1, position="WR", pts_ppr=5.0),
        game_line("wr2", 3, position="WR", pts_ppr=50.0),
    ]
    client.transactions = {2: [Transaction(kind="trade", roster_ids=[1, 2], adds={"wr2": 1, "rb2": 2}, drops={})]}

    seen = perceived.perceived(client, _week(week=4), {}, [])

    assert seen.completed_ranks == ({"wr2": 40.0},)  # ADP 40, and the second receiver up to week 2
    assert seen.ranks["wr2"] == 22.0  # today: ADP 40, and the first receiver's slot since


def test_an_auction_says_what_it_paid_for_each_player_it_took_from_the_pool() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.draft_picks = [
        _pick("wr1", 1, amount=12),
        _pick("rb1", 2, amount=60),
        _pick("qb1", 3, amount=30, keeper=True),
    ]
    assert perceived.drafted(client, LEAGUE).prices == (60.0, 12.0)

    client.draft_picks = [_pick("wr1", 1)]
    assert perceived.drafted(client, LEAGUE).prices == ()


def test_read_on_its_own_the_market_is_ranked_on_the_projections_of_every_week_left() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.weekly_projections = {16: {"wr3": proj("wr3", "wr3", "WR", 30.0)}}
    client.unloaded_weeks = {17}

    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        seen = perceived.today(client, _week(week=14))
    assert seen.ranks["wr3"] == 1.0  # the only receiver projected, ranked overall with no draft to slot him by
    assert seen.weeks_left == len(range(15, perceived.season_end(LEAGUE) + 1))
    assert logs.at(logging.WARNING)


# ── each day's ADP, and the evidence the weights are fit on ───────────────

TRADED_ON = date(2026, 9, 24)
TRADED_AT_UTC = datetime(2026, 9, 24, 20, tzinfo=UTC)
TRADED_AT = int(TRADED_AT_UTC.timestamp() * 1000)


def test_todays_adp_is_kept_once_a_day_for_the_trades_still_to_come() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.adp = {"rb1": {"ppr": 3.5}}
    log = FakeRankLog()

    perceived.adp(client, LEAGUE, log, TRADED_ON)
    client.adp = {"rb1": {"ppr": 9.0}}
    perceived.adp(client, LEAGUE, log, TRADED_ON)

    assert log.kept == {(perceived.adp_key(LEAGUE), TRADED_ON): {"rb1": [3.5]}}
    assert perceived.adp_key(LEAGUE) == "adp:2026:ppr"


def test_a_trades_adp_is_the_one_kept_on_its_day_else_todays() -> None:
    log = FakeRankLog({(perceived.adp_key(LEAGUE), TRADED_ON - timedelta(days=1)): {"rb1": [3.5]}})
    today = {"rb1": 9.0}

    assert perceived.adp_on(log, LEAGUE, TRADED_ON, today) == {"rb1": 3.5}
    assert perceived.adp_on(log, LEAGUE, TRADED_ON + timedelta(days=10), today) == today
    assert perceived.adp_on(log, LEAGUE, None, today) == today


def _trading_week(week: int = 4) -> tuple[FakeSleeper, Week]:
    """Roster 1 gives wr1 for roster 2's rb2 on TRADED_ON, in week 3; each roster as it ended week 2."""
    client = FakeSleeper(league=LEAGUE)
    client.transactions = {
        3: [Transaction(kind="trade", roster_ids=[1, 2], adds={"wr1": 2, "rb2": 1}, drops={}, when=TRADED_AT)]
    }
    client.weekly_matchups = {
        2: [
            SleeperMatchup(roster_id=1, matchup_id=1, players_points={"qb1": 20.0, "rb1": 10.0, "wr1": 14.0}),
            SleeperMatchup(roster_id=2, matchup_id=1, players_points={"qb2": 18.0, "rb2": 12.0, "wr2": 9.0}),
        ]
    }
    client.adp = {"wr1": {"ppr": 30.0}, "rb2": {"ppr": 20.0}, "wr2": {"ppr": 60.0}}
    client.game_lines = [
        game_line("wr1", 1, position="WR", pts_ppr=20.0),
        game_line("wr1", 2, position="WR", pts_ppr=4.0),
        game_line("wr2", 2, position="WR", pts_ppr=30.0),
        game_line("rb2", 2, position="RB", pts_ppr=12.0),
    ]
    state = replace(_week(week=week), players={**PLAYERS, "wr1": replace(PLAYERS["wr1"], name="Al Wide", age=23)})
    return client, state


def test_a_completed_trade_carries_its_day_and_the_rosters_giving_each_side() -> None:
    client, state = _trading_week()

    [trade] = perceived.completed(client, state)

    assert trade.sides == (("wr1",), ("rb2",)) and trade.week == 3
    assert trade.day == TRADED_ON and trade.teams == ("1", "2")


def test_a_trade_is_priced_on_the_adp_kept_on_its_day() -> None:
    client, state = _trading_week()
    log = FakeRankLog({(perceived.adp_key(LEAGUE), TRADED_ON): {"wr1": [80.0], "rb2": [20.0]}})

    seen = perceived.perceived(client, state, {}, [], log=log, today=TRADED_ON + timedelta(days=30))

    assert seen.completed_ranks[0]["wr1"] == 70.0  # its day's ADP of 80, not today's 30, and the second receiver's 60
    assert (perceived.adp_key(LEAGUE), TRADED_ON + timedelta(days=30)) in log.kept


def test_a_past_trade_carries_both_rosters_as_the_week_before_it_ended_each_player_ranked_and_weighed() -> None:
    client, state = _trading_week()

    seen = perceived.perceived(client, state, {}, [])

    [past] = seen.history
    assert past.sides == (("wr1",), ("rb2",)) and past.teams == ("1", "2") and past.accepted
    assert past.rosters == (("qb1", "rb1", "wr1"), ("qb2", "rb2", "wr2"))
    assert past.ranks["wr2"] == 45.0  # the first receiver's slot by week 2, 30, and his ADP of 60
    assert past.factors["wr1"].age == 23 and past.factors["wr1"].name == "Wide"
    assert past.factors["wr2"].form_rank == 30.0 and past.factors["wr1"].form_rank == 60.0
    assert past.weeks_left == perceived.season_end(LEAGUE) - 2


def test_a_trade_in_the_first_week_or_whose_rosters_will_not_load_is_no_evidence() -> None:
    client, state = _trading_week()
    client.unloaded_weeks = {2}
    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        assert perceived.perceived(client, state, {}, []).history == ()
    assert logs.at(logging.WARNING)

    client, state = _trading_week()
    client.transactions = {1: client.transactions[3]}
    assert perceived.perceived(client, state, {}, []).history == ()


def test_a_renewed_league_reads_each_earlier_season_its_trades_priced_on_their_weeks() -> None:
    client, state = _trading_week(week=2)  # this season's trade is still to come
    last = replace(LEAGUE, league_id="L25", season="2025", draft_id="D25", renews="L24")
    client.past_leagues = {"L25": last}
    client.drafts = {"D25": [_pick("rb2", 1), _pick("wr1", 40)]}
    client.last_season_lines = [game_line("wr1", 2, position="WR", pts_ppr=4.0)]

    with capture_logs(perceived.__name__, logging.WARNING) as logs:
        seen = perceived.today(client, replace(state, league=replace(LEAGUE, renews="L25")))

    [season] = seen.earlier
    assert season.ranks == {} and season.rostered == last.roster_spots * last.total_rosters
    assert season.completed == ((("wr1",), ("rb2",)),)
    assert season.completed_ranks[0]["rb2"] == (1.0 + 20.0) / 2  # its draft and the ADP
    assert [past.rosters for past in season.history] == [(("qb1", "rb1", "wr1"), ("qb2", "rb2", "wr2"))]
    assert seen.history == ()  # nothing traded this season yet
    assert logs.at(logging.WARNING)  # the season before it, L24, would not load


def test_an_earlier_season_with_no_trade_is_left_out() -> None:
    client = FakeSleeper(league=LEAGUE)
    client.past_leagues = {"L25": replace(LEAGUE, league_id="L25", season="2025")}

    assert perceived.earlier(client, replace(LEAGUE, renews="L25"), PLAYERS) == []


def test_a_player_who_scored_then_sat_while_his_club_played_reads_as_out_and_inferred() -> None:
    """rb1 scored in week 1 and had no line in week 2, when his club played; qb1 never scored, so missed nothing."""
    client, state = _trading_week()
    client.game_lines.append(game_line("rb1", 1, position="RB", pts_ppr=8.0))

    [past] = perceived.perceived(client, state, {}, []).history

    assert past.factors["rb1"].out_weeks == 1.0 and past.factors["rb1"].inferred
    assert past.factors["qb1"].out_weeks == 0.0 and not past.factors["qb1"].inferred
    assert past.factors["wr1"].out_weeks == 0.0


@pytest.mark.parametrize(("scored", "missed"), [(3, 1.0), (1, float(perceived.MOST_INFERRED))])
def test_a_week_his_club_had_off_is_passed_over_and_a_long_run_is_capped(scored: int, missed: float) -> None:
    """Traded in week 6: his club (KC) had week 4 off, and NE played it."""
    client, state = _trading_week(week=7)
    client.transactions = {6: client.transactions[3]}
    client.weekly_matchups = {5: client.weekly_matchups[2]}
    client.game_lines = [
        game_line("rb1", scored, position="RB", pts_ppr=8.0),
        *(game_line("wr2", week, position="WR", pts_ppr=9.0) for week in range(1, 6) if week != 4),
        game_line("rb2", 4, team="NE", position="RB", pts_ppr=9.0),
    ]

    [past] = perceived.perceived(client, state, {}, []).history

    assert past.factors["rb1"].out_weeks == missed


def test_a_status_kept_on_the_trades_day_says_he_was_out_and_is_not_inferred() -> None:
    client, state = _trading_week()
    log = FakeRankLog({(perceived.out_key(LEAGUE), TRADED_ON): {"qb1": [4.0]}})

    [past] = perceived.perceived(client, state, {}, [], log=log).history

    assert past.factors["qb1"].out_weeks == 4.0 and not past.factors["qb1"].inferred


def test_todays_rulings_are_kept_once_a_day_for_the_trades_still_to_come() -> None:
    client, state = _trading_week()
    hurt = {
        "rb1": replace(PLAYERS["rb1"], injury_status="IR"),
        "wr2": replace(PLAYERS["wr2"], injury_status="Out"),
        "qb2": replace(PLAYERS["qb2"], injury_status="Questionable"),
    }
    log = FakeRankLog()

    perceived.perceived(client, replace(state, players={**PLAYERS, **hurt}), {}, [], log=log, today=TRADED_ON)
    perceived.perceived(client, state, {}, [], log=log, today=TRADED_ON)

    assert log.kept[(perceived.out_key(LEAGUE), TRADED_ON)] == {"rb1": [4.0], "wr2": [1.0]}


def test_a_trades_needs_are_each_lineups_positions_the_week_before_against_every_teams() -> None:
    """Roster 1 started the receiver who had scored nothing; the other three started ones who had."""
    client, state = _trading_week()
    client.game_lines.append(game_line("qb1", 1, position="QB", pts_ppr=1.0))
    lineups = {1: ["qb1", "wr3"], 2: ["qb2", "wr2"], 3: ["qb1", "wr1"], 4: ["qb2", "wr1"]}
    client.weekly_matchups[2] = [
        replace(side, starters=lineups[side.roster_id]) for side in client.weekly_matchups[2]
    ] + [SleeperMatchup(roster_id=r, matchup_id=2, starters=lineups[r]) for r in (3, 4)]

    [past] = perceived.perceived(client, state, {}, []).history

    assert past.needs["1"] == frozenset({"WR"}) and "WR" not in past.needs["2"]


def _rb1_weeks(first: dict[str, float], second: dict[str, float]) -> float:
    """rb1's weeks out going into the week-3 trade, given his week-1 and week-2 lines; his club played both."""
    client, state = _trading_week()
    client.game_lines += [
        NFLGameLine("rb1", 1, "KC", "LV", "RB", first),
        NFLGameLine("rb1", 2, "KC", "LV", "RB", second),
    ]
    [past] = perceived.perceived(client, state, {}, []).history
    factors = past.factors["rb1"]
    assert factors.inferred == (factors.out_weeks > 0)
    return factors.out_weeks


def test_a_regular_who_took_no_snaps_while_his_club_played_reads_as_out() -> None:
    assert _rb1_weeks({"off_snp": 48, "tm_off_snp": 60, "pts_ppr": 12.0}, {"off_snp": 0, "tm_off_snp": 60}) == 1.0


def test_a_backup_who_took_no_snaps_after_a_few_reads_as_healthy_not_out() -> None:
    assert _rb1_weeks({"off_snp": 9, "tm_off_snp": 60, "pts_ppr": 3.0}, {"off_snp": 0, "tm_off_snp": 60}) == 0.0


def test_a_player_who_took_the_field_without_scoring_was_healthy() -> None:
    assert _rb1_weeks({"off_snp": 48, "tm_off_snp": 60, "pts_ppr": 12.0}, {"off_snp": 30, "tm_off_snp": 60}) == 0.0


def test_espns_report_kept_on_the_trades_day_says_how_long_he_was_out_and_is_not_inferred() -> None:
    client, state = _trading_week()
    client.game_lines.append(game_line("rb1", 1, position="RB", pts_ppr=8.0))  # inferred out a week without it
    key = f"{REPORT_PREFIX}{LEAGUE.league_id}"
    log = FakeRankLog(
        reported={(key, TRADED_ON): {"wr1": Reported("Out", TRADED_ON + timedelta(days=21)), "rb1": Reported("Active")}}
    )

    [past] = perceived.perceived(client, state, {}, [], log=log).history

    assert past.factors["wr1"].out_weeks == 3.0 and not past.factors["wr1"].inferred
    assert past.factors["rb1"].out_weeks == 0.0 and not past.factors["rb1"].inferred


def test_todays_espn_report_on_every_rostered_player_is_kept_for_the_trades_still_to_come() -> None:
    client, state = _trading_week()
    back = TRADED_ON + timedelta(days=10)
    reports = {
        "rb1": InjuryReport(name="rb1", club="KC", status="Out", updated=TRADED_AT_UTC, returns=back, comment="Ankle"),
        "free": InjuryReport(name="free", club="KC", status="Out", updated=TRADED_AT_UTC),
    }
    log = FakeRankLog()

    perceived.perceived(
        client, replace(state, injuries=PlayerInjuries(by_player=reports)), {}, [], log=log, today=TRADED_ON
    )

    assert log.reported[(f"{REPORT_PREFIX}{LEAGUE.league_id}", TRADED_ON)] == {"rb1": Reported("Out", back, "Ankle")}
