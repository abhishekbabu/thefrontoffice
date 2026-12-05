"""Tests for the playoff stash to-do: `nfl/playoff_stash.py`, through the summary.

The fake league plays week 3 with no IR slot, a full roster, and six playoff teams from week 15, so the playoff
weeks are 15 to 17. KC plays every Sunday. Every player projects the same each week.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from support.espn import FakeESPN
from support.nfl import SLEEPER_USER_ID, FakeSleeper, nfl_provider, proj
from support.stores import FakeUntouchable

from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    PlayerMeta,
    ScheduledGame,
    SleeperLeague,
    SleeperRoster,
)
from thefrontoffice.domain.models import Action

LEAGUE = SleeperLeague(
    league_id="L1",
    name="Sunday Money",
    season="2026",
    total_rosters=12,
    scoring_format="pts_ppr",
    roster_positions=["QB", "RB", "WR", "FLEX", "BN", "BN"],
    playoff_week_start=15,
    playoff_teams=6,
)

WEEK_3 = date(2026, 9, 27)
SCHEDULE = [
    ScheduledGame(week=w, date=(WEEK_3 + timedelta(weeks=w - 3)).isoformat(), home="KC", away="LV")
    for w in range(3, 18)
]
STARTERS = [
    proj("qb", "Quinn Back", "QB", 20.0, team="KC", opp="LV"),
    proj("rb", "Ron Back", "RB", 15.0, team="KC", opp="LV"),
    proj("wr", "Wade Receiver", "WR", 14.0, team="KC", opp="LV"),
    proj("te", "Ty End", "TE", 9.0, team="KC", opp="LV"),
]
BENCH = [
    proj("wr2", "Bench Receiver", "WR", 6.0, team="KC", opp="LV"),
    proj("rb2", "Bench Back", "RB", 7.0, team="KC", opp="LV"),
]


def _client(points: float, back: int, league: SleeperLeague = LEAGUE) -> tuple[FakeSleeper, FakeESPN]:
    """Free agent `fa`, out now, back in week `back`, projecting `points` a week."""
    held = [*STARTERS, *BENCH]
    projections = {p.player_id: p for p in held} | {"fa": proj("fa", "Fay Agent", "WR", points, team="KC", opp="LV")}
    client = FakeSleeper(
        projections=projections,
        league=league,
        season_schedule=SCHEDULE,
        rosters=[
            SleeperRoster(
                roster_id=1,
                owner_id=SLEEPER_USER_ID,
                player_ids=[p.player_id for p in held],
                starter_ids=[p.player_id for p in STARTERS],
            )
        ],
    )
    client.players_catalog = {
        p.player_id: PlayerMeta(player_id=p.player_id, name=p.name, position=p.position, team=p.team) for p in held
    } | {
        "fa": PlayerMeta(
            player_id="fa", name="Fay Agent", position="WR", team="KC", injury_status="Out", espn_id="e-fa"
        )
    }
    report = InjuryReport(
        name="Fay Agent",
        club="KC",
        status="Out",
        updated=datetime(2026, 9, 22, tzinfo=UTC),
        athlete_id="e-fa",
        returns=WEEK_3 + timedelta(weeks=back - 3),
    )
    return client, FakeESPN(injuries=[report])


def _held(client: FakeSleeper, espn: FakeESPN, untouchable: FakeUntouchable | None = None) -> list[Action]:
    actions = nfl_provider(client, espn, untouchable=untouchable).summary("L1").actions
    assert actions is not None
    return [a for a in actions if a.key.startswith("playoff-stash:")]


def test_a_free_agent_back_before_the_playoffs_is_held_over_the_weakest_bench_player() -> None:
    [item] = _held(*_client(12.0, back=6))

    assert (item.player_id, item.kind, item.drop) == ("fa", "waiver", "wr2")
    assert "wk 6" in item.reason and "wk 15–17" in item.reason


def test_one_who_would_not_beat_the_bench_spot_in_the_playoffs_is_not_held() -> None:
    assert _held(*_client(6.5, back=6)) == []


def test_one_back_only_in_the_playoffs_is_not_a_stash_for_them() -> None:
    assert _held(*_client(12.0, back=15)) == []


def test_no_stash_in_a_league_without_playoffs_or_once_they_start() -> None:
    client, espn = _client(12.0, back=6)
    client.league = replace(LEAGUE, playoff_week_start=0, playoff_teams=0)

    assert _held(client, espn) == []


def test_an_untouchable_is_never_the_drop() -> None:
    [item] = _held(*_client(12.0, back=6), untouchable=FakeUntouchable("wr2"))

    assert item.drop == "rb2"


def test_the_back_behind_a_hurt_first_back_is_held_where_his_playoff_weeks_project_more() -> None:
    """Ron Back, KC's first back, is questionable; Cuff, next behind him, projects 5 now and 14 in the playoffs."""
    client, espn = _client(0.0, back=20)
    cuff = proj("cuff", "Cal Cuff", "RB", 5.0, team="KC", opp="LV")
    client.projections = {**client.projections, "cuff": cuff}
    client.weekly_projections = {w: {**client.projections, "cuff": replace(cuff, points=14.0)} for w in (15, 16, 17)}
    catalog = client.players_catalog or {}
    client.players_catalog = {
        **catalog,
        "rb": replace(catalog["rb"], injury_status="Questionable", depth_chart_order=1),
        "cuff": PlayerMeta(player_id="cuff", name="Cal Cuff", position="RB", team="KC", depth_chart_order=2),
    }

    [item] = _held(client, espn)

    assert item.player_id == "cuff"
    assert "Back" in item.reason
