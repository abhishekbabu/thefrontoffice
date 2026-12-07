"""Each week's chance as first forecast, on disk, with the week's result once settled.

One entry per league, beside the to-do decisions, replaced whole on each
change: a season is a few dozen weeks. Kept for a year from the last: the
accuracy page reads a season of them.
"""

from datetime import timedelta

from pydantic import TypeAdapter, ValidationError

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.domain.models import KeptForecast
from thefrontoffice.domain.ports import ForecastStore

KEEP_FOR = timedelta(days=365)

_FORECASTS = TypeAdapter(list[KeptForecast])


class DiskForecastStore(ForecastStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def forecasts(self, scope: str) -> list[KeptForecast]:
        """Every week kept under `scope`; none where none is, or what is kept no longer reads as forecasts."""
        stored = self._cache.get(scope, KEEP_FOR)
        if stored is None:
            return []
        try:
            return _FORECASTS.validate_python(stored)
        except ValidationError:
            return []

    def save(self, scope: str, forecasts: list[KeptForecast]) -> None:
        self._cache.set(scope, _FORECASTS.dump_python(forecasts, mode="json"))
