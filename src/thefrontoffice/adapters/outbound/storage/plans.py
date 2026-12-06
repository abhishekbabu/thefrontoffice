"""The moves each league's manager planned for a later day, on disk.

One entry per league beside the to-do decisions, replaced whole on each
change. Kept for a season from the last change: a plan is for days to come,
and one nobody has touched in that long is for a season gone.
"""

from datetime import timedelta

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.domain.models import PlannedMove
from thefrontoffice.domain.ports import RosterPlanStore

KEEP_FOR = timedelta(days=180)


class DiskPlanStore(RosterPlanStore):
    def __init__(self, cache: DiskCache) -> None:
        self._cache = cache

    def moves(self, scope: str) -> list[PlannedMove]:
        stored = self._cache.get(scope, KEEP_FOR)
        return [PlannedMove.model_validate(move) for move in stored] if isinstance(stored, list) else []

    def save(self, scope: str, moves: list[PlannedMove]) -> None:
        # Whether a move is void or done is read against the rosters and the log as they stand, never kept.
        self._cache.set(scope, [move.model_dump(mode="json", exclude={"void", "done"}) for move in moves])
