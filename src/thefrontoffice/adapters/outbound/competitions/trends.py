"""A league's board of usage trends, as every competition picks it: what shows, in which order, and why.

Each competition reads its own shares of the game — minutes and usage, snaps and targets, minutes and xGI — into
`UsageTrend`s for everyone it can place; which way each moved and what a breakout is are the domain's
(`domain/models/trends.py`). This picks the board from them, so every league shows the same rows by the same rule,
and says why a role grew where a teammate's absence explains it.
"""

from collections.abc import Callable, Iterable, Sequence

from thefrontoffice.domain.models import RoleDependence, UsageTrend, UsageTrends

LIMIT = 15
"""The most rising roles shown from the wire, and again from the league's other rosters: past that, the rises are
small enough that the board is a list of everyone."""


def board(
    trends: Iterable[UsageTrend],
    *,
    recent: str,
    season: str,
    reason: Callable[[UsageTrend], RoleDependence | None] = lambda _: None,
    limit: int = LIMIT,
    watchable: bool = False,
) -> UsageTrends:
    """Every one of yours, rising or not, and the `limit` biggest rising roles held by nobody and by rivals; the
    biggest lift first, breakouts ahead of the rest. `reason` is read for the rows shown alone, since a teammate
    split is the costliest thing a row carries. `watchable` where a free agent can be starred."""
    found = list(trends)
    mine = [t for t in found if t.held == "mine"]
    others = [
        t
        for held in ("free", "rival")
        for t in sorted((t for t in found if t.held == held and t.rising), key=lambda t: -t.lift)[:limit]
    ]
    shown = sorted([*mine, *others], key=lambda t: (not t.breakout, -t.lift, t.name))
    return UsageTrends(
        recent=recent,
        season=season,
        trends=[t.model_copy(update={"reason": t.reason or reason(t)}) for t in shown],
        watchable=watchable,
    )


def boosted(dependences: Sequence[RoleDependence]) -> RoleDependence | None:
    """The teammate whose absence his role grew in, and who is out now: the first reading that says so."""
    return next((d for d in dependences if d.direction == "boosted"), None)


def mean(values: Sequence[float]) -> float:
    """The average of `values`; nought for none, which no caller reads as a figure (it has no games to show)."""
    return sum(values) / len(values) if values else 0.0
