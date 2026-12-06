"""Pre-game projections on disk: each period's figure a player (`accuracy.ProjectionLog`: NFL weeks, FPL
gameweeks), and each day's projected line a game (`nba/pregame.py`).

Beside the to-do decisions and the depth chart's starters, since like them it is
the app's own record rather than a platform's response. Kept for a season.
"""

from datetime import UTC, date, datetime, timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.nba.pregame import Kept
from thefrontoffice.adapters.outbound.platforms.timestamps import parse_utc

KEEP_FOR = timedelta(days=200)
"""A season and its playoffs: a slump or a record reads no game older than the season it is in."""

PREFIX = "nfl-pregame:"

FPL_PREFIX = "fpl-xp:"

NBA_PREFIX = "nba-projected:"


class DiskProjectionLog:
    """One competition's, under its own `prefix`."""

    def __init__(self, cache: DiskCache, prefix: str = PREFIX) -> None:
        self._cache = cache
        self._prefix = prefix

    def week(self, season: str, week: int) -> dict[str, float] | None:
        stored = self._cache.get(f"{self._prefix}{season}:{week}", KEEP_FOR)
        return {str(pid): float(points) for pid, points in stored.items()} if isinstance(stored, dict) else None

    def keep(self, season: str, week: int, projections: dict[str, float]) -> None:
        self._cache.set(f"{self._prefix}{season}:{week}", projections)


class DiskGameProjectionLog:
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def day(self, day: date) -> dict[str, Kept]:
        stored = self._cache.get(f"{NBA_PREFIX}{day.isoformat()}", KEEP_FOR)
        if not isinstance(stored, dict):
            return {}
        return {
            str(pid): Kept(
                {str(key): float(value) for key, value in row["stats"].items()}, parse_utc(str(row["kept_at"]))
            )
            for pid, row in stored.items()
            if isinstance(row, dict) and isinstance(row.get("stats"), dict) and "kept_at" in row
        }

    def keep(self, day: date, kept: dict[str, Kept]) -> None:
        self._cache.set(
            f"{NBA_PREFIX}{day.isoformat()}",
            {pid: {"stats": line.stats, "kept_at": _iso(line.kept_at)} for pid, line in kept.items()},
        )


def _iso(at: datetime) -> str:
    """An aware instant as ISO text, in UTC."""
    return at.astimezone(UTC).isoformat()
