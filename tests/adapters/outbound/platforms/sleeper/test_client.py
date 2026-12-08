"""Tests for the Sleeper API client.

Sleeper is public and read-only, so there is no auth to fake — only the HTTP
session and the disk cache.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import requests
from support.http import NO_WAIT, FakeSession

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperClient
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError, SleeperUnavailableError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import BracketFeed

POSITIONS = ("QB", "RB", "WR", "TE", "K", "DEF")

STATE = {"week": 5, "season": "2026", "season_type": "regular", "display_week": 5}


def _client(
    routes: dict[str, Any], tmp_path: Path, error: Exception | None = None
) -> tuple[SleeperClient, FakeSession]:
    session = FakeSession(routes, error)
    return SleeperClient(cache=DiskCache(tmp_path / "cache"), retry=NO_WAIT, session=session), session


# ── retry policy ────────────────────────────────────────────────────────


def test_no_connection_is_reported_as_sleeper_being_down(tmp_path: Path) -> None:
    """Still Sleeper's own error, so callers that carry on without Sleeper still catch it."""
    client, _ = _client({}, tmp_path, error=requests.exceptions.ConnectionError("down"))
    with pytest.raises(SleeperUnavailableError):
        client.get_nfl_state()


# ── state and user ──────────────────────────────────────────────────────


def test_nfl_state_is_parsed(tmp_path: Path) -> None:
    client, _ = _client({"state/nfl": STATE}, tmp_path)
    state = client.get_nfl_state()
    assert state.week == 5
    assert state.season == "2026"
    assert state.is_regular_season


def test_preseason_is_not_the_regular_season(tmp_path: Path) -> None:
    client, _ = _client({"state/nfl": {**STATE, "season_type": "pre"}}, tmp_path)
    assert not client.get_nfl_state().is_regular_season


def test_user_lookup_returns_the_id(tmp_path: Path) -> None:
    client, _ = _client({"user/me": {"user_id": "42", "username": "me", "display_name": "Me"}}, tmp_path)
    assert client.get_user("me").user_id == "42"


def test_unknown_user_raises(tmp_path: Path) -> None:
    client, _ = _client({"user/ghost": None}, tmp_path)
    with pytest.raises(SleeperAPIError):
        client.get_user("ghost")


# ── scoring format detection ────────────────────────────────────────────


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({"rec": 1.0}, "pts_ppr"),
        ({"rec": 0.75}, "pts_ppr"),
        ({"rec": 0.5}, "pts_half_ppr"),
        ({"rec": 0.25}, "pts_half_ppr"),
        ({"rec": 0.0}, "pts_std"),
        ({}, "pts_std"),
    ],
)
def test_scoring_format_is_inferred_from_points_per_reception(settings: dict[str, float], expected: str) -> None:
    """Sleeper never labels the format; getting this wrong ranks every player by
    the wrong currency. A league with no reception setting is standard."""
    assert SleeperClient.detect_scoring_format(settings) == expected


# ── leagues and rosters ─────────────────────────────────────────────────


LEAGUE_PAYLOAD = [
    {
        "league_id": "L1",
        "name": "Sunday Money",
        "season": "2026",
        "total_rosters": 12,
        "scoring_settings": {"rec": 1.0},
        "roster_positions": ["QB", "RB", "FLEX", "BN"],
    }
]


def test_leagues_are_parsed_with_format_and_slots(tmp_path: Path) -> None:
    client, _ = _client({"leagues/nfl": LEAGUE_PAYLOAD}, tmp_path)
    league = client.get_leagues("42", "2026")[0]
    assert league.scoring_format == "pts_ppr"
    assert league.starting_slots == ["QB", "RB", "FLEX"]  # BN excluded


def test_a_league_carries_its_trade_deadline_and_week_zero_where_it_sets_none(tmp_path: Path) -> None:
    payload = [{**LEAGUE_PAYLOAD[0], "settings": {"trade_deadline": 11}}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    assert client.get_leagues("42", "2026")[0].trade_deadline == 11

    plain, _ = _client({"leagues/nfl": LEAGUE_PAYLOAD}, tmp_path / "plain")
    assert plain.get_leagues("42", "2026")[0].trade_deadline == 0


def test_a_league_carries_its_playoff_bracket(tmp_path: Path) -> None:
    settings = {"playoff_teams": 6, "playoff_week_start": 15, "playoff_round_type": 1}
    payload = [{**LEAGUE_PAYLOAD[0], "settings": settings}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    league = client.get_leagues("42", "2026")[0]

    assert (league.playoff_teams, league.playoff_week_start, league.playoff_round_type) == (6, 15, 1)


def test_a_league_says_whether_it_also_plays_its_median(tmp_path: Path) -> None:
    payload = [{**LEAGUE_PAYLOAD[0], "settings": {"league_average_match": 1}}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    assert client.get_leagues("42", "2026")[0].median_game

    plain, _ = _client({"leagues/nfl": LEAGUE_PAYLOAD}, tmp_path / "plain")
    assert not plain.get_leagues("42", "2026")[0].median_game


def test_a_league_has_a_waiver_budget_only_where_its_claims_are_bid_for(tmp_path: Path) -> None:
    bid = [{**LEAGUE_PAYLOAD[0], "settings": {"waiver_type": 2, "waiver_budget": 200}}]
    client, _ = _client({"leagues/nfl": bid}, tmp_path)
    assert client.get_leagues("42", "2026")[0].waiver_budget == 200

    rolling = [{**LEAGUE_PAYLOAD[0], "settings": {"waiver_type": 0, "waiver_budget": 100}}]
    plain, _ = _client({"leagues/nfl": rolling}, tmp_path / "rolling")
    assert plain.get_leagues("42", "2026")[0].waiver_budget == 0


def test_a_league_says_whether_its_waivers_run_daily(tmp_path: Path) -> None:
    payload = [{**LEAGUE_PAYLOAD[0], "settings": {"daily_waivers": 1}}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    assert client.get_leagues("42", "2026")[0].daily_waivers

    plain, _ = _client({"leagues/nfl": LEAGUE_PAYLOAD}, tmp_path / "plain")
    assert not plain.get_leagues("42", "2026")[0].daily_waivers


def test_a_league_says_its_waiver_day_and_how_long_a_drop_stays_on_waivers(tmp_path: Path) -> None:
    payload = [{**LEAGUE_PAYLOAD[0], "settings": {"waiver_day_of_week": 2, "waiver_clear_days": 2}}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    league = client.get_leagues("42", "2026")[0]
    assert (league.waiver_day, league.waiver_clear_days) == (2, 2)

    odd = [{**LEAGUE_PAYLOAD[0], "settings": {"waiver_day_of_week": "Wed", "waiver_clear_days": True}}]
    plain, _ = _client({"leagues/nfl": odd}, tmp_path / "odd")
    league = plain.get_leagues("42", "2026")[0]
    assert (league.waiver_day, league.waiver_clear_days) == (None, None)


def test_a_leagues_ir_slot_takes_ir_and_whatever_its_settings_switch_on(tmp_path: Path) -> None:
    payload = [{**LEAGUE_PAYLOAD[0], "settings": {"reserve_allow_out": 1, "reserve_allow_doubtful": 0}}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    assert client.get_leagues("42", "2026")[0].ir_allows == {"IR", "OUT"}


def test_a_league_counts_its_ir_slots_and_none_where_it_sets_none(tmp_path: Path) -> None:
    payload = [{**LEAGUE_PAYLOAD[0], "settings": {"reserve_slots": 2}}]
    client, _ = _client({"leagues/nfl": payload}, tmp_path)
    assert client.get_leagues("42", "2026")[0].ir_slots == 2

    plain, _ = _client({"leagues/nfl": LEAGUE_PAYLOAD}, tmp_path / "plain")
    assert plain.get_leagues("42", "2026")[0].ir_slots == 0


def test_rosters_tell_injured_reserve_from_taxi(tmp_path: Path) -> None:
    payload = [{"roster_id": 1, "owner_id": "42", "players": ["a", "b", "c"], "reserve": ["b"], "taxi": ["c"]}]
    client, _ = _client({"rosters": payload}, tmp_path)
    roster = client.get_rosters("L1")[0]
    assert (roster.reserve_ids, roster.ir_ids) == (["b", "c"], ["b"])


def test_a_rosters_record_and_points_for_read_whole_points_plus_hundredths(tmp_path: Path) -> None:
    payload = [
        {
            "roster_id": 1,
            "owner_id": "42",
            "players": ["a", "b", "c"],
            "starters": ["a"],
            "settings": {"wins": 3, "losses": 1, "ties": 0, "fpts": 412, "fpts_decimal": 50},
        }
    ]
    client, _ = _client({"rosters": payload}, tmp_path)
    roster = client.get_rosters("L1")[0]
    assert roster.record == "3-1"
    assert roster.points_for == pytest.approx(412.5)


def test_a_roster_carries_the_lineup_it_sets(tmp_path: Path) -> None:
    payload = [{"roster_id": 1, "owner_id": "42", "players": ["a", "b"], "starters": ["a"], "settings": {}}]
    client, _ = _client({"rosters": payload}, tmp_path)

    assert client.get_rosters("L1")[0].starter_ids == ["a"]


def test_a_tie_shows_in_the_record() -> None:
    from thefrontoffice.adapters.outbound.platforms.sleeper.types import SleeperRoster

    assert SleeperRoster(1, "42", [], [], wins=2, losses=1, ties=1).record == "2-1-1"


def test_league_users_map_ids_to_names(tmp_path: Path) -> None:
    payload = [{"user_id": "42", "display_name": "Me"}, {"user_id": "43", "username": "rival"}]
    client, _ = _client({"/users": payload}, tmp_path)
    assert client.get_league_users("L1") == {"42": "Me", "43": "rival"}


def test_a_refreshed_league_and_the_week_are_asked_for_again_and_nobodys_league_is_not(tmp_path: Path) -> None:
    client, session = _client({"state/nfl": STATE, "rosters": [], "trending/add": []}, tmp_path)

    def read() -> None:
        client.get_nfl_state(), client.get_rosters("L1"), client.get_rosters("L2"), client.get_trending()

    read()
    dropped = client.forget_league("L1")
    asked = len(session.requests)
    read()

    assert dropped == 2
    assert sorted(url.rsplit("/v1/", 1)[-1] for url in session.requests[asked:]) == ["league/L1/rosters", "state/nfl"]


# ── players and projections ─────────────────────────────────────────────


def test_catalog_reads_each_players_name_position_and_club(tmp_path: Path) -> None:
    raw = {"1": {"full_name": "Star QB", "position": "QB", "team": "BUF", "unused": "x" * 500}}
    client, _ = _client({"players/nfl": raw}, tmp_path)
    meta = client.get_nfl_players()["1"]
    assert (meta.name, meta.position, meta.team) == ("Star QB", "QB", "BUF")


def test_catalog_falls_back_to_first_and_last_name(tmp_path: Path) -> None:
    raw = {"1": {"first_name": "Star", "last_name": "QB", "position": "QB"}}
    client, _ = _client({"players/nfl": raw}, tmp_path)
    assert client.get_nfl_players()["1"].name == "Star QB"


def test_a_player_on_no_roster_is_filed_as_a_free_agent(tmp_path: Path) -> None:
    """Sleeper sends no club for him; the rules read FA."""
    client, _ = _client({"players/nfl": {"1": {"full_name": "Loose End", "position": "TE", "team": None}}}, tmp_path)
    assert client.get_nfl_players()["1"].team == "FA"


def test_a_player_keeps_espns_id_as_text_and_none_reads_as_empty(tmp_path: Path) -> None:
    """Sleeper sends the id as a number, or null for most of the catalog."""
    raw = {"1": {"full_name": "A", "espn_id": 4038524}, "2": {"full_name": "B", "espn_id": None}}
    client, _ = _client({"players/nfl": raw}, tmp_path)

    players = client.get_nfl_players()

    assert (players["1"].espn_id, players["2"].espn_id) == ("4038524", "")


def test_a_players_news_keeps_when_sleeper_last_updated_it_and_anything_else_reads_as_never(tmp_path: Path) -> None:
    """Sleeper sends epoch milliseconds, a number, or null for a player it never wrote news about."""
    raw = {
        "1": {"full_name": "A", "news_updated": 1763827200000},
        "2": {"full_name": "B", "news_updated": None},
        "3": {"full_name": "C", "news_updated": "1763827200000"},
        "4": {"full_name": "D", "news_updated": True},
    }
    client, _ = _client({"players/nfl": raw}, tmp_path)

    players = client.get_nfl_players()

    stamp = datetime(2025, 11, 22, 16, 0, tzinfo=UTC)
    assert [players[key].news_at for key in "1234"] == [stamp, None, stamp, None]


def test_catalog_skips_malformed_entries(tmp_path: Path) -> None:
    client, _ = _client({"players/nfl": {"1": "not a dict"}}, tmp_path)
    assert client.get_nfl_players() == {}


def test_catalog_is_cached(tmp_path: Path) -> None:
    """The docs ask for at most one fetch per day."""
    client, session = _client({"players/nfl": {"1": {"full_name": "A", "position": "QB"}}}, tmp_path)
    client.get_nfl_players()
    client.get_nfl_players()
    assert len([r for r in session.requests if "players/nfl" in r]) == 1


PROJECTION_PAYLOAD = [
    {
        "player_id": "1",
        "opponent": "MIA",
        "player": {"first_name": "Star", "last_name": "QB", "position": "QB", "team": "BUF"},
        "stats": {"pts_ppr": 22.4, "pts_std": 18.1},
    },
    {"player_id": "2", "player": {"first_name": "No", "last_name": "Proj"}, "stats": {}},
]


def test_projections_are_keyed_by_player_and_use_the_league_currency(tmp_path: Path) -> None:
    client, _ = _client({"projections/nfl": PROJECTION_PAYLOAD}, tmp_path)
    proj = client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})
    assert proj["1"].points == 22.4
    assert proj["1"].opponent == "MIA"
    assert proj["1"].name == "Star QB"


def test_a_different_scoring_format_reads_a_different_field(tmp_path: Path) -> None:
    client, _ = _client({"projections/nfl": PROJECTION_PAYLOAD}, tmp_path)
    assert client.get_projections("2026", 1, "pts_std", POSITIONS, {})["1"].points == 18.1


def test_players_without_a_projection_are_omitted(tmp_path: Path) -> None:
    client, _ = _client({"projections/nfl": PROJECTION_PAYLOAD}, tmp_path)
    assert "2" not in client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})


def test_projection_requests_cover_every_fantasy_position(tmp_path: Path) -> None:
    client, session = _client({"projections/nfl": []}, tmp_path)
    client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})
    url = session.requests[0]
    for position in POSITIONS:
        assert f"position[]={position}" in url


def test_projections_for_other_positions_are_not_served_from_the_first_ask(tmp_path: Path) -> None:
    client, session = _client({"projections/nfl": []}, tmp_path)
    client.get_projections("2026", 1, "pts_ppr", ("QB",), {})
    client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})
    assert len(session.requests) == 2


def test_projections_are_asked_for_by_sport(tmp_path: Path) -> None:
    """The sport segment is required and its absence is not an error.

    Sleeper answers the path without it with 200 and an empty list, so every
    projection silently became a zero: no points, no opponent, and a lineup
    that read as though no game had been scheduled all season.
    """
    client, session = _client({"projections/nfl": []}, tmp_path)
    client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})
    assert "/projections/nfl/2026/1" in session.requests[0]


def test_weeks_of_projections_come_back_keyed_by_week_with_a_failed_week_a_failure(tmp_path: Path) -> None:
    """An empty week is one Sleeper has not projected yet; a failed request is not one."""
    client, _ = _client({"projections/nfl/2026/2?": PROJECTION_PAYLOAD}, tmp_path)

    weeks = client.get_projections_bulk("2026", [2, 3], "pts_ppr", POSITIONS, {})

    assert weeks.value(2)["1"].points == 22.4
    assert list(weeks.failures) == [3]


def test_weeks_of_projections_share_the_single_weeks_cache(tmp_path: Path) -> None:
    client, session = _client({"projections/nfl": PROJECTION_PAYLOAD}, tmp_path)
    client.get_projections("2026", 2, "pts_ppr", POSITIONS, {})

    client.get_projections_bulk("2026", [2], "pts_ppr", POSITIONS, {})

    assert len(session.requests) == 1


def test_a_projection_carries_the_players_designation(tmp_path: Path) -> None:
    payload = [
        {
            "player_id": "1",
            "player": {"first_name": "Hurt", "last_name": "Guy", "position": "RB", "injury_status": "Questionable"},
            "stats": {"pts_ppr": 9.0},
        }
    ]
    client, _ = _client({"projections/nfl": payload}, tmp_path)
    assert client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})["1"].injury_status == "Questionable"


def test_a_healthy_player_carries_no_designation(tmp_path: Path) -> None:
    client, _ = _client({"projections/nfl": PROJECTION_PAYLOAD}, tmp_path)
    assert client.get_projections("2026", 1, "pts_ppr", POSITIONS, {})["1"].injury_status == ""


# ── trending, stats, matchups ───────────────────────────────────────────


def test_trending_players_are_parsed(tmp_path: Path) -> None:
    client, _ = _client({"trending/add": [{"player_id": "1", "count": 500}]}, tmp_path)
    trending = client.get_trending()
    assert trending[0].player_id == "1"
    assert trending[0].count == 500


def test_trending_entries_without_an_id_are_skipped(tmp_path: Path) -> None:
    client, _ = _client({"trending/add": [{"count": 5}]}, tmp_path)
    assert client.get_trending() == []


def test_a_matchup_is_each_teams_side_of_its_pairing(tmp_path: Path) -> None:
    entry = {
        "roster_id": 1,
        "matchup_id": 3,
        "points": 101.5,
        "starters": ["a", "b"],
        "players_points": {"a": 60, "b": 41.5},
    }
    client, _ = _client({"matchups": [entry]}, tmp_path)

    [side] = client.get_matchups("L1", 3)

    assert (side.roster_id, side.matchup_id, side.points) == (1, 3, 101.5)
    assert side.starters == ["a", "b"]
    assert side.players_points == {"a": 60.0, "b": 41.5}


def test_an_empty_starting_slot_is_nobody_rather_than_a_player_called_0(tmp_path: Path) -> None:
    """Sleeper fills an empty slot with the id "0", which no rule beyond the client should have to know."""
    client, _ = _client({"matchups": [{"roster_id": 1, "matchup_id": 3, "starters": ["a", "0"]}]}, tmp_path)

    assert client.get_matchups("L1", 3)[0].starters == ["a", ""]


def test_a_team_with_nobody_to_play_has_no_pairing(tmp_path: Path) -> None:
    client, _ = _client({"matchups": [{"roster_id": 1, "matchup_id": None, "points": None}]}, tmp_path)

    [side] = client.get_matchups("L1", 3)

    assert (side.matchup_id, side.points) == (None, 0.0)


def test_an_empty_matchup_week_is_an_empty_list(tmp_path: Path) -> None:
    client, _ = _client({"matchups": None}, tmp_path)
    assert client.get_matchups("L1", 3) == []


# ── NBA ─────────────────────────────────────────────────────────────────


NBA_PROJECTION_PAYLOAD = [
    {
        "player_id": "1",
        "opponent": "BOS",
        "date": "2026-01-05T00:00:00Z",
        "player": {"first_name": "Star", "last_name": "Center", "team": "DEN", "position": "C"},
        "stats": {"pts": 25.1, "reb": 12.3, "ast": 8.0, "blk": 0.9, "gp": 1.0},
    },
    {"player_id": "2", "player": {"first_name": "No", "last_name": "Proj"}, "stats": {}},
]


def test_nba_projections_are_per_game_with_a_date(tmp_path: Path) -> None:
    """A category league sums the games inside its matchup period."""
    client, _ = _client({"projections/nba": NBA_PROJECTION_PAYLOAD}, tmp_path)
    rows = client.get_nba_projections("2026", 12)
    assert rows[0].name == "Star Center"
    assert rows[0].date == "2026-01-05"  # truncated from the ISO timestamp
    assert rows[0].opponent == "BOS"
    assert rows[0].stats["reb"] == 12.3


def test_nba_projection_requests_cover_every_position(tmp_path: Path) -> None:
    client, session = _client({"projections/nba": []}, tmp_path)
    client.get_nba_projections("2026", 12)
    url = session.requests[0]
    for position in ("PG", "SG", "SF", "PF", "C"):
        assert f"position[]={position}" in url


def test_a_player_projected_nothing_is_kept_with_no_stats(tmp_path: Path) -> None:
    """He is still a known name, so the join can refuse his namesake's line rather than borrow it."""
    client, _ = _client({"projections/nba": NBA_PROJECTION_PAYLOAD}, tmp_path)
    unprojected = next(r for r in client.get_nba_projections("2026", 12) if r.player_id == "2")
    assert (unprojected.name, unprojected.stats) == ("No Proj", {})


def test_state_is_fetched_per_sport(tmp_path: Path) -> None:
    """NBA and NFL are at different points in their seasons."""
    client, _ = _client({"state/nba": {**STATE, "season_type": "off"}, "state/nfl": STATE}, tmp_path)
    assert client.get_nba_state().season_type == "off"
    assert client.get_nfl_state().season_type == "regular"


def test_each_sports_catalog_is_cached_separately(tmp_path: Path) -> None:
    client, _ = _client(
        {
            "players/nba": {"1": {"full_name": "Star Center", "position": "C"}},
            "players/nfl": {"2": {"full_name": "Star QB", "position": "QB"}},
        },
        tmp_path,
    )
    assert "1" in client.get_nba_players()
    assert "2" in client.get_nfl_players()


# ── the season schedule ─────────────────────────────────────────────────

SEASON_SCHEDULE = [
    {"week": 1, "date": "2026-09-13", "home": "CAR", "away": "CHI", "status": "pre_game"},
    {"week": 1, "date": "2026-09-14", "home": "CIN", "away": "TB", "status": "pre_game"},
    "not-a-game",
]


def test_the_season_schedule_is_read_off_a_different_base_url(tmp_path: Path) -> None:
    """It is not under /v1, unlike everything else the client reads."""
    client, session = _client({"/schedule/nfl/regular/2026": SEASON_SCHEDULE}, tmp_path)

    games = client.get_nfl_schedule("2026")

    assert [(g.week, g.date, g.away, g.home) for g in games] == [
        (1, "2026-09-13", "CHI", "CAR"),
        (1, "2026-09-14", "TB", "CIN"),
    ]
    assert "/v1/schedule" not in session.requests[0]


def test_a_scheduled_game_knows_which_side_a_club_is_on(tmp_path: Path) -> None:
    client, _ = _client({"/schedule/nfl/regular/2026": SEASON_SCHEDULE}, tmp_path)

    game = client.get_nfl_schedule("2026")[0]

    assert game.opponent_of("CAR") == ("CHI", True)
    assert game.opponent_of("CHI") == ("CAR", False)
    assert game.opponent_of("DAL") is None


# ── transactions ────────────────────────────────────────────────────────

TRANSACTIONS = [
    {
        "type": "waiver",
        "status": "complete",
        "roster_ids": [1],
        "adds": {"111": 1},
        "drops": {"222": 1},
        "status_updated": 1787026012872,
        "settings": {"waiver_bid": 14},
    },
    # A failed claim is not something that happened.
    {"type": "waiver", "status": "failed", "roster_ids": [2], "adds": {"333": 2}, "drops": None},
]


def test_only_completed_transactions_are_reported(tmp_path: Path) -> None:
    client, _ = _client({"/transactions/1": TRANSACTIONS}, tmp_path)

    moves = client.get_transactions("L1", 1)

    assert [t.kind for t in moves] == ["waiver"]
    assert moves[0].adds == {"111": 1}
    assert moves[0].drops == {"222": 1}
    assert moves[0].when == 1787026012872
    assert moves[0].bid == 14


def test_a_null_drops_field_reads_as_nothing_dropped(tmp_path: Path) -> None:
    """Sleeper sends null rather than an empty object for a bare add."""
    payload = [{"type": "free_agent", "status": "complete", "roster_ids": [1], "adds": {"9": 1}, "drops": None}]
    client, _ = _client({"/transactions/1": payload}, tmp_path)

    assert client.get_transactions("L1", 1)[0].drops == {}


def test_a_season_of_matchups_comes_back_keyed_by_week(tmp_path: Path) -> None:
    routes = {f"/matchups/{w}": [{"roster_id": 1, "matchup_id": w}] for w in (1, 2, 3)}
    client, _ = _client(routes, tmp_path)

    weeks = client.get_matchups_bulk("L1", [1, 2, 3])

    assert {week: matchups[0].matchup_id for week, matchups in weeks.values.items()} == {1: 1, 2: 2, 3: 3}


def test_a_week_that_does_not_answer_is_a_failure_not_an_empty_week(tmp_path: Path) -> None:
    """An empty week is a bye; a failed request is not one."""
    client, _ = _client({"/matchups/1": [{"roster_id": 1}]}, tmp_path)

    weeks = client.get_matchups_bulk("L1", [1, 2])

    assert list(weeks.values) == [1]
    with pytest.raises(SleeperAPIError):
        weeks.value(2)


def test_a_bracket_reads_each_side_settled_or_fed_from_an_earlier_match(tmp_path: Path) -> None:
    """Sleeper's rows as it serves them: a seeded side, one fed by a match's winner, one by its loser, a place."""
    winners = [
        {"m": 1, "r": 1, "t1": 7, "t2": 13, "w": 7, "l": 13},
        {"m": 3, "r": 2, "t1": 11, "t2": None, "t2_from": {"w": 1}},
        {"m": 5, "r": 2, "p": 5, "t1": None, "t2": None, "t1_from": {"l": 1}, "t2_from": {"l": 2}},
        {"r": 3, "t1": 1},  # no match number: no match
    ]
    client, _ = _client(
        {"/winners_bracket": winners, "/losers_bracket": [{"m": 1, "r": 1, "t1": 2, "t2": 3}]}, tmp_path
    )

    bracket = client.get_bracket("L1")

    first, fed, placed = bracket.winners
    assert (first.first, first.second, first.winner, first.loser) == (7, 13, 7, 13)
    assert (fed.first, fed.second, fed.second_from) == (11, None, BracketFeed(won=True, match=1))
    assert (placed.place, placed.first_from, placed.second_from) == (
        5,
        BracketFeed(won=False, match=1),
        BracketFeed(won=False, match=2),
    )
    assert [(m.first, m.second) for m in bracket.losers] == [(2, 3)]


# ── basketball ──────────────────────────────────────────────────────────

NBA_LOGS = [
    {
        "player_id": "p1",
        "date": "2026-01-02",
        "opponent": "LAL",
        "team": "DEN",
        "stats": {"pts": 30.0, "stl": 2.0, "min": 34.5, "q1_sp": 540.0},
    },
    {"player_id": "p1", "date": "2026-01-01", "opponent": "GSW", "stats": {"pts": 20.0}},
    # A game he was scheduled for and did not play.
    {"player_id": "p1", "date": "2025-12-30", "opponent": "PHX", "stats": {}},
    # Team totals ride in the same feed.
    {"player_id": "TEAM_DEN", "date": "2026-01-02", "opponent": "LAL", "stats": {"pts": 130.0}},
]


def test_a_game_nobody_played_is_not_a_game_log(tmp_path: Path) -> None:
    """Sleeper files a row for every scheduled game, carrying no stats where
    the player did not appear — and a run of those averaged in as noughts is
    how five DNPs become "recent form"."""
    client, _ = _client({"/stats/nba/2026/1": NBA_LOGS}, tmp_path)

    logs = client.get_nba_game_logs("2026", [1])

    assert "2025-12-30" not in {g.date for g in logs["p1"]}


def test_team_totals_are_not_mistaken_for_a_player(tmp_path: Path) -> None:
    """A team's 130 points is not somebody's line."""
    client, _ = _client({"/stats/nba/2026/1": NBA_LOGS}, tmp_path)

    assert set(client.get_nba_game_logs("2026", [1])) == {"p1"}


def test_a_week_of_game_logs_that_will_not_load_fails_the_window(tmp_path: Path) -> None:
    """The games either side of a missing week are not consecutive, and "last fifteen" would say they were."""
    client, _ = _client({"/stats/nba/2026/1": NBA_LOGS}, tmp_path)

    with pytest.raises(SleeperAPIError):
        client.get_nba_game_logs("2026", [1, 2])


def test_game_logs_come_back_newest_first(tmp_path: Path) -> None:
    """So a caller takes the first N rather than sorting them again."""
    client, _ = _client({"/stats/nba/2026/1": NBA_LOGS}, tmp_path)

    assert client.get_nba_game_logs("2026", [1])["p1"][0].date == "2026-01-02"


def test_an_absent_category_is_left_out_rather_than_stored_as_zero(tmp_path: Path) -> None:
    """It is read back as nought; storing it would double the payload."""
    client, _ = _client({"/stats/nba/2026/1": NBA_LOGS}, tmp_path)

    newest, older = client.get_nba_game_logs("2026", [1])["p1"]
    assert newest.get("stl") == 2.0
    assert older.get("stl") == 0.0
    assert "stl" not in older.stats


def test_a_game_log_keeps_the_club_he_played_for_his_minutes_and_his_first_quarter(tmp_path: Path) -> None:
    """A teammate split reads who else played for his club that night, and whether he left early; a starter is read
    off the first quarter's seconds."""
    client, _ = _client({"/stats/nba/2026/1": NBA_LOGS}, tmp_path)

    newest, older = client.get_nba_game_logs("2026", [1])["p1"]
    assert (newest.team, newest.minutes, newest.opening) == ("DEN", 34.5, 540.0)
    assert (older.team, older.minutes, older.opening) == ("", 0.0, 0.0)


NBA_SCHEDULE = [
    {"week": 1, "date": "2026-10-20", "home": {"team": "DET"}, "away": {"team": "BOS"}, "status": "pre_game"},
]


def test_the_basketball_schedule_nests_its_clubs_one_level_deeper(tmp_path: Path) -> None:
    """The only difference from football worth a separate reader."""
    client, _ = _client({"/schedule/nba/regular/2026": NBA_SCHEDULE}, tmp_path)

    game = client.get_nba_schedule("2026")[0]

    assert (game.home, game.away, game.status) == ("DET", "BOS", "pre_game")


# ── football game lines ─────────────────────────────────────────────────


def _nfl_row(pid: str, position: str, opponent: str = "LV", **stats: float) -> dict[str, Any]:
    return {"player_id": pid, "team": "KC", "opponent": opponent, "player": {"position": position}, "stats": stats}


NFL_LINES = [
    _nfl_row("wr1", "WR", off_snp=50, tm_off_snp=60, rec_tgt=8, pts_ppr=14.5, rec_yd=88, h1_rec_yd=40),
    _nfl_row("KC", "DEF", pts_ppr=9),
    _nfl_row("TEAM_KC", "TEAM", pts_ppr=0),
    _nfl_row("lb1", "LB", idp_tkl=7),
    _nfl_row("wr2", "WR", opponent="", off_snp=10),
]


def test_game_lines_keep_fantasy_players_with_the_usage_behind_their_points(tmp_path: Path) -> None:
    client, _ = _client({"/stats/nfl/2026/2": NFL_LINES}, tmp_path)

    lines = {line.player_id: line for line in client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {}).value(2)}

    # A team total, a linebacker and a row with no game are nobody's starter.
    assert set(lines) == {"wr1", "KC"}
    wr = lines["wr1"]
    assert (wr.week, wr.team, wr.opponent, wr.position) == (2, "KC", "LV", "WR")
    # A half-by-half split is no line anybody reads.
    assert wr.stats == {"off_snp": 50.0, "tm_off_snp": 60.0, "rec_tgt": 8.0, "pts_ppr": 14.5, "rec_yd": 88.0}


def test_a_week_that_will_not_load_is_a_failure_rather_than_a_week_nobody_played(tmp_path: Path) -> None:
    """No line in a week that loaded is a game missed; a week that did not load says nothing about anybody."""
    client, _ = _client({"/stats/nfl/2026/2": NFL_LINES}, tmp_path)

    lines = client.get_nfl_game_lines("2026", [1, 2], POSITIONS, "pts_ppr", {})

    assert list(lines.values) == [2] and list(lines.failures) == [1]
    assert {line.week for line in lines.value(2)} == {2}


# ── priced by the league's own rules ───────────────────────────────────

KICKER_RULES = {"fgm_40_49": 4.0, "fgm_50_59": 5.0, "fgmiss": -1.0, "xpm": 1.0}
"""A league that pays field goals by distance; Sleeper's stock figure for the format does not."""


def test_a_league_keeps_the_points_it_set_for_each_stat(tmp_path: Path) -> None:
    client, _ = _client({"leagues/nfl": LEAGUE_PAYLOAD}, tmp_path)
    assert client.get_leagues("42", "2026")[0].scoring_rules == {"rec": 1.0}


def test_a_projection_is_priced_by_the_leagues_rules_not_sleepers_stock_figure(tmp_path: Path) -> None:
    """A stat the league does not score — `fgm_50p`, which it splits into 50-59 and 60+ — counts nothing."""
    kicker = {
        "player_id": "k1",
        "opponent": "MIA",
        "player": {"first_name": "Kay", "last_name": "Kicker", "position": "K", "team": "BUF"},
        "stats": {"pts_ppr": 9.77, "fgm_40_49": 0.6, "fgm_50p": 0.4, "xpm": 2.66},
    }
    client, _ = _client({"projections/nfl": [kicker]}, tmp_path)

    projection = client.get_projections("2026", 1, "pts_ppr", POSITIONS, KICKER_RULES)["k1"]

    assert projection.points == pytest.approx(0.6 * 4 + 2.66)
    assert projection.stats["pts_ppr"] == projection.points


def test_a_game_line_is_priced_by_the_leagues_rules_from_every_stat_its_row_carries(tmp_path: Path) -> None:
    row = _nfl_row("k1", "K", pts_ppr=12.0, fgm_40_49=2, fgm_50_59=1, xpm=3)
    client, _ = _client({"/stats/nfl/2026/2": [row]}, tmp_path)

    [line] = client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", KICKER_RULES).value(2)

    assert line.stats["pts_ppr"] == 2 * 4 + 5 + 3


def test_a_week_read_again_is_priced_by_the_rules_it_is_asked_for(tmp_path: Path) -> None:
    """A week is held once read, but a second league's rules price it afresh rather than borrowing the first's."""
    row = _nfl_row("k1", "K", pts_ppr=12.0, fgm_40_49=2, xpm=3)
    client, _ = _client({"/stats/nfl/2026/2": [row]}, tmp_path)

    first = client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {}).value(2)
    again = client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {}).value(2)
    [priced] = client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", KICKER_RULES).value(2)

    assert first == again and first[0].stats["pts_ppr"] == 12.0
    assert priced.stats["pts_ppr"] == 2 * 4 + 3


def test_a_week_is_stored_without_the_profile_and_bookkeeping_no_line_reads(tmp_path: Path) -> None:
    profile = {"position": "WR", "first_name": "Wide", "metadata": {"rookie_year": "2024"}}
    row = {**_nfl_row("wr1", "WR", off_snp=50, pts_ppr=14.5), "game_id": "g1", "updated_at": 1, "player": profile}
    client, _ = _client({"/stats/nfl/2026/2": [row, _nfl_row("TEAM_KC", "TEAM", pts_ppr=0)]}, tmp_path)
    read = client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {}).value(2)

    hit = DiskCache(tmp_path / "cache").lookup("game_rows_nfl_2026_2", timedelta(days=1))
    assert hit is not None
    [stored] = hit.value

    assert stored == {
        "player_id": "wr1",
        "team": "KC",
        "opponent": "LV",
        "player": {"position": "WR"},
        "stats": {"off_snp": 50, "pts_ppr": 14.5},
    }
    # Read back from the store by a later request, it makes the same line.
    later, _ = _client({}, tmp_path)
    assert later.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {}).value(2) == read


def test_a_week_that_failed_is_asked_for_again(tmp_path: Path) -> None:
    routes: dict[str, Any] = {}
    client, session = _client(routes, tmp_path)
    assert list(client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {}).failures) == [2]

    routes["/stats/nfl/2026/2"] = NFL_LINES
    lines = client.get_nfl_game_lines("2026", [2], POSITIONS, "pts_ppr", {})

    assert {line.player_id for line in lines.value(2)} == {"wr1", "KC"}
    assert len(session.requests) == 2


SEASON_ROWS = {
    "k1": {"gp": 17, "pts_ppr": 140.0, "fgm_40_49": 10, "fgm_50_59": 4, "fgmiss": 3, "xpm": 40, "rank_ppr": 9},
    "lb1": {"gp": 17, "idp_tkl": 120},
}


def test_a_season_is_priced_by_the_leagues_rules_and_kept_without_what_no_league_scores(tmp_path: Path) -> None:
    client, _ = _client({"stats/nfl/regular/2025": SEASON_ROWS}, tmp_path)

    season = client.get_season_stats("2025", "pts_ppr", KICKER_RULES)

    # A linebacker scores no fantasy points here, so he is not kept at all.
    assert set(season) == {"k1"}
    assert season["k1"].scored("pts_ppr") == 10 * 4 + 4 * 5 - 3 + 40


def test_a_season_of_a_league_with_unknown_rules_reads_sleepers_own_figure(tmp_path: Path) -> None:
    client, _ = _client({"stats/nfl/regular/2025": SEASON_ROWS}, tmp_path)
    assert client.get_season_stats("2025", "pts_ppr", {})["k1"].scored("pts_ppr") == 140.0


def test_a_basketball_season_keeps_each_player_who_played_in_totals_and_no_club(tmp_path: Path) -> None:
    rows = {
        "1970": {"gp": 64, "sp": 137340, "pts": 2143, "fgm": 693, "fga": 1457, "pos_rank_std": 1, "q1_pts": 500},
        "TEAM_DEN": {"gp": 82, "pts": 10010},
        "1408": {},
    }
    client, _ = _client({"stats/nba/regular/2025": rows}, tmp_path)

    season = client.get_nba_season("2025")

    assert set(season) == {"1970"}
    star = season["1970"]
    assert (star.games, star.minutes, star.position_rank) == (64, pytest.approx(2289.0), 1)
    assert star.totals == {"pts": 2143.0, "fgm": 693.0, "fga": 1457.0}


# ── what a league's managers see: last season, drafts, ADP ──────────────


@pytest.mark.parametrize(("kind", "follows", "dynasty"), [(0, False, False), (1, True, False), (2, True, True)])
def test_only_a_keeper_or_dynasty_league_continues_last_seasons(
    tmp_path: Path, kind: int, follows: bool, dynasty: bool
) -> None:
    """A redraft league renewed each year also names last season's, whose rosters it does not keep."""
    payload = {**LEAGUE_PAYLOAD[0], "previous_league_id": "L0", "settings": {"type": kind}}
    client, _ = _client({"league/L1": payload}, tmp_path)
    league = client.get_league("L1")

    assert (league.previous_league_id == "L0", league.dynasty, league.keeps) == (follows, dynasty, follows)
    assert league.renews == "L0"  # whatever kind: the trades its managers made last season


def test_a_league_that_is_not_there_raises(tmp_path: Path) -> None:
    client, _ = _client({"league/L1": None}, tmp_path)
    with pytest.raises(SleeperAPIError):
        client.get_league("L1")


def test_a_draft_pick_says_whether_it_was_a_keeper_what_it_cost_and_whether_a_rookie(tmp_path: Path) -> None:
    picks = [
        {"player_id": "a", "roster_id": 1, "round": 1, "pick_no": 1, "is_keeper": True, "metadata": {"years_exp": "4"}},
        {"player_id": "b", "roster_id": 2, "round": 1, "pick_no": 2, "metadata": {"amount": "41", "years_exp": "0"}},
    ]
    client, _ = _client({"draft/D1/picks": picks}, tmp_path)
    kept, bought = client.get_draft_picks("D1")

    assert (kept.keeper, kept.amount, kept.rookie) == (True, 0, False)
    assert (bought.keeper, bought.amount, bought.rookie) == (False, 41, True)


def test_adp_is_read_by_kind_of_league_and_a_kind_no_draft_took_him_in_is_left_out(tmp_path: Path) -> None:
    rows = [
        {"player_id": "9221", "stats": {"adp_ppr": 1.4, "adp_2qb": 3.0, "adp_rookie": 999.0, "pts_ppr": 300.0}},
        {"player_id": "nobody", "stats": {"adp_ppr": 999.0}},
    ]
    client, session = _client({"projections/nfl/2026?": rows}, tmp_path)

    assert client.get_adp("2026") == {"9221": {"ppr": 1.4, "2qb": 3.0}}
    assert all(f"position[]={p}" in session.requests[0] for p in POSITIONS)
