"""A list of the app's own records on disk, one entry per scope, replaced whole on each change.

What the accuracy page's stores share: each keeps a season of small records per
league, read back through their model, and treats what no longer reads as one
as nothing kept rather than as a failure.
"""

from datetime import timedelta

from pydantic import BaseModel, TypeAdapter, ValidationError

from thefrontoffice.adapters.outbound.cache import DiskCache


class KeptList[T: BaseModel]:
    def __init__(self, cache: DiskCache, model: type[T], keep_for: timedelta) -> None:
        self._cache = cache
        self._adapter = TypeAdapter(list[model])
        self._keep_for = keep_for

    def read(self, scope: str) -> list[T]:
        """Everything kept under `scope`; none where nothing is, or what is kept no longer reads as the model."""
        stored = self._cache.get(scope, self._keep_for)
        if stored is None:
            return []
        try:
            return self._adapter.validate_python(stored)
        except ValidationError:
            return []

    def write(self, scope: str, items: list[T]) -> None:
        self._cache.set(scope, self._adapter.dump_python(items, mode="json"))
