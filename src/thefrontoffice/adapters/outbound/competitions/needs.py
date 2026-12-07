"""What each team is short of, has to spare, and has coming back with no room for, as every competition reads it.

Each competition hands over its own figures — a category league's season
rates, a points league's points by position (`by_position`) — and the
returns its injury source dates; this says how they become needs: each
team's figure against the league's, in the league's spread, and a return
counted as a crunch only past the open spots a roster has for it.
"""

import statistics
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from thefrontoffice.adapters.outbound.competitions.dates import day_month
from thefrontoffice.domain.models import ContestFormat, PlayerRef, TeamNeeds

WEAK_BELOW = -0.5
"""How far under the league's average, in its spread, a team must sit in a margin for it to be a need."""

SPARE_ABOVE = 0.5
"""How far over it a team must sit for a margin to be one it can spare."""

NAMED = 3
"""The most needs, or spares, a team is said to have: the furthest out; more is a list nobody pitches on."""

MIN_TEAMS = 4
"""The fewest teams a margin is read across: fewer is no league to stand against."""

RETURNING = timedelta(days=7)
"""How soon a hurt player must be due back to count toward a crunch: within a matchup week."""


def standing(
    figures: Mapping[str, Mapping[str, float]], fewer_wins: Collection[str] = ()
) -> dict[str, dict[str, float]]:
    """Each team's distance from the league's average in each margin, in the league's spread, more being better.

    `figures` holds each team's figure by margin; a margin won by less (`fewer_wins`) is read the other way. One
    fewer than `MIN_TEAMS` carry, or with no spread across them, is left out.
    """
    margins = {margin for team in figures.values() for margin in team}
    found: dict[str, dict[str, float]] = {team: {} for team in figures}
    for margin in margins:
        values = [team[margin] for team in figures.values() if margin in team]
        if len(values) < MIN_TEAMS or not (spread := statistics.pstdev(values)):
            continue
        mean = statistics.fmean(values)
        sign = -1.0 if margin in fewer_wins else 1.0
        for team, held in figures.items():
            if margin in held:
                found[team][margin] = sign * (held[margin] - mean) / spread
    return found


def by_position(players: Iterable[tuple[Collection[str], float]]) -> dict[str, float]:
    """A points league's figure in each position: what a team's players give a game there, summed.

    Each player is his positions and his points a game. One eligible at
    several counts a share at each — a guard at both PG and SG gives half his
    points to each — so a team is never read as deep at two positions on one
    man's points. One with no position counts nowhere.
    """
    found: dict[str, float] = {}
    for positions, points in players:
        for position in positions:
            found[position] = found.get(position, 0.0) + points / len(positions)
    return found


def weak(stands: Mapping[str, float]) -> list[str]:
    """The margins at or under `WEAK_BELOW`, weakest first: at most `NAMED`."""
    below = [margin for margin, z in stands.items() if z <= WEAK_BELOW]
    return sorted(below, key=lambda margin: stands[margin])[:NAMED]


def spare(stands: Mapping[str, float]) -> list[str]:
    """The margins at or over `SPARE_ABOVE`, strongest first: at most `NAMED`."""
    above = [margin for margin, z in stands.items() if z >= SPARE_ABOVE]
    return sorted(above, key=lambda margin: -stands[margin])[:NAMED]


@dataclass(frozen=True)
class Returning:
    """A player on an injured slot, and the day he is due back; None where nobody says."""

    player_id: str
    name: str
    back: date | None


def crunch(returning: Sequence[Returning], room: int, today: date) -> list[PlayerRef]:
    """The players due back within `RETURNING` beyond the `room` the roster has for them, soonest first.

    A return the roster has an open spot for is no crunch; the rest each
    need a drop, or a trade that sends two out for one.
    """
    soon = sorted(
        (player for player in returning if player.back is not None and player.back <= today + RETURNING),
        key=lambda player: (player.back, player.name),
    )
    return [
        PlayerRef(player_id=player.player_id, name=player.name, detail=f"back ~{day_month(player.back)}")
        for player in soon[max(0, room) :]
        if player.back is not None
    ]


def needs(
    team_id: str,
    team: str,
    stands: Mapping[str, float],
    *,
    format: ContestFormat,
    is_mine: bool = False,
    crunched: Sequence[PlayerRef] = (),
    fewer_wins: Collection[str] = (),
) -> TeamNeeds:
    """One team's needs from its standing in each margin and its crunch; `fewer_wins`, the margins won by less."""
    return TeamNeeds(
        team_id=team_id,
        team=team,
        is_mine=is_mine,
        format=format,
        weak=weak(stands),
        spare=spare(stands),
        fewer_wins=sorted(fewer_wins),
        crunch=list(crunched),
    )
