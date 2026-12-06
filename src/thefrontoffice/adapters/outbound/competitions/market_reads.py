"""Whether a player's price is high, low or about right, as every competition reads it: sell high, hold or buy low.

Each competition says what a player gives a game in its own scoring — over
his last few games, over this season, and over the season before — and the
row already carries whose absence his role hangs on (`PlayerCard.dependence`).
This says how they make a call: a run well over his season that his season
before never reached is a price to sell; a run well under a level his season
before held is one to buy; and a role he has only while a teammate is out,
with that teammate's return dated, is sold before it ends, whatever the run.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.domain.models import MarketCall, MarketRead, PlayerCard, PlayerDetail, RoleDependence

HOT = 1.2
"""How far over his season his last few games must run, a game, for a price to sell: a fifth."""

COLD = 0.8
"""How far under his season they must run for a price to buy: a fifth."""

HELD = 0.9
"""The share of this season's figure the season before must have reached for a slump to sit under a level he
holds: a player whose last season was worse is finding his level, not slumping."""

MARKET_COLUMN = "Trade"
"""The roster column the call is shown in; its note says the figures behind it."""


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
    it, with a season before held within half of it.
    """
    recent, season, prior = figures.recent, figures.season, figures.prior
    if recent is None or season is None or (margin is None and season <= 0):
        return None
    boosted = inflated(role)
    if margin is None:
        hot = recent >= HOT * season and (prior is None or recent >= HOT * prior)
        cold = recent <= COLD * season and (prior is None or prior >= HELD * season)
    else:
        hot = recent - season >= margin and (prior is None or recent - prior >= margin)
        cold = season - recent >= margin and (prior is None or prior >= season - margin / 2)
    call: MarketCall = "sell_high" if boosted or hot else "buy_low" if cold else "hold"
    return MarketRead(call=call, recent=recent, season=season, prior=prior, inflated=boosted, measure=measure)


def with_reads(
    rows: Sequence[PlayerCard], figures: Mapping[str, Figures], measure: str, margin: float | None = None
) -> list[PlayerCard]:
    """Each row with its call (`read`) on `market` and in `MARKET_COLUMN`, the figures on hover; unchanged where
    there is none to make."""
    out = []
    for row in rows:
        found = read(figures[row.player_id], row.dependence, measure, margin) if row.player_id in figures else None
        if found is None:
            out.append(row)
            continue
        out.append(
            row.model_copy(
                update={
                    "market": found,
                    "columns": {**row.columns, MARKET_COLUMN: found.label},
                    "notes": {**row.notes, MARKET_COLUMN: found.reasons},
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
