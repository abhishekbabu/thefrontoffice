"""Each call on a player's price as first made, with his figure weeks later once read, on disk.

One entry per league, beside the to-do decisions, replaced whole on each
change. Kept for a year from the last: a season's calls are graded across it.
"""

from datetime import timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.lists import KeptList
from thefrontoffice.domain.models import KeptMarketCall
from thefrontoffice.domain.ports import MarketCallStore

KEEP_FOR = timedelta(days=365)


class DiskMarketCallStore(MarketCallStore):
    def __init__(self, cache: DiskCache) -> None:
        self._kept = KeptList(cache, KeptMarketCall, KEEP_FOR)

    def calls(self, scope: str) -> list[KeptMarketCall]:
        return self._kept.read(scope)

    def save(self, scope: str, calls: list[KeptMarketCall]) -> None:
        self._kept.write(scope, calls)
