"""Tests for one football week: the lineup, the opponent, and the live score.

Covers `nfl/week.py` and the summary the provider builds from it.
"""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest
from support.espn import FakeESPN
from support.nfl import (
    DEFAULT_PROJECTIONS,
    SLEEPER_USER_ID,
    FakeSleeper,
    at_week,
    league_client,
    nfl_provider,
    proj,
    week_of,
)
from support.stores import FakeProjectionLog, FakeReserveLog, FakeStarterLog, FakeUntouchable
from support.summary import mine

from thefrontoffice.adapters.outbound.competitions.nfl.sleeper import SleeperNFLProvider
from thefrontoffice.adapters.outbound.competitions.nfl.week import Scoreboard, left_in, opponent_of, pairings
from thefrontoffice.adapters.outbound.platforms.espn.errors import ESPNAPIError
from thefrontoffice.adapters.outbound.platforms.espn.types import ScoreboardGame
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    BracketMatch,
    PlayerMeta,
    ScheduledGame,
    SleeperBracket,
    SleeperLeague,
    SleeperMatchup,
    SleeperRoster,
    WeeklyProjection,
)
from thefrontoffice.domain.errors import PlayerNotFoundError
from thefrontoffice.domain.models import Spot

# ── the summary, before any report ──────────────────────────────────────


def test_a_player_in_a_reserve_slot_is_never_started() -> None:
    """Good RB would fill the empty RB slot from the bench, but not from injured reserve."""
    client = FakeSleeper(projections=DEFAULT_PROJECTIONS)
    client.rosters = [replace(client.rosters[0], reserve_ids=["rb1"])]

    actions = nfl_provider(client).summary("L1").actions or []

    assert all(a.player_id != "rb1" for a in actions)


def test_a_player_is_never_both_starting_and_benched() -> None:
    """The lineup block shows what is set; the bench holds everyone else."""
    side = mine(nfl_provider(FakeSleeper(projections=DEFAULT_PROJECTIONS)).summary("L1"))

    starting = {spot.player_id for spot in side.lineup if spot.player_id}
    benched = {spot.player_id for spot in side.bench}
    assert starting and benched and not (starting & benched)


def test_a_player_with_no_game_is_flagged_while_others_have_one() -> None:
    client = FakeSleeper(
        projections={**DEFAULT_PROJECTIONS, "bye1": proj("bye1", "Bye Guy", "TE", 0.0, team="LAR", opp="")},
        rosters=[
            SleeperRoster(
                roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["qb1", "bye1"], starter_ids=["qb1", "bye1"]
            )
        ],
    )
    summary = nfl_provider(client).summary("L1")
    spots = {spot.player: spot for spot in mine(summary).lineup + mine(summary).bench}

    assert spots["Bye Guy"].tone == "warning"  # no game, in a week others play
    assert spots["Star QB"].tone == "neutral"  # has an opponent


def test_a_week_nobody_is_scheduled_for_does_not_flag_the_whole_roster() -> None:
    """Before the season opens Sleeper publishes no fixtures, and warning on
    every player turns the page amber over a date rather than a decision."""
    preseason = {pid: proj(pid, p.name, p.position, 0.0, opp="") for pid, p in DEFAULT_PROJECTIONS.items()}
    summary = nfl_provider(FakeSleeper(projections=preseason)).summary("L1")

    assert all(spot.tone == "neutral" for spot in mine(summary).lineup if spot.player != "—")


def test_the_summary_does_not_ask_for_the_waiver_pool() -> None:
    """It is the expensive half of a report and nothing on the page uses it."""
    client = FakeSleeper(projections=DEFAULT_PROJECTIONS, trending_error=AssertionError("summary fetched trending"))

    assert nfl_provider(client).summary("L1").mine


def test_the_week_shows_the_team_you_are_playing() -> None:
    """The other half of the only question a week asks."""
    client = FakeSleeper(
        projections=DEFAULT_PROJECTIONS,
        rosters=[
            SleeperRoster(
                roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["qb1", "rb1"], starter_ids=["qb1"], wins=2, losses=1
            ),
            SleeperRoster(roster_id=2, owner_id="them", player_ids=["rb2", "wr9"], starter_ids=["wr9"], wins=3),
        ],
        matchups=[
            SleeperMatchup(roster_id=1, matchup_id=7, points=88.5),
            SleeperMatchup(roster_id=2, matchup_id=7, points=96.1),
        ],
    )
    summary = nfl_provider(client).summary("L1")

    assert summary.opponent is not None
    assert [spot.player for spot in summary.opponent.lineup] == ["Waiver WR"]
    assert [spot.player for spot in summary.opponent.bench] == ["Bad RB"]
    assert summary.opponent.points == "14.00 proj"  # nothing kicked off: the projection, as yours


def test_a_week_with_no_fixture_shows_no_opponent() -> None:
    """A bye is not a nil-nil scoreline."""
    assert nfl_provider(FakeSleeper(projections=DEFAULT_PROJECTIONS)).summary("L1").opponent is None


def test_a_player_carries_their_week_and_their_depth() -> None:
    client = FakeSleeper(projections=DEFAULT_PROJECTIONS)
    catalog = client.get_nfl_players()
    client.players_catalog = {**catalog, "qb1": replace(catalog["qb1"], depth_chart_order=2)}
    detail = nfl_provider(client).player("L1", "qb1")
    labels = {stat.label: stat.value for group in detail.groups for stat in group.stats}

    assert detail.name == "Star QB"
    assert detail.headline == "22.00"
    assert "week 3" in detail.headline_label
    # In full, because a drawer has the room a table column does not.
    assert labels["Opponent"] == "vs Miami Dolphins"
    assert labels["Depth chart"] == "2"


def test_an_unknown_player_is_refused() -> None:
    with pytest.raises(PlayerNotFoundError):
        nfl_provider(FakeSleeper(projections=DEFAULT_PROJECTIONS)).player("L1", "nobody")


def test_a_projection_is_broken_out_into_the_line_behind_it() -> None:
    """The total is what a lineup is chosen on; this is what makes it believable."""
    projections = {
        "qb1": WeeklyProjection(
            player_id="qb1",
            name="Star QB",
            position="QB",
            team="BUF",
            opponent="MIA",
            points=22.0,
            stats={"pass_yd": 271.0, "pass_td": 1.8, "rush_yd": 18.0, "rec": 0.0},
        )
    }
    groups = {g.title: g for g in nfl_provider(FakeSleeper(projections=projections)).player("L1", "qb1").groups}

    line = {s.label: s.value for s in groups["Projected line"].stats}
    assert line["Pass yards"] == "271"
    assert "Receptions" not in line  # a zero for a quarterback is noise


def test_a_player_with_no_projection_has_no_line_to_break_out() -> None:
    titles = [g.title for g in nfl_provider(FakeSleeper()).player("L1", "qb1").groups]
    assert "Projected line" not in titles


# ── reading the two lineups across ──────────────────────────────────────

FULL_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "K", "DEF", "BN"]
FULL_PROJECTIONS = {
    "qb1": proj("qb1", "Star QB", "QB", 22.0),
    "rb1": proj("rb1", "Good RB", "RB", 18.0),
    "rb2": proj("rb2", "Bad RB", "RB", 4.0),
    "wr1": proj("wr1", "WR One", "WR", 15.0),
    "wr2": proj("wr2", "WR Two", "WR", 12.0),
    "te1": proj("te1", "The TE", "TE", 9.0),
    "fx1": proj("fx1", "Flex WR", "WR", 8.0),
    "k1": proj("k1", "The K", "K", 7.0),
    "def1": proj("def1", "The D", "DEF", 6.0),
}
FULL_STARTERS = ["qb1", "rb1", "rb2", "wr1", "wr2", "te1", "fx1", "k1", "def1"]


def _full_league() -> SleeperLeague:
    return SleeperLeague(
        league_id="L1",
        name="Sunday Money",
        season="2026",
        total_rosters=12,
        scoring_format="pts_ppr",
        roster_positions=FULL_SLOTS,
    )


def _both_sides() -> FakeSleeper:
    return FakeSleeper(
        projections=FULL_PROJECTIONS,
        league=_full_league(),
        rosters=[
            SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=FULL_STARTERS, starter_ids=FULL_STARTERS),
            SleeperRoster(roster_id=2, owner_id="them", player_ids=FULL_STARTERS, starter_ids=FULL_STARTERS),
        ],
        matchups=[SleeperMatchup(roster_id=1, matchup_id=7), SleeperMatchup(roster_id=2, matchup_id=7, points=96.1)],
    )


def test_both_lineups_are_listed_in_the_same_slot_order() -> None:
    """The sides are read across, so an opponent in roster order is not a
    comparison — Sleeper returns `player_ids` in no order at all."""
    summary = nfl_provider(_both_sides()).summary("L1")

    assert summary.opponent is not None
    slots = [spot.slot for spot in summary.opponent.lineup]
    assert slots == [spot.slot for spot in mine(summary).lineup]
    assert slots == ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "K", "DEF"]


def test_an_off_length_starter_list_is_left_unlabelled() -> None:
    """Positions cannot be trusted once the lists disagree, and a WR labelled
    QB is worse than a row carrying no label at all."""
    client = _both_sides()
    client.rosters[1] = SleeperRoster(roster_id=2, owner_id="them", player_ids=FULL_STARTERS, starter_ids=["wr1"])

    summary = nfl_provider(client).summary("L1")

    assert summary.opponent is not None
    assert [spot.slot for spot in summary.opponent.lineup] == [""]


def test_a_slot_does_not_repeat_the_position_beside_it() -> None:
    """The slot column already says QB; saying it twice reads as two facts."""
    summary = nfl_provider(_both_sides()).summary("L1")

    quarterback = mine(summary).lineup[0]
    assert quarterback.slot == "QB"
    assert not quarterback.detail.startswith("QB")


def test_a_flex_still_says_which_position_is_filling_it() -> None:
    """The one case where place and position genuinely differ."""
    summary = nfl_provider(_both_sides()).summary("L1")

    flex = next(spot for spot in mine(summary).lineup if spot.slot == "FLEX")
    assert flex.detail.startswith("WR")


# ── the week as it is actually going ────────────────────────────────────
# Not reachable with live data outside the season, so the shape of a week in
# progress is only ever exercised here.

KICKED_OFF = [
    ScheduledGame(week=3, date="2026-09-24", home="BUF", away="MIA", status="complete"),
    ScheduledGame(week=3, date="2026-09-28", home="KC", away="DEN", status="pre_game"),
]


def _live_client(points: dict[str, float]) -> FakeSleeper:
    return FakeSleeper(
        projections=DEFAULT_PROJECTIONS,
        season_schedule=KICKED_OFF,
        rosters=[
            SleeperRoster(
                roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["qb1", "rb1", "rb2"], starter_ids=["qb1", "rb2"]
            )
        ],
        matchups=[SleeperMatchup(roster_id=1, matchup_id=4, players_points=points)],
    )


def test_a_player_whose_game_has_started_shows_what_they_scored() -> None:
    """Every fake projection is a BUF player, and BUF has finished."""
    summary = nfl_provider(_live_client({"qb1": 24.5, "rb2": 3.0})).summary("L1")

    values = {spot.player: spot.value for spot in mine(summary).lineup}
    assert values["Star QB"] == "24.50 pts"


def test_a_haul_and_a_blank_are_toned_apart() -> None:
    summary = nfl_provider(_live_client({"qb1": 24.5, "rb2": 3.0})).summary("L1")

    tones = {spot.player: spot.tone for spot in mine(summary).lineup}
    assert tones["Star QB"] == "good"
    assert tones["Bad RB"] == "warning"


def test_a_player_whose_game_has_not_kicked_off_keeps_their_projection() -> None:
    """Nought against somebody playing on Monday says they blanked."""
    client = _live_client({"qb1": 0.0})
    client.season_schedule = [ScheduledGame(week=3, date="2026-09-24", home="BUF", away="MIA", status="pre_game")]

    summary = nfl_provider(client).summary("L1")

    assert all(not spot.value.endswith("pts") for spot in mine(summary).lineup)


def test_the_side_total_switches_from_projected_to_scored() -> None:
    assert (
        mine(nfl_provider(_live_client({"qb1": 24.50, "rb2": 3.00})).summary("L1")).points == "27.50 pts · 26.00 proj"
    )


def test_before_kickoff_the_side_total_is_still_a_projection() -> None:
    client = _live_client({})
    client.season_schedule = [ScheduledGame(week=3, date="2026-09-24", home="BUF", away="MIA", status="pre_game")]

    assert mine(nfl_provider(client).summary("L1")).points.endswith("proj")


def test_a_missing_scoreboard_falls_back_to_projections() -> None:
    client = _live_client({})
    client.matchups_error = SleeperAPIError("down")

    assert mine(nfl_provider(client).summary("L1")).points.endswith("proj")


# ── the live scoreboard over a stale schedule ───────────────────────────
# Sleeper's schedule is cached for hours, so a game kicking off now still reads
# as not started there; ESPN's scoreboard is what says it has.

STALE = [
    ScheduledGame(week=3, date="2026-09-24", home="BUF", away="MIA", status="pre_game"),
    # Monday night, still to play: the week goes on after BUF's game is over.
    ScheduledGame(week=3, date="2026-09-28", home="NE", away="NYJ", status="pre_game"),
]
UNDERWAY = [ScoreboardGame("BUF", "MIA", "in", period=3, clock=450.0, label="7:30 - 3rd")]


def _underway(**espn: Any) -> SleeperNFLProvider:
    client = _live_client({"qb1": 6.5, "rb2": 1.0})
    client.season_schedule = STALE
    return SleeperNFLProvider(
        username="me",
        client=client,
        espn=FakeESPN(**espn),
        untouchable=FakeUntouchable(),
        starters=FakeStarterLog(),
        pregame=FakeProjectionLog(),
        reserves=FakeReserveLog(),
    )


def test_a_game_the_scoreboard_has_under_way_shows_his_points_and_its_clock() -> None:
    qb = next(spot for spot in mine(_underway(scoreboard=UNDERWAY).summary("L1")).lineup if spot.player == "Star QB")

    assert qb.value == "6.50 pts"
    assert "7:30 - 3rd" in qb.detail


def _qb(provider: SleeperNFLProvider) -> Spot:
    return next(spot for spot in mine(provider.summary("L1")).lineup if spot.player == "Star QB")


def test_a_row_says_whether_its_number_is_projected_live_or_final_and_keeps_the_projection() -> None:
    live = _qb(_underway(scoreboard=UNDERWAY))
    final = _qb(_underway(scoreboard=[replace(UNDERWAY[0], state="post")]))

    assert (live.scoring, live.projection) == ("live", "22.00")
    assert (final.scoring, final.value, final.projection) == ("final", "6.50 pts", "22.00")


def test_a_row_before_kickoff_is_a_projection_and_says_so() -> None:
    qb = _qb(nfl_provider(FakeSleeper(projections=DEFAULT_PROJECTIONS)))

    assert (qb.scoring, qb.value, qb.projection) == ("projected", "22.00 proj", "22.00")


def test_a_row_whose_game_is_still_to_come_says_when_it_kicks_off_until_it_does() -> None:
    """Thursday's players lock days before Monday's: when each starts is what a lineup is set around."""
    thursday = datetime(2026, 9, 25, 0, 15, tzinfo=UTC)
    before = _qb(_underway(scoreboard=[ScoreboardGame("BUF", "MIA", "pre", kickoff=thursday)]))
    during = _qb(_underway(scoreboard=[replace(UNDERWAY[0], kickoff=thursday)]))

    assert before.kickoff == thursday
    assert during.kickoff is None


def test_a_row_with_no_scoreboard_claims_no_kickoff() -> None:
    assert _qb(_underway(scoreboard=[])).kickoff is None


def test_the_side_total_counts_a_game_under_way() -> None:
    assert mine(_underway(scoreboard=UNDERWAY).summary("L1")).points == "7.50 pts · 26.00 proj"


def test_the_forecast_leaves_as_much_of_a_game_as_its_clock_does() -> None:
    """Third quarter, seven and a half minutes left: three-eighths of the game to go."""
    client = _live_client({"qb1": 6.5})
    client.season_schedule = STALE
    client.matchups = [
        SleeperMatchup(roster_id=1, matchup_id=4, players_points={"qb1": 6.5}, starters=["qb1", "rb2"]),
        SleeperMatchup(roster_id=2, matchup_id=4, players_points={}, starters=[]),
    ]
    client.rosters = [*client.rosters, SleeperRoster(roster_id=2, owner_id="user-2", player_ids=[], starter_ids=[])]
    matchup = SleeperNFLProvider(
        username="me",
        client=client,
        espn=FakeESPN(scoreboard=UNDERWAY),
        untouchable=FakeUntouchable(),
        starters=FakeStarterLog(),
        pregame=FakeProjectionLog(),
        reserves=FakeReserveLog(),
    ).matchup_input("L1")

    assert matchup is not None
    qb = next(o for o in matchup.mine if o.player_id == "qb1")
    assert (qb.floor, qb.remaining) == (6.5, 0.375)


def test_without_the_scoreboard_the_schedule_stands() -> None:
    summary = _underway(scoreboard_error=ESPNAPIError("down")).summary("L1")

    assert mine(summary).points.endswith("proj")


def test_a_player_in_a_reserve_slot_sits_apart_from_the_bench_under_its_slot() -> None:
    client = _live_client({})
    client.rosters = [replace(client.rosters[0], reserve_ids=["rb1"], ir_ids=["rb1"])]
    side = mine(nfl_provider(client).summary("L1"))

    assert "rb1" not in {s.player_id for s in side.bench}
    assert [(s.player_id, s.slot) for s in side.reserve] == [("rb1", "")]  # lined up with the bench


def test_each_side_says_how_many_roster_spots_it_holds_nobody_in() -> None:
    """Eleven spots outside reserve; a player in IR takes none of them."""
    client = FakeSleeper(
        projections=DEFAULT_PROJECTIONS,
        rosters=[
            SleeperRoster(
                roster_id=1,
                owner_id=SLEEPER_USER_ID,
                player_ids=["qb1", "rb1"],
                starter_ids=["qb1"],
                reserve_ids=["rb1"],
            ),
            SleeperRoster(roster_id=2, owner_id="them", player_ids=["rb2", "wr9"], starter_ids=["wr9"]),
        ],
        matchups=[SleeperMatchup(roster_id=1, matchup_id=7), SleeperMatchup(roster_id=2, matchup_id=7)],
    )
    summary = nfl_provider(client).summary("L1")

    assert summary.opponent is not None
    assert (mine(summary).open_spots, summary.opponent.open_spots) == (10, 9)


def test_the_opponents_reserve_slots_sit_apart_from_their_bench_too() -> None:
    """Nothing else tells his bench from his injured reserve: both project nothing."""
    client = FakeSleeper(
        projections=DEFAULT_PROJECTIONS,
        rosters=[
            SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=["qb1"], starter_ids=["qb1"]),
            SleeperRoster(
                roster_id=2, owner_id="them", player_ids=["rb2", "wr9", "rb1"], starter_ids=["wr9"], reserve_ids=["rb2"]
            ),
        ],
        matchups=[SleeperMatchup(roster_id=1, matchup_id=7), SleeperMatchup(roster_id=2, matchup_id=7)],
    )
    opponent = nfl_provider(client).summary("L1").opponent

    assert opponent is not None
    assert [s.player_id for s in opponent.bench] == ["rb1"]
    [taxi] = opponent.reserve
    assert taxi.player_id == "rb2" and taxi.detail.endswith("taxi")


# ── who is not playing, and why ─────────────────────────────────────────


def _with_injury(status: str) -> FakeSleeper:
    """Good RB has no projection, as Sleeper publishes none for a player it rules out; BUF still plays."""
    client = _live_client({})
    client.season_schedule = STALE
    client.projections = {pid: p for pid, p in DEFAULT_PROJECTIONS.items() if pid != "rb1"}
    catalog = client.get_nfl_players()
    client.players_catalog = {
        **catalog,
        "rb1": PlayerMeta(player_id="rb1", name="Good RB", position="RB", team="BUF", injury_status=status),
    }
    return client


def _bench_detail(client: FakeSleeper) -> str:
    return next(s.detail for s in mine(nfl_provider(client).summary("L1")).bench if s.player_id == "rb1")


def test_a_player_ruled_out_reads_differently_from_one_on_bye() -> None:
    """His club plays: "no game" would send somebody looking for a bye that is not there."""
    assert _bench_detail(_with_injury("Out")) != _bench_detail(_with_injury(""))


def test_a_roster_reads_as_a_lineup_starters_then_bench_then_reserve() -> None:
    client = _live_client({})
    client.rosters = [
        replace(client.rosters[0], player_ids=["rb2", "rb1", "qb1"], starter_ids=["qb1"], reserve_ids=["rb2"])
    ]

    cards = nfl_provider(client).roster("L1")

    assert [card.player_id for card in cards] == ["qb1", "rb1", "rb2"]
    assert [card.lineup for card in cards] == ["starter", "bench", "reserve"]


def test_the_squad_says_why_an_injured_player_sits_too() -> None:
    def opponent(status: str) -> str:
        card = next(c for c in nfl_provider(_with_injury(status)).roster("L1") if c.player_id == "rb1")
        return card.columns["Opponent"]

    assert opponent("Out") != opponent("")


def test_how_much_of_a_game_is_left_follows_its_clock() -> None:
    assert left_in(ScoreboardGame("A", "B", "pre")) == 1.0
    assert left_in(ScoreboardGame("A", "B", "post")) == 0.0
    assert left_in(ScoreboardGame("A", "B", "in", period=2, clock=0.0)) == 0.5  # halftime
    assert left_in(ScoreboardGame("A", "B", "in", period=4, clock=450.0)) == 0.125
    assert left_in(ScoreboardGame("A", "B", "in", period=5, clock=360.0)) == 0.1  # six minutes of overtime


# ── when the week is played ─────────────────────────────────────────────────


def test_the_week_says_when_it_is_played() -> None:
    """A week with no dates on it is a number, which is already known."""
    assert nfl_provider(league_client()).summary("L1").window == "Week 3"


def test_the_window_carries_the_dates_where_there_are_any() -> None:
    assert nfl_provider(at_week(2)).summary("L1").window == "Week 2 · 17 Sep"


# ── who plays whom ──────────────────────────────────────────────────────


def _side(roster_id: int, matchup_id: int | None, points: float = 0.0) -> SleeperMatchup:
    return SleeperMatchup(roster_id=roster_id, matchup_id=matchup_id, points=points)


def test_a_week_pairs_the_teams_sharing_a_matchup_lower_roster_first() -> None:
    week = [_side(4, 2), _side(1, 1), _side(3, 2), _side(2, 1)]

    assert sorted((a.roster_id, b.roster_id) for a, b in pairings(week)) == [(1, 2), (3, 4)]


def test_a_team_with_nobody_to_play_is_in_no_pairing() -> None:
    """A bye has no matchup id; a pairing missing its other side is no head-to-head either."""
    assert pairings([_side(1, None), _side(2, 5)]) == []


def test_each_team_is_paired_against_the_other_side() -> None:
    week = [_side(1, 1, 80.0), _side(2, 1, 95.5)]

    found = opponent_of(week, 2)

    assert found is not None
    assert (found[0].points, found[1].points) == (95.5, 80.0)
    assert opponent_of(week, 9) is None


def test_a_week_with_no_games_on_the_schedule_is_never_over() -> None:
    """Preseason, or a schedule that would not load: nothing played is not everything played."""
    assert not Scoreboard(FakeSleeper(), FakeESPN()).over("2026", 3)


def test_where_the_scoreboard_will_not_load_the_schedule_file_settles_the_week() -> None:
    client = FakeSleeper(season_schedule=[replace(game, status="complete") for game in STALE])
    espn = FakeESPN(scoreboard_error=ESPNAPIError("down"))

    assert Scoreboard(client, espn).over("2026", 3)


# ── the weeks your season still counts for ──────────────────────────────

# Week 9 opens four-team playoffs with a two-week final: the semifinals in week 9, the final in weeks 10 and 11.
BRACKETED = SleeperLeague(
    league_id="L1",
    name="Small",
    season="2026",
    total_rosters=4,
    scoring_format="pts_ppr",
    roster_positions=["BN"],
    playoff_week_start=9,
    playoff_teams=4,
    playoff_round_type=1,
)


def _last_week(drawn: SleeperBracket | None) -> int:
    roster = SleeperRoster(roster_id=1, owner_id=SLEEPER_USER_ID, player_ids=[], starter_ids=[])
    return replace(week_of(BRACKETED, roster, [], {}, week=9), bracket=drawn).last_week


def test_alive_in_the_championship_bracket_the_season_counts_through_the_final() -> None:
    semis = SleeperBracket(winners=[BracketMatch(match=1, round=1, first=1, second=4)])

    assert _last_week(semis) == 11


def test_without_a_bracket_drawn_the_season_counts_through_the_final() -> None:
    assert _last_week(None) == 11
    assert _last_week(SleeperBracket(winners=[], losers=[])) == 11


def test_in_the_consolation_bracket_only_this_round_counts() -> None:
    drawn = SleeperBracket(
        winners=[BracketMatch(match=1, round=1, first=2, second=3)],
        losers=[BracketMatch(match=1, round=1, first=1, second=4)],
    )

    assert _last_week(drawn) == 9


def test_out_of_the_bracket_only_this_round_counts() -> None:
    drawn = SleeperBracket(winners=[BracketMatch(match=1, round=1, first=2, second=3)])

    assert _last_week(drawn) == 9
