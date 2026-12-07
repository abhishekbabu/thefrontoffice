"""The leagues the manager pinned, on disk.

One entry across every competition, beside the to-do decisions, replaced whole
on each change. Kept for a year from the last change: a pin outlasts the season
it was made in only by being renewed.
"""

from datetime import timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.domain.models import PinnedLeague
from thefrontoffice.domain.ports import LeaguePinStore

KEEP_FOR = timedelta(days=365)
SCOPE = "pins:leagues"


class DiskLeaguePinStore(LeaguePinStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def pinned(self) -> list[PinnedLeague]:
        stored = self._cache.get(SCOPE, KEEP_FOR)
        return [PinnedLeague.model_validate(league) for league in stored] if isinstance(stored, list) else []

    def save(self, leagues: list[PinnedLeague]) -> None:
        self._cache.set(SCOPE, [league.model_dump(mode="json") for league in leagues])
