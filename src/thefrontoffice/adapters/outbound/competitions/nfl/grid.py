"""The NFL's schedule grid: every club's game in each week from one through the fantasy final.

A column is a week, the period an NFL lineup is set for. The league's
fantasy playoff weeks are marked, a club's bye is its week without a game,
and each opponent is ranked by what its defense gives up to each position the
league starts (`evidence.allowed`), so a run through the playoffs reads at a
glance. Laid out by the shared seam (`competitions/schedule_grid.py`).
"""

from collections import Counter
from collections.abc import Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions import matchups, schedule_grid
from thefrontoffice.adapters.outbound.competitions.nfl.evidence import SNAP_POSITIONS
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game
from thefrontoffice.adapters.outbound.competitions.nfl.rules import season_end
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.domain.models import GridPeriod, GridRow, ScheduleGrid

PLAYOFFS = "playoffs"
"""What a fantasy playoff week is marked as."""


def positions(slots: Sequence[str]) -> list[str]:
    """The positions a matchup is read against: those the league's starting lineup names, in its order, that a
    defense is ranked against (`evidence.SNAP_POSITIONS`) — a FLEX is several, and a kicker or defense is not one."""
    return [slot for slot in dict.fromkeys(slots) if slot in SNAP_POSITIONS]


def grid(state: Week, schedule: Mapping[int, Sequence[Game]], start: int) -> ScheduleGrid:
    """Every club's game in each week from `start` through the fantasy final, the league's playoff weeks marked,
    each opponent ranked against every position at once and against each the league starts, each club's byes
    counted and its run through the playoff weeks read in a word."""
    league = state.league
    weeks = list(range(start, season_end(league) + 1))
    playoffs = league.playoff_week_start
    periods = [
        GridPeriod(
            key=str(week),
            label=f"W{week}",
            title=f"Week {week}",
            mark=PLAYOFFS if playoffs and week >= playoffs else "",
        )
        for week in weeks
    ]
    fixtures = [(at, g.home, g.away) for at, week in enumerate(weeks) for g in schedule.get(week, [])]
    clubs = {club.upper() for games in schedule.values() for g in games for club in (g.home, g.away)}
    read = positions(league.starting_slots)
    allowed = state.evidence.allowed
    strength = schedule_grid.matchup_strengths(allowed, matchups.defenses(allowed), read)
    found = schedule_grid.rows(periods, fixtures, strength, _held(state), clubs)
    # A week the schedule lists no game in is one not yet published, not a bye for every club.
    published = [bool(schedule.get(week)) for week in weeks]

    def byes(row: GridRow) -> int:
        return sum(1 for games, listed in zip(row.games, published, strict=True) if listed and not games)

    found = schedule_grid.with_figures(found, {schedule_grid.BYES.label: byes})
    return ScheduleGrid(
        period="week",
        periods=periods,
        rows=[row.model_copy(update={"run": schedule_grid.run(row, periods)}) for row in found],
        figures=[schedule_grid.BYES],
        positions=read,
        numbered=True,
        idle="bye",
    )


def _held(state: Week) -> dict[str, tuple[int, int]]:
    """Each club's players on your roster, then on your opponent's this week, by the catalog's club."""

    def clubs(player_ids: Sequence[str]) -> Counter[str]:
        return Counter(meta.team.upper() for pid in player_ids if (meta := state.players.get(pid)) and meta.team)

    mine = clubs(state.roster.player_ids)
    theirs = clubs(state.opponent.player_ids) if state.opponent is not None else Counter[str]()
    return {club: (mine[club], theirs[club]) for club in {*mine, *theirs}}
