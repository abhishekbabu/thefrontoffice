"""Each player's projected line for each game as first read before it tipped off: what Sleeper's record on him
(`accuracy.track_record`) is read against.

Sleeper serves NBA projections a game at a time, for the days ahead only: a game
once played has none to read back. So whenever they are read, every game yet to
tip off has its projected line kept the first time it is seen, and never changed
after (`record`). His drawer then sets each game he has played beside the line
kept for it (`pairs`).
"""

from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.nba.rules import Line, line
from thefrontoffice.adapters.outbound.platforms.sleeper.types import GameProjection, NBAGameLog
from thefrontoffice.domain.models import ProjectedGame

SOURCE = "Sleeper"
"""Whose projections are kept: what his drawer names the record by."""


@dataclass(frozen=True)
class Kept:
    """One game's projected line for one player, as first read before it tipped off."""

    stats: dict[str, float]
    """Sleeper's box-score keys, as its projection gives them."""

    kept_at: datetime
    """When it was read: aware, UTC."""


class GameProjectionLog(Protocol):
    """Each day's pre-game projected lines, by Sleeper's player id: kept on disk by `storage/projections.py`."""

    def day(self, day: date) -> dict[str, Kept]:
        """That day's kept lines; nobody for a day nothing was kept for."""
        ...

    def keep(self, day: date, kept: dict[str, Kept]) -> None:
        """Keep these as the day's, replacing what was kept for it."""
        ...


def record(
    log: GameProjectionLog, rows: Iterable[GameProjection], today: date, waiting: Collection[str], now: datetime
) -> None:
    """Keep each game's projected line the first time it is read before tip-off: a game after `today`, or one
    `today` whose club (Sleeper's abbreviation) is `waiting` to tip off. A game projected nothing — he is ruled
    out — is not kept, and nothing kept is overwritten."""
    fresh: dict[date, dict[str, Kept]] = {}
    for row in rows:
        day = parse_day(row.date)
        if day is None or not row.stats or day < today or (day == today and row.team.upper() not in waiting):
            continue
        fresh.setdefault(day, {})[row.player_id] = Kept(dict(row.stats), now)
    for day, seen in fresh.items():
        kept = log.day(day)
        if new := {pid: line for pid, line in seen.items() if pid not in kept}:
            log.keep(day, kept | new)


def pairs(
    log: GameProjectionLog, games: Sequence[NBAGameLog], value: Callable[[Line], float | None]
) -> list[tuple[float, float]]:
    """Each game he played, oldest first, beside the line kept for it before tip-off, both valued by `value`;
    a game none was kept for, or that `value` cannot read, is left out."""
    found = []
    for game in sorted(games, key=lambda g: g.date):
        day = parse_day(game.date)
        kept = log.day(day).get(game.player_id) if day is not None else None
        if kept is None:
            continue
        scored, projected = value(line(game.stats)), value(line(kept.stats))
        if scored is not None and projected is not None:
            found.append((scored, projected))
    return found


def projected_games(
    log: GameProjectionLog,
    roster: Iterable[tuple[str, str, str, Sequence[NBAGameLog]]],
    value: Callable[[Line], float | None],
) -> list[ProjectedGame]:
    """Every game each of `roster` — his id, name, positions as the league prints them ('PF,C') and his games —
    played beside the line kept for it (`pairs`), filed under the first position he is listed at."""
    return [
        ProjectedGame(player_id=pid, player=name, position=position.split(",")[0], projected=projected, scored=scored)
        for pid, name, position, games in roster
        for scored, projected in pairs(log, games, value)
    ]
