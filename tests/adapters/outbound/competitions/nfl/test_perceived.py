"""Tests for how a football league's managers see its players: `nfl/perceived.py`."""

import logging
from dataclasses import replace

import pytest
from support.logs import capture_logs
from support.nfl import FakeSleeper, game_line, proj, week_of

from thefrontoffice.adapters.outbound.competitions.nfl import perceived
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    DraftPick,
    PlayerMeta,
    ScoringFormat,
    SleeperLeague,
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
