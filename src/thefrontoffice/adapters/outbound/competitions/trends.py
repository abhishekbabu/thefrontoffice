"""A league's board of usage trends, as every competition picks it: what shows, in which order, and why.

Each competition reads its own shares of the game — minutes and usage, snaps and targets, minutes and xGI — into
`UsageTrend`s for everyone it can place; which way each moved and what a breakout is are the domain's
(`domain/models/trends.py`). This picks the board from them, so every league shows the same rows by the same rule,
and says why a role grew where a teammate's absence explains it.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence

from thefrontoffice.domain.models import RoleDependence, UsageTrend, UsageTrends

LIMIT = 15
"""The most rising roles shown from the wire, and again from the league's other rosters: past that, the rises are
small enough that the board is a list of everyone."""


Reasons = Callable[[Sequence[UsageTrend]], Mapping[str, RoleDependence]]
"""Each rising row's reason by player id, read for the rows shown at once: a teammate split is the costliest thing a
row carries, and one batch of reads is cheaper than one per row."""


def board(
    trends: Iterable[UsageTrend],
    *,
    recent: str,
    season: str,
    reasons: Reasons = lambda _: {},
    limit: int = LIMIT,
    watchable: bool = False,
) -> UsageTrends:
    """Every one of yours, rising or not, and the `limit` biggest rising roles held by nobody and by rivals; the
    biggest lift first, breakouts ahead of the rest — also in what the cap keeps, so no breakout is cut for a bigger
    plain rise. `reasons` is read once, for the rising rows shown alone. Every
    rising role on the wire is counted, the cap aside. `watchable` where a free agent can be starred."""
    found = list(trends)
    mine = [t for t in found if t.held == "mine"]
    wire = [t for t in found if t.held == "free" and t.rising]
    others = [
        t
        for held in ("free", "rival")
        for t in sorted((t for t in found if t.held == held and t.rising), key=lambda t: (not t.breakout, -t.lift))[
            :limit
        ]
    ]
    shown = sorted([*mine, *others], key=lambda t: (not t.breakout, -t.lift, t.name))
    why = reasons([t for t in shown if t.rising and t.reason is None])
    return UsageTrends(
        recent=recent,
        season=season,
        trends=[t.model_copy(update={"reason": t.reason or why.get(t.player_id)}) for t in shown],
        watchable=watchable,
        wire_rising=len(wire),
        wire_breakouts=sum(t.breakout for t in wire),
    )


def boosted(dependences: Sequence[RoleDependence]) -> RoleDependence | None:
    """The teammate whose absence his role grew in, and who is out now: the first reading that says so."""
    return next((d for d in dependences if d.direction == "boosted"), None)


def mean(values: Sequence[float]) -> float:
    """The average of `values`; nought for none, which no caller reads as a figure (it has no games to show)."""
    return sum(values) / len(values) if values else 0.0
