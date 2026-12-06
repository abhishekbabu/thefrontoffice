"""How a projection source has fared on one player: what his projection is read beside, alike in every competition.

A projection read alone is as good as its source, and a source's record differs
by player: one it reads low on runs over it week after week. A platform serves
back few projections of games played, so a competition keeps each as first read
before the game (`nfl/pregame.py`, `nba/pregame.py`, `premier_league/pregame.py`); any that does hands its
pairs — what he scored, what the source projected for that game — and this reads
the last few into the record his drawer lists (`records`).
"""

from collections.abc import Sequence
from typing import Protocol

from thefrontoffice.domain.models import ProjectionRecord


class ProjectionLog(Protocol):
    """Each period's projection of each player, by his id, as kept before it was played: on disk by
    `storage/projections.py`, one prefix a competition (`nfl/pregame.py`, `premier_league/pregame.py`)."""

    def week(self, season: str, week: int) -> dict[str, float] | None:
        """That period's kept projections; None for one nothing was kept for."""
        ...

    def keep(self, season: str, week: int, projections: dict[str, float]) -> None:
        """Keep these as the period's, replacing what was kept for it."""
        ...


RECENT_GAMES = 6
"""The games a record is read over: his last six projected, recent enough to be his current role, enough that
one blow-up game does not read as the source's habit."""


def track_record(source: str, games: Sequence[tuple[float, float]]) -> ProjectionRecord | None:
    """`source`'s record over his last `RECENT_GAMES` of `games`, each what he scored and what it projected,
    oldest first; a game it projected nothing for counts for nothing. None where none is left."""
    recent = [(scored, projected) for scored, projected in games if projected > 0][-RECENT_GAMES:]
    if not recent:
        return None
    projected = sum(p for _, p in recent)
    return ProjectionRecord(
        source=source,
        games=len(recent),
        miss=sum(abs(scored - p) for scored, p in recent) / len(recent),
        lean=sum(scored for scored, _ in recent) / projected - 1,
    )


def records(source: str, games: Sequence[tuple[float, float]]) -> list[ProjectionRecord]:
    """`source`'s record as his drawer lists it (`PlayerDetail.track_record`): one, or none before any game it
    projected (`track_record`)."""
    found = track_record(source, games)
    return [found] if found else []
