"""Whether a player's price is high, low or about right, as every competition reads it: sell high, hold or buy low.

Each competition says what a player gives a game in its own scoring — over
his last few games, over this season, and over the season before — and the
row already carries whose absence his role hangs on (`PlayerCard.dependence`).
This says how they make a call: a run well over his season that his season
before never reached is a price to sell; a run well under a level his season
before held is one to buy; and a role he has only while a teammate is out,
with that teammate's return dated, is sold before it ends, whatever the run.

Most of a roster leans one way or the other, so a call is *strong* only where
it is plain: a run `STRONG` times the margin a call needs, or a dated role whose
run is hot as well — the two reasons agreeing. A roster flags only those.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions.playoffs import after
from thefrontoffice.domain.models import (
    MARKET_COLUMN,
    MarketCall,
    MarketRead,
    PlayerCard,
    PlayerDetail,
    RoleDependence,
    Tone,
    Trend,
)

HOT = 1.2
"""How far over his season his last few games must run, a game, for a price to sell: a fifth."""

COLD = 0.8
"""How far under his season they must run for a price to buy: a fifth."""

HELD = 0.9
"""The share of this season's figure the season before must have reached for a slump to sit under a level he
holds: a player whose last season was worse is finding his level, not slumping."""

STRONG = 2.0
"""How many times the margin a call needs a run must clear for the call to be strong: 1.4 of his season rather
than 1.2, or two of a category league's margins rather than one. On a real roster one margin called 8 of 13
players; two leave the three or four that stand out."""

LATELY_COLUMN = "Lately"
"""The roster column his last few games are shown in, a game, with an arrow where they run off his season."""

ARROWS: dict[Trend, str] = {"up": " ↑", "down": " ↓", "flat": ""}
"""How a cell says which way his run goes, in its text as well as its tone."""

TONES: dict[Trend, Tone] = {"up": "good", "down": "warning", "flat": "neutral"}
"""How a cell tints which way his run goes."""


@dataclass(frozen=True)
class Figures:
    """What a player gives a game in his league's scoring: lately, this season, and the season before."""

    recent: float | None
    season: float | None
    prior: float | None = None


def inflated(role: RoleDependence | None) -> bool:
    """Whether his role is one he has only while a teammate is out, with that teammate's return dated."""
    if role is None or role.direction != "boosted":
        return False
    return role.back or any(mate.expected_return and mate.expected_return.day for mate in role.teammates)


def read(figures: Figures, role: RoleDependence | None, measure: str, margin: float | None = None) -> MarketRead | None:
    """The call on a player; None where his last few games or his season are unknown.

    A figure that counts up from nought — fantasy points — is read by share:
    `HOT` and `COLD` of his season, and nothing for a season that scored
    nothing. One centred on the pool — a category league's value, which runs
    negative — is read by `margin` instead: that far over his season, or under
    it, with a season before held within half of it. Strong at `STRONG` times
    as far, or where a dated role and a hot run agree.
    """
    recent, season, prior = figures.recent, figures.season, figures.prior
    if recent is None or season is None or (margin is None and season <= 0):
        return None
    boosted = inflated(role)
    hot, cold = _runs(recent, season, prior, margin, 1.0)
    strong_hot, strong_cold = _runs(recent, season, prior, margin, STRONG)
    call: MarketCall = "sell_high" if boosted or hot else "buy_low" if cold else "hold"
    strong = (call == "sell_high" and (strong_hot or (boosted and hot))) or (call == "buy_low" and strong_cold)
    up, down = _runs(recent, season, None, margin, 1.0)
    trend: Trend = "up" if up else "down" if down else "flat"
    return MarketRead(
        call=call,
        recent=recent,
        season=season,
        prior=prior,
        inflated=boosted,
        measure=measure,
        trend=trend,
        strong=strong,
    )


def _runs(recent: float, season: float, prior: float | None, margin: float | None, times: float) -> tuple[bool, bool]:
    """Whether his run is hot and whether it is cold, at `times` the margin a call needs: by share of his season
    without a `margin`, else by that far over or under it; against his season before too, where it is known."""
    if margin is None:
        over, under = 1 + (HOT - 1) * times, 1 - (1 - COLD) * times
        hot = recent >= over * season and (prior is None or recent >= over * prior)
        cold = recent <= under * season and (prior is None or prior >= HELD * season)
        return hot, cold
    gap = margin * times
    hot = recent - season >= gap and (prior is None or recent - prior >= gap)
    cold = season - recent >= gap and (prior is None or prior >= season - margin / 2)
    return hot, cold


def with_reads(
    rows: Sequence[PlayerCard],
    figures: Mapping[str, Figures],
    measure: str,
    margin: float | None = None,
    anchor: str = "",
) -> list[PlayerCard]:
    """Each row with its call (`read`) on `market`, his run in `LATELY_COLUMN` just after `anchor` (last where the
    row has none) and a strong call in `MARKET_COLUMN`, the figures on hover.

    Every row carries both columns once any call is made, blank where his is
    not, so a table's columns do not hang on which row comes first; the rows
    come back unchanged where no call is made at all.
    """
    calls = {
        row.player_id: read(figures[row.player_id], row.dependence, measure, margin)
        for row in rows
        if row.player_id in figures
    }
    if not any(calls.values()):
        return list(rows)
    out = []
    for row in rows:
        call = calls.get(row.player_id)
        columns = after(row.columns, anchor, LATELY_COLUMN, f"{call.recent:.1f}{ARROWS[call.trend]}" if call else "")
        columns[MARKET_COLUMN] = call.label if call and call.strong else ""
        if call is None:
            out.append(row.model_copy(update={"columns": columns}))
            continue
        tone = TONES[call.trend]
        out.append(
            row.model_copy(
                update={
                    "market": call,
                    "columns": columns,
                    "values": {**row.values, LATELY_COLUMN: call.recent},
                    "notes": {
                        **row.notes,
                        LATELY_COLUMN: call.reasons,
                        **({MARKET_COLUMN: call.reasons} if call.strong else {}),
                    },
                    "tones": {**row.tones, **({LATELY_COLUMN: tone} if tone != "neutral" else {})},
                }
            )
        )
    return out


def with_call(detail: PlayerDetail, figures: Figures | None, measure: str, margin: float | None = None) -> PlayerDetail:
    """His drawer with the call his roster row makes (`read`), on the role that matters most to him; unchanged for
    a player nobody holds, as the wire's rows carry none, or where there is none to make."""
    if detail.available or figures is None:
        return detail
    found = read(figures, next(iter(detail.dependences), None), measure, margin)
    return detail if found is None else detail.model_copy(update={"market": found})
