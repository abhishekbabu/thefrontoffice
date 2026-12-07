"""One lineup set against the best one from the same players: what it scored, what the best would have, and who sat.

Each competition finds the best lineup with its own slot rules and hands the
result here, so what counts as left on the bench is decided once: each player
the best lineup starts and yours did not, for what he scored over a starter of
yours the best one leaves out. Counted in starts, each such player is one.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date

from thefrontoffice.domain.models import BenchedStart, LineupPeriod


@dataclass(frozen=True)
class Placed:
    """One player in a lineup period: what he added started, and whether you started him."""

    player_id: str
    name: str
    value: float
    """What starting him adds: his points, or one start where he played and nought where he did not."""
    started: bool


def period(
    week: int, players: Sequence[Placed], best: Collection[str], day: date | None = None, *, inferred: bool = False
) -> LineupPeriod:
    """Your lineup of `players` against the best one, `best` its players' ids; `inferred` where who could start it
    was inferred rather than read, which each row carries too.

    Each player the best lineup starts and yours did not is set against one of
    yours it leaves out — the most valuable against the least, an empty slot
    counting nought — and is listed for what he would have added over him; one
    swapped for a starter scoring as much added nothing. The best never reads
    below what you scored: where a provider's search is short of exact, your
    own lineup is the better one, and nothing was lost.
    """
    scored = sum(p.value for p in players if p.started)
    top = max(sum(p.value for p in players if p.player_id in best), scored)
    sat = sorted((p for p in players if p.player_id in best and not p.started), key=lambda p: -p.value)
    out = sorted(p.value for p in players if p.started and p.player_id not in best)
    rows = tuple(
        BenchedStart(week=week, player_id=p.player_id, player=p.name, lost=round(gain, 2), day=day, inferred=inferred)
        for n, p in enumerate(sat)
        if (gain := p.value - (out[n] if n < len(out) else 0.0)) > 0
    )
    return LineupPeriod(
        week=week,
        scored=round(scored, 2),
        best=round(top, 2),
        benched=rows if top > scored else (),
        inferred=inferred,
    )


def armband(found: LineupPeriod, worn: Placed | None, best: Placed | None, extra: int) -> LineupPeriod:
    """`found` with a captaincy counted: `extra` more of the wearer's score, yours against the best one's.

    Where the best armband would have scored more than yours, the difference is a
    row of its own (`BenchedStart.armband`), naming who should have worn it.
    """
    mine = extra * (worn.value if worn is not None else 0.0)
    top = extra * (best.value if best is not None else 0.0)
    scored = found.scored + mine
    row = (
        (
            BenchedStart(
                week=found.week, player_id=best.player_id, player=best.name, lost=round(top - mine, 2), armband=True
            ),
        )
        if best is not None and top > mine and (worn is None or best.player_id != worn.player_id)
        else ()
    )
    return replace(
        found, scored=round(scored, 2), best=round(max(found.best + top, scored), 2), benched=found.benched + row
    )
