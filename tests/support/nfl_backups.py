"""A fantasy-playoff week with a back behind a workhorse on a club near the top of its conference.

Week 15 of a six-team bracket, so the final is week 17. Black backs up McCaffrey
on SF; the standings and schedule say how settled SF's seed is.
"""

from dataclasses import replace

from support.nfl import SLEEPER_USER_ID, proj, week_of
from thefrontoffice.adapters.outbound.competitions.nfl.evidence import Appearance, Evidence, Role
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.platforms.espn.types import Standing
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    PlayerMeta,
    SleeperLeague,
    SleeperRoster,
    WeeklyProjection,
)

PLAYOFFS = SleeperLeague(
    league_id="L1",
    name="Redraft",
    season="2026",
    total_rosters=12,
    scoring_format="pts_ppr",
    roster_positions=["RB", "WR", "BN", "BN", "BN"],
    playoff_week_start=15,
    playoff_teams=6,
)

STARTER = proj("gibbs", "Jahmyr Gibbs", "RB", 20.0, team="DET", opp="LAR")
RECEIVER = proj("golden", "Matthew Golden", "WR", 15.0, team="GB", opp="CHI")
BLACK = proj("black", "Kaelon Black", "RB", 2.4, team="SF", opp="LAR")
MCCAFFREY = PlayerMeta(
    player_id="cmc", name="Christian McCaffrey", position="RB", team="SF", depth_chart_order=1, age=30
)

SF_WEEKS = {15: "2026-12-20", 16: "2026-12-27", 17: "2027-01-03", 18: "2027-01-10"}
CHI_WEEKS = {15: "2026-12-20", 16: "2026-12-27", 17: "2027-01-03", 18: "2027-01-10"}

SETTLED = {
    "SF": Standing(club="SF", conference="NFC", wins=12, losses=1, seed=1),
    "CHI": Standing(club="CHI", conference="NFC", wins=8, losses=5, seed=2),
}
"""Four games up with four to play: SF's first seed is all but settled before week 17."""
OPEN = {
    "SF": Standing(club="SF", conference="NFC", wins=12, losses=1, seed=1),
    "CHI": Standing(club="CHI", conference="NFC", wins=11, losses=2, seed=2),
}
"""A game up with four to play: nothing settled."""

FILL_INS = (
    Appearance(week=7, team="SF", points=10.9, snap_share=0.47),
    Appearance(week=10, team="SF", points=14.6, snap_share=0.40),
    Appearance(week=12, team="SF", points=0.6, snap_share=0.16),
    Appearance(week=13, team="SF", points=4.1, snap_share=0.19),
)
"""Black's games: two with the work (12.75 a game), two without."""


def playoff_week(
    *bench: WeeklyProjection,
    standings: dict[str, Standing] = SETTLED,
    starter: PlayerMeta = MCCAFFREY,
    appearances: tuple[Appearance, ...] = FILL_INS,
    ahead: dict[str, float] | None = None,
) -> Week:
    """Week 15 with Black and `bench` on the bench, each projected `ahead` (2.4 for Black) in weeks 16 and 17."""
    fielded = [STARTER, RECEIVER, BLACK, *bench]
    roster = SleeperRoster(
        roster_id=1,
        owner_id=SLEEPER_USER_ID,
        player_ids=[p.player_id for p in fielded],
        starter_ids=[STARTER.player_id, RECEIVER.player_id],
    )
    meta = {
        p.player_id: PlayerMeta(player_id=p.player_id, name=p.name, position=p.position, team=p.team) for p in fielded
    }
    meta[BLACK.player_id] = replace(meta[BLACK.player_id], depth_chart_order=2)
    meta[starter.player_id] = starter
    rates = {BLACK.player_id: BLACK.points, **{p.player_id: p.points for p in bench}, **(ahead or {})}
    return replace(
        week_of(PLAYOFFS, roster, fielded, meta, week=15),
        evidence=Evidence(
            roles={starter.player_id: Role(position="RB", games=3, points=19.4, snap_share=0.77)},
            appearances={BLACK.player_id: appearances},
        ),
        ahead=rates,
        projected_weeks=dict.fromkeys(rates, (16, 17)),
        fixtures={"SF": SF_WEEKS, "CHI": CHI_WEEKS},
        standings=standings,
    )
