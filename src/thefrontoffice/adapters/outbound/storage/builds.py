"""The build each league's manager chose, on disk.

One entry per league, beside the to-do decisions, replaced whole on each
change. Kept for a year from the last change: a build outlasts the season it
was chosen in only by being chosen again.
"""

from datetime import timedelta

from pydantic import ValidationError

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.domain.models import Build
from thefrontoffice.domain.ports import BuildStore

KEEP_FOR = timedelta(days=365)


class DiskBuildStore(BuildStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def build(self, scope: str) -> Build | None:
        stored = self._cache.get(scope, KEEP_FOR)
        try:
            return Build.model_validate(stored) if isinstance(stored, dict) else None
        except ValidationError:
            return None

    def save(self, scope: str, build: Build) -> None:
        self._cache.set(scope, build.model_dump(mode="json"))
