"""FPL's usage trends: minutes a match and xGI per 90 over the last four gameweeks, beside the season.

Read for the whole game at once: each finished gameweek's live feed carries every player's minutes, matches and
xGI in one request (`FPLSource.get_results`), and the catalog his season's. Nobody owns a player in FPL — any
manager can buy any of them — so whoever is not in your squad is on the market.
"""

import logging
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions import trends
from thefrontoffice.adapters.outbound.competitions.premier_league import teammates
from thefrontoffice.adapters.outbound.platforms.fpl.client import FPLSource
from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import LiveStat, Player
from thefrontoffice.domain.models import Opportunity, RoleDependence, UsageTrend, UsageTrends
from thefrontoffice.domain.models.trends import opportunity, trend

logger = logging.getLogger(__name__)

RECENT_WEEKS = 4
"""Gameweeks the recent figures cover: a month of matches, long enough that one rotation is not a role."""

RUN = 8
"""Gameweeks a row's sparkline draws, the recent ones last."""

RECENT = f"last {RECENT_WEEKS} GWs"
SEASON = "season"

MINUTES_STEP = 15.0
"""The least change in minutes a match that is a role: a sub's cameo turned into an hour, not a late change."""

XGI_STEP = 0.1
"""The least change in xGI per 90 that is a role: a chance every second match."""

MINUTES_LEAST, XGI_LEAST = 60.0, 0.25
"""The least of each that is a role worth buying: an hour a match, and a goal involvement in four matches' worth of
chances."""

PER_90_FLOOR = 90
"""Fewest minutes an xGI per 90 is read over; under a match of them a single chance is a rate."""

OUTFIELD = frozenset({"DEF", "MID", "FWD"})
"""Positions whose xGI is a role: a goalkeeper's is nought by design."""


def board(client: FPLSource, squad: Collection[int]) -> UsageTrends:
    """Your squad's trends and the biggest rising roles in the market (`trends.board`), over the finished gameweeks.

    Raises:
        FPLAPIError: a gameweek's results would not load.
    """
    finished = [g.id for g in client.get_gameweeks() if g.finished]
    window = finished[-RUN:]
    results = client.get_results(window) if window else {}
    weeks = [results[week] for week in window]
    matches = _matches(client, len(finished))
    catalog = client.get_players()
    found = [
        row
        for player in catalog.values()
        if (row := read(player, weeks, played=matches(player.team), mine=player.id in squad)) is not None
    ]

    def reasons(rows: Sequence[UsageTrend]) -> dict[str, RoleDependence]:
        """The rising rows' teammate splits, read in one batch for them alone (`teammates.read`): each costs a player
        summary for him and each regular at his club, kept until another gameweek finishes."""
        shown = [catalog[int(t.player_id)] for t in rows]
        roles = teammates.read(client, shown) if shown else None
        found = {str(p.id): trends.boosted(roles.dependences(p)) for p in shown} if roles else {}
        return {pid: role for pid, role in found.items() if role is not None}

    return trends.board(found, recent=RECENT, season=SEASON, reasons=reasons)


def _matches(client: FPLSource, finished: int) -> Callable[[str], int]:
    """Each club's matches played this season, which a player's season minutes are a match over: a double counts
    twice and a blank not at all. The finished gameweeks for every club where the season's fixtures will not load."""
    try:
        fixtures = [f for f in client.get_season_fixtures() if f.finished]
    except FPLAPIError as e:
        logger.warning(f"Reading season minutes a gameweek, the season's fixtures would not load: {e}")
        return lambda club: finished
    played = Counter(club for f in fixtures for club in (f.home, f.away))
    return lambda club: played.get(club, 0)


def read(player: Player, weeks: Sequence[Mapping[int, LiveStat]], *, played: int, mine: bool) -> UsageTrend | None:
    """His trend over `weeks` (oldest first), where his club played in `RECENT_WEEKS` of them and he was on for some;
    `played` is his club's matches this season, which his season's minutes are spread over."""
    lines = [week.get(player.id, LiveStat(points=0, minutes=0)) for week in weeks]
    recent = [line for line in lines[-RECENT_WEEKS:] if line.matches]
    if not recent or not any(line.minutes for line in recent) or not played:
        return None
    return trend(
        player_id=str(player.id),
        name=player.name,
        position=player.position,
        team=player.team,
        status="" if player.status == "a" else player.status.upper(),
        held="mine" if mine else "free",
        games=len(recent),
        measures=measures(player, lines, recent, played),
        starts=[line.starts > 0 for line in lines if line.matches],
    )


def measures(player: Player, lines: Sequence[LiveStat], recent: Sequence[LiveStat], played: int) -> list[Opportunity]:
    """His minutes a match and, outfield, his xGI per 90: `recent` beside his season, `lines` for the sparkline."""
    found = [
        opportunity(
            "Min",
            sum(line.minutes for line in recent) / sum(line.matches for line in recent),
            player.minutes / played,
            step=MINUTES_STEP,
            least=MINUTES_LEAST,
            run=[line.minutes / line.matches for line in lines if line.matches],
        )
    ]
    minutes = sum(line.minutes for line in recent)
    if player.position in OUTFIELD and minutes >= PER_90_FLOOR and player.minutes >= PER_90_FLOOR:
        found.append(
            opportunity(
                "xGI/90",
                90 * sum(line.involvements for line in recent) / minutes,
                90 * player.expected_goal_involvements / player.minutes,
                step=XGI_STEP,
                least=XGI_LEAST,
                run=[90 * line.involvements / line.minutes if line.minutes else 0.0 for line in lines if line.matches],
            )
        )
    return found
