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


class DiskForecastStore(ForecastStore):
    def __init__(self, cache: DiskCache) -> None:
        self._kept = KeptList(cache, KeptForecast, KEEP_FOR)

    def forecasts(self, scope: str) -> list[KeptForecast]:
        return self._kept.read(scope)

    def save(self, scope: str, forecasts: list[KeptForecast]) -> None:
        self._kept.write(scope, forecasts)


class DiskReplayStore(ReplayStore):
    def __init__(self, cache: DiskCache) -> None:
        self._kept = KeptList(cache, ReplayedWeek, KEEP_FOR)

    def weeks(self, scope: str) -> list[ReplayedWeek]:
        return self._kept.read(scope)

    def save(self, scope: str, weeks: list[ReplayedWeek]) -> None:
        self._kept.write(scope, weeks)
