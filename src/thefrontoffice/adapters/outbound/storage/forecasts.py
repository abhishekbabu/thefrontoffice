"""Each week's chance as first forecast, with the week's result once settled, and each finished week replayed after
the fact, on disk.

One entry per league each, beside the to-do decisions, replaced whole on each
change: a season is a few dozen weeks. Kept for a year from the last: the
accuracy page reads a season of them.
"""

from datetime import timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.lists import KeptList
from thefrontoffice.domain.models import KeptForecast, ReplayedWeek
from thefrontoffice.domain.ports import ForecastStore, ReplayStore

KEEP_FOR = timedelta(days=365)

SCOPES = "forecasts:scopes"
"""Where the scopes anything is kept under are listed: the cache is read by key, never listed."""


class DiskForecastStore(ForecastStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache
        self._kept = KeptList(cache, KeptForecast, KEEP_FOR)

    def forecasts(self, scope: str) -> list[KeptForecast]:
        return self._kept.read(scope)

    def save(self, scope: str, forecasts: list[KeptForecast]) -> None:
        self._kept.write(scope, forecasts)
        listed = self.scopes()
        if scope not in listed:
            self._cache.set(SCOPES, [*listed, scope])

    def scopes(self) -> list[str]:
        stored = self._cache.get(SCOPES, KEEP_FOR)
        return [str(scope) for scope in stored] if isinstance(stored, list) else []


class DiskReplayStore(ReplayStore):
    def __init__(self, cache: DiskCache) -> None:
        self._kept = KeptList(cache, ReplayedWeek, KEEP_FOR)

    def weeks(self, scope: str) -> list[ReplayedWeek]:
        return self._kept.read(scope)

    def save(self, scope: str, weeks: list[ReplayedWeek]) -> None:
        self._kept.write(scope, weeks)
