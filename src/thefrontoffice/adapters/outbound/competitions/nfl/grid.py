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
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game, Team
from thefrontoffice.adapters.outbound.competitions.nfl.rules import season_end
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.domain.models import GridPeriod, GridRow, GridStrength, ScheduleGrid

PLAYOFFS = "playoffs"
"""What a fantasy playoff week is marked as."""


def positions(slots: Sequence[str]) -> list[str]:
    """The positions a matchup is read against: those the league's starting lineup names, in its order, that a
    defense is ranked against (`evidence.SNAP_POSITIONS`) — a FLEX is several, and a kicker or defense is not one."""
    return [slot for slot in dict.fromkeys(slots) if slot in SNAP_POSITIONS]


def grid(
    state: Week, schedule: Mapping[int, Sequence[Game]], start: int, opponents: Mapping[int, Team] | None = None
) -> ScheduleGrid:
    """Every club's game in each week from `start` through the fantasy final, the league's playoff weeks marked,
    each opponent ranked against every position at once and against each the league starts, each club's byes
    counted and its run through the playoff weeks read in a word.

    Each week reads its defenses as they stood entering it, where the season's lines reach it; a week after the next
    to be played reads them as of the latest week played, and says so. Each week marks the clubs its fantasy
    opponent (`opponents`, by week) has players on.
    """
    league = state.league
    weeks = list(range(start, season_end(league) + 1))
    playoffs = league.playoff_week_start
    periods = [
        GridPeriod(
            key=str(week),
            label=f"W{week}",
            title=f"Week {week}",
            mark=PLAYOFFS if playoffs and week >= playoffs else "",
            facing=_facing(state, (opponents or {}).get(week))[0],
            against=_facing(state, (opponents or {}).get(week))[1],
        )
        for week in weeks
    ]
    fixtures = [(at, g.home, g.away) for at, week in enumerate(weeks) for g in schedule.get(week, [])]
    clubs = {club.upper() for games in schedule.values() for g in games for club in (g.home, g.away)}
    read = positions(league.starting_slots)
    by_week, note = _strengths(state, weeks, read)
    found = schedule_grid.rows(periods, fixtures, _unranked, _held(state), clubs, by_period=by_week)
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
        note=note,
    )


def _strengths(state: Week, weeks: Sequence[int], read: Sequence[str]) -> tuple[list[schedule_grid.Strengths], str]:
    """How hard each defense is in each of `weeks`: as it stood entering the week where the season's lines reach it,
    else (a week after the next to be played) as of the latest week played, said in each detail and in a note."""
    evidence = state.evidence
    latest = evidence.latest

    def as_of(week: int, basis: str = "") -> schedule_grid.Strengths:
        allowed = evidence.allowed_before(week) if evidence.lines else evidence.allowed
        return schedule_grid.matchup_strengths(allowed, matchups.defenses(allowed), read, basis)

    ahead = [week for week in weeks if latest and week > latest + 1]
    current = as_of(latest + 1, f"rank as of W{latest}") if ahead else None
    by_week = [current if current is not None and week in ahead else as_of(week) for week in weeks]
    note = f"Weeks after W{latest + 1} read each defense as of W{latest}." if ahead else ""
    return by_week, note


def _unranked(club: str) -> list[GridStrength]:
    return []


def _facing(state: Week, opponent: Team | None) -> tuple[str, dict[str, int]]:
    """A week's fantasy opponent, by name, and its players on each club; nothing where there is none."""
    if opponent is None:
        return "", {}
    clubs = Counter(meta.team.upper() for pid in opponent.player_ids if (meta := state.players.get(pid)) and meta.team)
    return state.team_name(opponent), dict(clubs)


def _held(state: Week) -> dict[str, tuple[int, int]]:
    """Each club's players on your roster, by the catalog's club; an opponent's are marked week by week instead."""
    mine = Counter(
        meta.team.upper() for pid in state.roster.player_ids if (meta := state.players.get(pid)) and meta.team
    )
    return {club: (count, 0) for club, count in mine.items()}
