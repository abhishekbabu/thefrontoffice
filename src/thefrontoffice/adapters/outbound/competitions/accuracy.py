"""How a projection source has fared on one player: what his projection is read beside, alike in every competition.

A projection read alone is as good as its source, and a source's record differs
by player: one it reads low on runs over it week after week. Each competition
hands its own pairs — what he scored, what the source projected for that game —
and this reads the last few into one record.
"""

from collections.abc import Sequence

from thefrontoffice.domain.models import ProjectionRecord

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
