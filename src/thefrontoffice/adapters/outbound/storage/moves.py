"""The moves the app suggested and the manager made, on disk.

One entry per league holding its moves, replaced whole on each change, like
the to-do decisions beside it: read together, and never more than a page of
them. Kept for a season, which is as long as how a move went means anything.
"""

from datetime import timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.domain.models import LoggedMove
from thefrontoffice.domain.ports import MoveStore

KEEP_FOR = timedelta(days=270)


class DiskMoveStore(MoveStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def moves(self, scope: str) -> list[LoggedMove]:
        stored = self._cache.get(scope, KEEP_FOR) or []
        return [LoggedMove.model_validate(move) for move in stored]

    def save(self, scope: str, moves: list[LoggedMove]) -> None:
        self._cache.set(scope, [move.model_dump(mode="json") for move in moves])
