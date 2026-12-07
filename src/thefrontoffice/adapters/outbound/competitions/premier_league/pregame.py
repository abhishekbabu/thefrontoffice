"""Each player's xP for each gameweek as it stood at the deadline: what FPL's record on him
(`accuracy.track_record`) is read against.

FPL publishes its projection only for the gameweek ahead (`ep_next`) and the
one being played (`ep_this`), with no history of either. So whenever the
players are read before a deadline, each one's `ep_next` is kept as the
gameweek's (`record`), the last read before the deadline replacing earlier
ones: FPL revises it through the week as news lands, and the figure a manager
picked on is the one closest to the deadline. Nothing is kept once it passes.
His drawer then sets each finished gameweek he played beside the xP kept for
it (`pairs`).
"""

from collections.abc import Iterable, Sequence
from datetime import datetime

from thefrontoffice.adapters.outbound.competitions.accuracy import ProjectionLog
from thefrontoffice.adapters.outbound.platforms.fpl.types import Gameweek, Player, PlayerGame

SOURCE = "FPL xP"
"""Whose projections are kept: what his drawer names the record by."""


def season_of(gameweeks: Sequence[Gameweek]) -> str:
    """The season the gameweeks make up, by the year its first deadline falls in: '2026' for 2026/27."""
    return str(min(g.deadline for g in gameweeks).year) if gameweeks else ""


def record(log: ProjectionLog, gameweeks: Sequence[Gameweek], players: Iterable[Player], now: datetime) -> None:
    """Keep each player's `ep_next` as the xP of the gameweek whose deadline is next, over what an earlier read
    kept for it; a player projected nothing is not kept, and nothing is kept with no deadline ahead. Written only
    where a figure moved."""
    ahead = min((g for g in gameweeks if g.deadline > now), key=lambda g: g.deadline, default=None)
    if ahead is None:
        return
    season = season_of(gameweeks)
    kept = log.week(season, ahead.id) or {}
    fresh = {str(p.id): p.expected_points for p in players if p.expected_points > 0}
    if any(kept.get(pid) != xp for pid, xp in fresh.items()):
        log.keep(season, ahead.id, kept | fresh)


def weekly(
    log: ProjectionLog, gameweeks: Sequence[Gameweek], player_id: int, games: Sequence[PlayerGame]
) -> list[tuple[int, float, float]]:
    """Each finished gameweek he played, oldest first, as the gameweek, his points and the xP kept for it — a
    double gameweek's two matches summed, as its xP counts both; one none was kept for is left out."""
    season = season_of(gameweeks)
    finished = sorted(g.id for g in gameweeks if g.finished)
    found = []
    for event in finished:
        played = [game.points for game in games if game.event == event]
        projected = (log.week(season, event) or {}).get(str(player_id))
        if played and projected is not None:
            found.append((event, float(sum(played)), projected))
    return found


def pairs(
    log: ProjectionLog, gameweeks: Sequence[Gameweek], player_id: int, games: Sequence[PlayerGame]
) -> list[tuple[float, float]]:
    """Each finished gameweek he played as his points beside the xP kept for it (`weekly`)."""
    return [(scored, projected) for _, scored, projected in weekly(log, gameweeks, player_id, games)]
