"""Each week's reserve and taxi slots of your football players, by league, on disk (`nfl/reserves.ReserveLog`).

Beside the to-do decisions and the pre-game projections, since like them it is
the app's own record rather than a platform's response: Sleeper keeps a roster's
slots only as they are now. Kept for a season; a Sleeper league's id is the season's.
"""

from datetime import timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache

KEEP_FOR = timedelta(days=200)
"""A season and its playoffs: a lineup is judged only within the season it was set in."""

PREFIX = "nfl-reserve:"


class DiskReserveLog:
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def week(self, league_id: str, week: int) -> dict[str, bool] | None:
        stored = self._cache.get(f"{PREFIX}{league_id}:{week}", KEEP_FOR)
        return {str(pid): bool(held) for pid, held in stored.items()} if isinstance(stored, dict) else None

    def keep(self, league_id: str, week: int, reserved: dict[str, bool]) -> None:
        self._cache.set(f"{PREFIX}{league_id}:{week}", reserved)
