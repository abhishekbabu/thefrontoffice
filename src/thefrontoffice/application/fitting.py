"""The wire ranked by what your team is short of: the to-do list's own adds first, then the rest by fit.

The to-do list leads because it is the answer already given on the week's
page — the add it names is weighed against your roster, your drop and the
week's games — and a wire that put someone else first would say two things
at once. The rest are ranked by how much more than the pool they give of each
category you are short of (in the pool's own spread, so a steal and a point
count alike) — read off `PlayerCard.standing` where the competition sends it,
which weighs a percentage by its impact (rate gap times attempts) rather than
the bare rate — or, in a points league, by whether they play a position you are
short at. The competition's order breaks a tie, so a pool with nothing to say
about your needs reads as its own ranking.
"""

import statistics
from collections.abc import Sequence

from thefrontoffice.domain.models import POSITION_COLUMN, PlayerCard, TeamNeeds


def ranked(cards: Sequence[PlayerCard], needs: TeamNeeds | None, first: Sequence[str]) -> list[PlayerCard]:
    """`cards`, in the competition's order, with those named in `first` leading in its order, then the rest by fit
    to `needs` — each marked with what of them he `helps`. Without needs, the rest keep their order."""
    fit = _fit(cards, needs) if needs is not None else {}
    marked = [
        card.model_copy(update={"helps": fit[card.player_id][1]}) if card.player_id in fit else card for card in cards
    ]
    leading = {pid: i for i, pid in enumerate(dict.fromkeys(first))}
    picked = sorted((c for c in marked if c.player_id in leading), key=lambda c: leading[c.player_id])
    rest = [c for c in marked if c.player_id not in leading]
    return picked + sorted(rest, key=lambda c: -fit.get(c.player_id, (0.0, []))[0])


def _fit(cards: Sequence[PlayerCard], needs: TeamNeeds) -> dict[str, tuple[float, list[str]]]:
    """Each player's fit to `needs`, by id: a score to rank by, and the needs he helps, most first."""
    if needs.format == "points":
        return {card.player_id: _at(card, needs.weak) for card in cards}
    read = {margin for card in cards for margin in card.standing}
    spreads = {margin: _spread(cards, margin) for margin in needs.weak if margin not in read}
    found: dict[str, tuple[float, list[str]]] = {}
    for card in cards:
        above: dict[str, float] = {}
        for margin in needs.weak:
            if margin in read:
                if margin in card.standing:
                    above[margin] = card.standing[margin]
                continue
            spread = spreads.get(margin)
            if spread is None or margin not in card.values:
                continue
            mean, deviation = spread
            sign = -1.0 if margin in needs.fewer_wins else 1.0
            above[margin] = sign * (card.values[margin] - mean) / deviation
        helped = sorted((m for m, z in above.items() if z > 0), key=lambda m: -above[m])
        found[card.player_id] = (sum(above.values()), helped)
    return found


def _at(card: PlayerCard, weak: Sequence[str]) -> tuple[float, list[str]]:
    """The positions you are short at that he is eligible at: one point each."""
    eligible = {p.strip() for p in card.columns.get(POSITION_COLUMN, "").split(",")}
    helped = [position for position in weak if position in eligible]
    return float(len(helped)), helped


def _spread(cards: Sequence[PlayerCard], margin: str) -> tuple[float, float] | None:
    """The pool's mean and spread in `margin`; None where too few carry it to have one."""
    values = [card.values[margin] for card in cards if margin in card.values]
    if len(values) < 2 or not (deviation := statistics.pstdev(values)):
        return None
    return statistics.fmean(values), deviation
