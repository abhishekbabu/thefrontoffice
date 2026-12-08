"""How far a manager moves a name for what he weighs beside it — form, age, an injury, a need filled — fit on what
managers did.

A completed trade is two managers choosing it over every other trade their two
rosters could have made that day. So the right weights read the trade they made
as more even than the plausible ones they passed over: the same trade with one
player swapped for a teammate of about his standing. An offer the other side
turned down or let expire should read as past what they take. Each trade's
evidence is a softmax over its alternatives (an offer refused, a logistic
margin), and the weights are fit by coordinate descent over a bounded grid,
pulled toward the hand-set values (`PRIOR`) so a few trades move them only so far.
Each piece counts as plainly as it speaks (`PastTrade.weight`): a trade made and an
offer declined fully, one countered or gone without saying how by half, one
withdrawn, lapsed or vetoed not at all (`domain.models.REFUSAL_WEIGHT`).

The fit stands only where it predicts trades it was not fit on better than the
hand-set values: each piece of evidence is scored by weights fit on all the
others (leave one out), and the two scores travel with the weights to the
tooltip's last line, which says which stood. A dozen trades say little, so each
score carries its range over resamples of the evidence (`interval`, a bootstrap),
and the line says how many trades and offers it rests on.
"""

import math
import random
import statistics
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import cache

from thefrontoffice.domain.models import (
    DEFAULT_WEIGHTS,
    FactorWeights,
    NameFactors,
    PastTrade,
    PerceivedMarket,
    PriceCurve,
    combined,
    name_price,
)
from thefrontoffice.domain.models.acceptance import DEFAULT_GAP, Moves

MIN_EVIDENCE = 6
"""The fewest trades and refused offers, across every league and season, the weights are fit on: fewer and four
weights chase noise."""

TEMPERATURE = 0.05
"""How sharply a gap in price tells a trade made from one passed over: a twentieth of the first name's price, about
a tenth of the gap a league tolerates, is a factor of e."""

MARGIN = DEFAULT_GAP / 2
"""The gap an offer turned down should read past: more than a trade read as likely gives up."""

PRIOR = 2.0
"""How many trades' worth of evidence it takes to move a weight across its whole range: the pull toward the hand-set
values."""

PLAUSIBLE = 3.0
"""How far from a traded player's rank a teammate may sit, as a ratio, and still be a trade his manager could have
offered instead: a 20th name for a 60th, not for a 200th."""

ALTERNATIVES = 8
"""The teammates nearest in rank each traded player is swapped for: enough to rank a trade among, few enough to fit
in a second."""

PASSES = 2
"""Rounds of coordinate descent: each weight tried at each grid value, given the others."""

STEPS = 7
"""Values tried per weight, evenly from nought to its bound."""

RESAMPLES = 1000
"""How many times the evidence is resampled to say how far each held-out score could move."""

COVERAGE = 0.9
"""How much of the resampled scores a range spans: the middle nine tenths."""

SEED = 0
"""The resampling's seed: the same evidence gives the same ranges every fit."""


@dataclass(frozen=True)
class Weight:
    """One weight the fit moves: how to read and set it, and how far it may go."""

    read: Callable[[FactorWeights], float]
    set: Callable[[FactorWeights, float], FactorWeights]
    bound: float

    @property
    def grid(self) -> tuple[float, ...]:
        """The values tried: `STEPS` of them, evenly from nought to `bound`."""
        return tuple(round(self.bound * i / (STEPS - 1), 4) for i in range(STEPS))


WEIGHTS = (
    Weight(lambda w: w.form_pull, lambda w, v: replace(w, form_pull=v), 0.5),
    Weight(lambda w: w.age_pull, lambda w, v: replace(w, age_pull=v), 0.3),
    Weight(lambda w: w.injury, lambda w, v: replace(w, injury=v), 1.5),
    Weight(lambda w: w.need_credit, lambda w, v: replace(w, need_credit=v), 0.1),
)
"""The weights fit, each bounded: form at most half the way to the name, age at most 30% of a place, an injury at
most half again its share of the weeks, a need at most a tenth of the first name's price."""


@dataclass(frozen=True)
class Case:
    """One piece of evidence: a trade made, with the alternatives its managers passed over, or an offer turned down."""

    past: PastTrade
    rostered: int
    alternatives: tuple[Moves, ...] = ()

    @property
    def players(self) -> frozenset[str]:
        return frozenset(pid for moves in (self.past.sides, *self.alternatives) for side in moves for pid in side)


def cases(markets: Sequence[PerceivedMarket]) -> list[Case]:
    """Every trade made with alternatives to rank it among, and every offer turned down, across `markets` and each one's
    earlier seasons."""
    found = []
    for market in markets:
        for season in (market, *market.earlier):
            for past in season.history:
                if not past.weight:
                    continue
                if not past.accepted:
                    found.append(Case(past, season.rostered))
                elif alternatives := _alternatives(past, season.rostered):
                    found.append(Case(past, season.rostered, alternatives))
    return found


def _alternatives(past: PastTrade, rostered: int) -> tuple[Moves, ...]:
    """The trades the same two teams could have made instead: the trade with one player swapped for a teammate within
    `PLAUSIBLE` of his rank, the `ALTERNATIVES` nearest each."""
    traded = {pid for side in past.sides for pid in side}
    found: list[Moves] = []
    for i, (side, roster) in enumerate(zip(past.sides, past.rosters, strict=True)):
        for player in side:
            rank = past.ranks.get(player, float(rostered))
            near = sorted(
                (abs(math.log(other / rank)), mate)
                for mate in roster
                if mate not in traded
                and (other := past.ranks.get(mate, float(rostered))) > 0
                and max(other / rank, rank / other) <= PLAUSIBLE
            )
            for _, mate in near[:ALTERNATIVES]:
                swapped = tuple(mate if pid == player else pid for pid in side)
                found.append((swapped, past.sides[1]) if i == 0 else (past.sides[0], swapped))
    return tuple(found)


def fit_weights(markets: Sequence[PerceivedMarket], curve: PriceCurve) -> FactorWeights:
    """The weights that best tell the trades managers made from those they passed over and the offers they turned
    down, under `curve`; the hand-set ones where the evidence is too thin, or the fit predicts held-out trades no
    better. Either way they carry both held-out scores."""
    evidence = cases(markets)
    made = sum(1 for case in evidence if case.past.accepted)
    counted = replace(DEFAULT_WEIGHTS, trades=made, refused=len(evidence) - made)
    if len(evidence) < MIN_EVIDENCE:
        return counted
    fitted = fit(evidence, curve)
    held = [score(case, fit([*evidence[:i], *evidence[i + 1 :]], curve), curve) for i, case in enumerate(evidence)]
    hand = [score(case, DEFAULT_WEIGHTS, curve) for case in evidence]
    held_out, by_hand = _mean(held, evidence), _mean(hand, evidence)
    better = held_out > by_hand
    held_range, hand_range = interval(held, hand, weights=[case.past.weight for case in evidence])
    return replace(
        fitted if better else DEFAULT_WEIGHTS,
        trades=made,
        refused=counted.refused,
        fitted=better,
        held_out=held_out,
        by_hand=by_hand,
        held_out_range=held_range,
        by_hand_range=hand_range,
    )


def interval(
    *scores: Sequence[float], weights: Sequence[float] | None = None, resamples: int = RESAMPLES
) -> tuple[tuple[float, float], ...]:
    """Each run of `scores`' weighed mean over `resamples` draws of its pieces with replacement, the same draws for every
    run so they compare: the middle `COVERAGE` of those means, low then high (a percentile bootstrap)."""
    count = len(scores[0])
    weights = weights if weights is not None else [1.0] * count
    draw = random.Random(SEED)
    means: list[list[float]] = [[] for _ in scores]
    for _ in range(resamples):
        picks = [draw.randrange(count) for _ in range(count)]
        drawn = [weights[i] for i in picks]
        if not sum(drawn):
            continue
        for run, found in zip(scores, means, strict=True):
            found.append(statistics.fmean([run[i] for i in picks], weights=drawn))
    tail = (1 - COVERAGE) / 2
    ranges = []
    for found in means:
        found.sort()
        last = len(found) - 1
        ranges.append((found[round(tail * last)], found[round((1 - tail) * last)]))
    return tuple(ranges)


def _mean(scores: Sequence[float], evidence: Sequence[Case]) -> float:
    """The scores' mean, each weighed as its evidence counts (`PastTrade.weight`): a countered offer half a trade."""
    return statistics.fmean(scores, weights=[case.past.weight for case in evidence])


def fit(evidence: Sequence[Case], curve: PriceCurve) -> FactorWeights:
    """Coordinate descent over each weight's grid from the hand-set values, on the evidence's loss and the pull toward
    them."""
    loss = _loss(evidence, curve)
    best = DEFAULT_WEIGHTS
    for _ in range(PASSES):
        for weight in WEIGHTS:
            best = min((weight.set(best, value) for value in weight.grid), key=loss)
    return best


def _loss(evidence: Sequence[Case], curve: PriceCurve) -> Callable[[FactorWeights], float]:
    @cache
    def loss(weights: FactorWeights) -> float:
        pull = sum(((w.read(weights) - w.read(DEFAULT_WEIGHTS)) / w.bound) ** 2 for w in WEIGHTS)
        return sum(case.past.weight * case_loss(case, weights, curve) for case in evidence) + PRIOR * pull

    return loss


def case_loss(case: Case, weights: FactorWeights, curve: PriceCurve) -> float:
    """How badly `weights` read one piece of evidence: a trade made, the softmax loss of it among its alternatives by
    how even each reads; an offer turned down, how far short of `MARGIN` the side refusing it gives up."""
    reading = _Reading(case, replace(curve, weights=weights))
    if not case.past.accepted:
        return _softplus((MARGIN - reading.refusing()) / TEMPERATURE)
    made = -reading.reluctance(case.past.sides) / TEMPERATURE
    others = [-reading.reluctance(moves) / TEMPERATURE for moves in case.alternatives]
    top = max(made, *others)
    return top + math.log(sum(math.exp(x - top) for x in (made, *others))) - made


def score(case: Case, weights: FactorWeights, curve: PriceCurve) -> float:
    """How well `weights` read one piece of evidence, from nought to one: the share of its alternatives a trade made
    reads more even than, a tie counting half; for an offer turned down, whether it reads past `MARGIN`."""
    reading = _Reading(case, replace(curve, weights=weights))
    if not case.past.accepted:
        return 1.0 if reading.refusing() > MARGIN else 0.0
    made = reading.reluctance(case.past.sides)
    others = [reading.reluctance(moves) for moves in case.alternatives]
    return sum(1.0 if other > made else 0.5 if other == made else 0.0 for other in others) / len(others)


class _Reading:
    """One piece of evidence priced under one curve: each player's price once, each side's from them."""

    def __init__(self, case: Case, curve: PriceCurve) -> None:
        past = case.past
        self._past, self._curve = past, curve
        self._market = PerceivedMarket(ranks=past.ranks, rostered=case.rostered, factors=past.factors, needs=past.needs)
        self._prices = {
            pid: name_price(
                past.ranks.get(pid, float(case.rostered)),
                past.factors.get(pid, NameFactors()),
                rostered=case.rostered,
                weeks_left=past.weeks_left,
                curve=curve,
            )
            for pid in case.players
        }

    def gap(self, given: Sequence[str], got: Sequence[str], team: str) -> float:
        depth, credit = self._curve.depth, self._curve.weights.need_credit
        filled = len(self._market.filled(got, team)) if credit else 0
        side = combined([self._prices[pid] for pid in given], depth)
        return side - combined([self._prices[pid] for pid in got], depth) - credit * filled

    def reluctance(self, moves: Moves) -> float:
        """What the side giving up more gives up beyond what it gets: a trade both take reads near nought."""
        (first, second), (one, other) = moves, self._past.teams
        return max(self.gap(first, second, one), self.gap(second, first, other))

    def refusing(self) -> float:
        """What the side that turned the offer down would have given up beyond what it got."""
        (offered, asked), (_, refusing) = self._past.sides, self._past.teams
        return self.gap(asked, offered, refusing)


def _softplus(x: float) -> float:
    return x + math.log1p(math.exp(-x)) if x > 0 else math.log1p(math.exp(x))
