"""Each day's public signals of a league's players on disk (`competitions/perceived.RankLog`): the platform's
own rank, the season's and the draft's, as read that day; and ESPN's injury report as it stood that day.

Beside the to-do decisions and the day log, since like them it is the app's own
record: a platform publishes a player's rank now, never what it was the day a
trade was made, and ESPN only today's injury report, so a day before the first
kept has no ESPN read. One entry per league a day, replaced on each read; kept a year.
"""

from collections.abc import Mapping, Sequence
from datetime import date, timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.perceived import Reported

KEEP_FOR = timedelta(days=365)
"""A season and the one after it: a trade is priced only within its own season."""

PREFIX = "ranks:"
REPORTS = "reports:"


class DiskRankLog:
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def signals(self, league_id: str, day: date) -> dict[str, list[float]]:
        stored = self._cache.get(f"{PREFIX}{league_id}:{day.isoformat()}", KEEP_FOR)
        if not isinstance(stored, dict):
            return {}
        return {
            str(key): [float(found) for found in found_signals if isinstance(found, int | float)]
            for key, found_signals in stored.items()
            if isinstance(found_signals, list)
        }

    def keep(self, league_id: str, day: date, signals: Mapping[str, Sequence[float]]) -> None:
        self._cache.set(f"{PREFIX}{league_id}:{day.isoformat()}", {key: list(found) for key, found in signals.items()})

    def reports(self, league_id: str, day: date) -> dict[str, Reported]:
        stored = self._cache.get(f"{REPORTS}{league_id}:{day.isoformat()}", KEEP_FOR)
        if not isinstance(stored, dict):
            return {}
        return {
            str(key): Reported(
                status=str(row.get("status", "")),
                returns=date.fromisoformat(back) if isinstance(back := row.get("returns"), str) else None,
                note=str(row.get("note", "")),
            )
            for key, row in stored.items()
            if isinstance(row, dict)
        }

    def keep_reports(self, league_id: str, day: date, reports: Mapping[str, Reported]) -> None:
        self._cache.set(
            f"{REPORTS}{league_id}:{day.isoformat()}",
            {
                key: {
                    "status": row.status,
                    "returns": row.returns.isoformat() if row.returns else None,
                    "note": row.note,
                }
                for key, row in reports.items()
            },
        )
