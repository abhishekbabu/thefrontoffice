"""The calls on offers evaluated, on disk.

One entry per league, beside the to-do decisions, replaced whole on each
call. Kept for a year from the last: the trade log reads a season of them.
"""

from datetime import timedelta

from pydantic import TypeAdapter, ValidationError

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.domain.models import KeptVerdict
from thefrontoffice.domain.ports import VerdictStore

KEEP_FOR = timedelta(days=365)

_VERDICTS = TypeAdapter(list[KeptVerdict])


class DiskVerdictStore(VerdictStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def verdicts(self, scope: str) -> list[KeptVerdict]:
        """Every call kept under `scope`; none where none is, or what is kept no longer reads as calls."""
        stored = self._cache.get(scope, KEEP_FOR)
        if stored is None:
            return []
        try:
            return _VERDICTS.validate_python(stored)
        except ValidationError:
            return []

    def save(self, scope: str, verdicts: list[KeptVerdict]) -> None:
        self._cache.set(scope, _VERDICTS.dump_python(verdicts, mode="json"))
