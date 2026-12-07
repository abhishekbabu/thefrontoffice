"""The moves worth making over the periods ahead, searched as a whole rather than one period at a time.

Generic: a competition hands over the periods, the moves on offer with what each adds per period
it is held, the free moves and how they come back, and its boosts (`PlanInputs`). This searches
which moves to make in which period, which boost to play when, and when a free move is worth
keeping for a later one, for the schedule that gains most over making none (`MovePlan`).

A beam search, period by period: every plan kept so far is extended by each set of moves the
allowance and the money allow — a few at most — with or without each boost it can play, and only
the `BEAM` best survive to the next period. A plan is ranked on everything it will have made by the
last period: the periods behind it as played, the ones ahead with the moves held and nothing more.

Moves are scored jointly where the competition can re-pick its lineup (`PlanInputs.lineups`): a
period's worth is its best lineup with every move held so far and the boost played, so two forwards
bought for one place count once and a chip is valued on the roster as the moves leave it. Without
it each move's `gains` and each boost's add up alone.

Small enough to need no solver library; the bounds below are what keep it so, and what it cannot
find because of them:

- a period makes at most `MOST_MOVES`, and past its free ones at most `HITS`;
- only the `SHORTLIST` moves worth most from a period on are tried in it, and of the sets of them
  only the `RESCORED` that add most one at a time are scored jointly;
- a move brings in someone from outside the roster, never someone a move brought in earlier;
- a boost with periods left past the plan is played only where it beats what keeping it is worth (`threshold`).
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from itertools import combinations
from statistics import NormalDist, median

from thefrontoffice.domain.models import (
    Boost,
    CandidateMove,
    MovePlan,
    PlanInputs,
    PlanMove,
    PlanOption,
    PlanPeriod,
    PlanStep,
)

BEAM = 40
"""Plans kept from one period to the next: enough that keeping a free move for later survives a period
in which making it looks better, few enough that four periods search in well under a second."""

SHORTLIST = 8
"""Moves tried in a period, those worth most from it on: past the eighth, a move rarely beats one before it."""

RESCORED = 16
"""Sets of moves scored jointly per plan, boost and period, those adding most one at a time: scoring is a
lineup re-picked for each period left, so this, not the sets tried, is what a search costs."""

MOST_MOVES = 3
"""Moves made in one period, a boost freeing them included: past three it is a rebuild, not a plan."""

HITS = 1
"""Moves past the free ones in one period: one taken for a clear gain is a decision; two is a rebuild."""

ALTERNATIVES = 2
"""Runners-up shown beside the best plan."""

MAD_SCALE = 1.4826
"""Median absolute deviations to a standard deviation, for normally spread values: a spread no one week can stretch."""

type Score = Callable[[int, frozenset[str], str], float]
"""What period `k` gains over its base with the moves held and the boost played (`Lineups.expected` less the base)."""


@dataclass(frozen=True)
class _Step:
    moves: tuple[CandidateMove, ...]
    free: int
    hits: float
    boost: Boost | None
    gained: float
    """What the period gains over its base with the plan as made so far, the boost included, hits not taken off."""


@dataclass(frozen=True)
class _Plan:
    free: int
    funds: int | None
    room: tuple[tuple[str, int], ...]
    made: frozenset[str]
    players: frozenset[str]
    boosts: frozenset[str]
    past: float = 0.0
    """What the periods behind it gained, hits off."""

    value: float = 0.0
    """`past`, and what the periods ahead gain with its moves held and nothing more: what it is ranked on."""

    steps: tuple[_Step, ...] = field(default=())

    def key(self) -> tuple[object, ...]:
        """What the periods after it depend on: two plans alike in it can only differ by what they gained so far."""
        return (self.free, self.funds, self.room, self.made, self.boosts)


def plan_moves(inputs: PlanInputs) -> MovePlan:
    """The best schedule of moves and boosts over `inputs.periods`, making every move now, and the runners-up."""
    plan = MovePlan(budget=inputs.budget, allowance=inputs.allowance, unit=inputs.unit, funds=inputs.funds_label)
    if not inputs.periods:
        return plan
    score = _scorer(inputs)
    searched = _search(inputs, score, boosts=True, now_only=False)
    best, *rest = searched
    now = _search(inputs, score, boosts=False, now_only=True)[0]
    seen = {_signature(best)}
    alternatives = []
    for each in rest:
        if len(alternatives) == ALTERNATIVES or each.value <= 0:
            break
        if (signature := _signature(each)) not in seen:
            seen.add(signature)
            alternatives.append(_option(each, inputs))
    return plan.model_copy(
        update={
            "span": span(inputs.periods),
            "best": _option(best, inputs),
            "now": _option(now, inputs),
            "alternatives": alternatives,
        }
    )


def span(periods: Sequence[PlanPeriod]) -> str:
    """'GW15–18': the first period's label to the last's number; the one label for a single period."""
    first, last = periods[0], periods[-1]
    if first is last:
        return first.label
    prefix = first.label.removesuffix(str(first.period))
    return f"{first.label}–{last.label.removeprefix(prefix)}"


def threshold(added: Sequence[float], later: int) -> float:
    """The most a boost with `later` periods left past the plan may add in one of its periods and still be kept:
    what the best of those later periods is expected to add, were each like the plan's own (`added`).

    The plan's weeks are the only sample of an ordinary week there is. Read robustly — their median, and their
    spread as 1.4826 median absolute deviations, the normal's own scale — so the week being weighed does not set
    its own bar; the best of `later` such weeks is expected at that many spreads past the median that the
    normal's highest of `later` draws sits at (Blom's approximation). One week left is the median: play it in any
    week better than an ordinary one. Twenty left is nearly two spreads past it, which a double gameweek clears and
    a flat week does not. Under two weeks to read there is no spread, and it is kept.
    """
    if len(added) < 2:
        return math.inf
    middle = median(added)
    spread = MAD_SCALE * median(abs(a - middle) for a in added)
    return middle + spread * NormalDist().inv_cdf((later - 0.375) / (later + 0.25))


def _least(inputs: PlanInputs, score: Score, boost: Boost, made: frozenset[str]) -> float:
    """What `boost` must add in a period to be played there, with `made` held: more than nothing where it expires
    inside the plan, which is played or lost; past its `threshold` where it has periods left after it.

    The sample is every period of the plan, those outside its window too, so a chip whose window opens mid-plan is
    measured against the same weeks as one open throughout. What it adds is its own score over the same moves
    without it, on the roster as they leave it; for one whose worth is the moves it frees, the `MOST_MOVES` worth
    most from each period on.
    """
    if boost.later <= 0:
        return 0.0
    weeks = range(len(inputs.periods))
    if boost.frees_moves and not boost.gains:
        return threshold([_alone(inputs.candidates, k) for k in weeks], boost.later)
    return threshold([score(k, made, boost.id) - score(k, made, "") for k in weeks], boost.later)


def _alone(candidates: Sequence[CandidateMove], k: int) -> float:
    """What freeing period `k`'s moves is worth, one at a time: the `MOST_MOVES` worth most from it on."""
    worth = sorted((max(0.0, sum(m.gains[k:])) for m in candidates), reverse=True)
    return sum(worth[:MOST_MOVES])


def _scorer(inputs: PlanInputs) -> Score:
    """What each period gains with a set of moves held and a boost played, remembered: by the competition's
    lineups where it has them, else by each move's and boost's gains added up."""
    known: dict[tuple[int, frozenset[str], str], float] = {}
    boosts = {b.id: b for b in inputs.boosts}
    gains = {m.move_id: m.gains for m in inputs.candidates}
    lineups = inputs.lineups

    def additive(k: int, held: frozenset[str], boost: str) -> float:
        played = boosts.get(boost)
        if played is not None and played.rebuilds:
            return played.gains[k]
        moved = sum(gains[i][k] for i in held if i in gains)
        return moved + (played.gains[k] if played is not None and k < len(played.gains) else 0.0)

    def score(k: int, held: frozenset[str], boost: str) -> float:
        key = (k, held, boost)
        if key not in known:
            if lineups is None:
                known[key] = additive(k, held, boost)
            else:
                known[key] = lineups.expected(k, held, boost) - inputs.periods[k].base
        return known[key]

    return score


def _search(inputs: PlanInputs, score: Score, *, boosts: bool, now_only: bool) -> list[_Plan]:
    """Every plan the beam kept to the last period, best first; with `now_only`, moves only in the first."""
    start = _Plan(
        free=inputs.allowance.amount,
        funds=inputs.funds,
        room=tuple(sorted(inputs.room.items())),
        made=frozenset(),
        players=frozenset(),
        boosts=frozenset(),
    )
    start = _with_value(start, score, len(inputs.periods), 0)
    beam = [start]
    for k in range(len(inputs.periods)):
        kept: dict[tuple[object, ...], _Plan] = {}
        for plan in beam:
            for boost in _boosts(inputs, plan, k, offered=boosts):
                most = 0 if now_only and k > 0 else None
                for nxt in _extend(inputs, score, plan, k, boost, most):
                    known = kept.get(nxt.key())
                    if known is None or nxt.value > known.value:
                        kept[nxt.key()] = nxt
        beam = sorted(kept.values(), key=_rank)[:BEAM]
    return beam


def _with_value(plan: _Plan, score: Score, periods: int, k: int) -> _Plan:
    """`plan` ranked on its periods from `k` on gaining what its moves held add, and nothing more."""
    ahead = sum(score(j, plan.made, "") for j in range(k, periods))
    return replace(plan, value=plan.past + ahead)


def _rank(plan: _Plan) -> tuple[float, int]:
    """Most gained first; of two alike, the one making fewer moves."""
    return (-round(plan.value, 6), sum(len(step.moves) for step in plan.steps))


def _boosts(inputs: PlanInputs, plan: _Plan, k: int, *, offered: bool) -> list[Boost | None]:
    """What a period can be played with: none, or each boost left that covers it; a chip already played on the first
    period is the only one it has."""
    if k == 0 and inputs.allowance.chip:
        return [Boost(name=inputs.allowance.chip, periods=[inputs.periods[0].period], frees_moves=True)]
    period = inputs.periods[k].period
    return [
        None,
        *((b for b in inputs.boosts if b.id not in plan.boosts and period in b.periods) if offered else ()),
    ]


def _extend(
    inputs: PlanInputs,
    score: Score,
    plan: _Plan,
    k: int,
    boost: Boost | None,
    most: int | None,
) -> list[_Plan]:
    """`plan` carried through period `k` by each set of moves it can make there, with `boost` played."""
    freed = boost is not None and (boost.frees_moves or boost.rebuilds)
    hit = inputs.allowance.hit
    limit = MOST_MOVES if freed else min(MOST_MOVES, plan.free + (HITS if hit > 0 else 0))
    if boost is not None and boost.rebuilds:
        limit = 0
    if most is not None:
        limit = min(limit, most)
    pool = _shortlist(inputs.candidates, plan, k)
    sets = [
        moves
        for n in range(min(limit, len(pool)) + 1)
        for moves in combinations(pool, n)
        if _made(plan, moves) is not None
    ]
    sets = sorted(sets, key=lambda moves: -sum(sum(m.gains[k:]) for m in moves))[:RESCORED]
    if () not in sets:
        sets.append(())
    periods = len(inputs.periods)
    name = boost.id if boost is not None else ""
    found = []
    for moves in sets:
        funds, room = _made(plan, moves) or (plan.funds, plan.room)
        n = len(moves)
        hits = 0.0 if freed else max(0, n - plan.free) * float(hit)
        made = plan.made | {m.move_id for m in moves}
        gained = score(k, made, name)
        nxt = _Plan(
            free=plan.free if freed else _renewed(inputs, plan.free, n),
            funds=funds,
            room=room,
            made=made,
            players=plan.players | {i for m in moves for i in (m.add_id, m.drop_id)},
            boosts=plan.boosts | ({name} if boost is not None else set()),
            past=plan.past + gained - hits,
            steps=(*plan.steps, _Step(moves=moves, free=plan.free, hits=hits, boost=boost, gained=gained)),
        )
        nxt = _with_value(nxt, score, periods, k + 1)
        if boost is not None:
            # What the boost itself earns: over the plan doing nothing this period where it frees the moves,
            # over the same moves made without it otherwise.
            added = nxt.value - plan.value if freed and not boost.rebuilds else gained - score(k, made, "")
            # A chip already played on the first period (`allowance.chip`) is not one offered: it is played.
            offered = any(b is boost for b in inputs.boosts)
            if offered and added <= _least(inputs, score, boost, made):
                continue
        found.append(nxt)
    return found


def _shortlist(candidates: Sequence[CandidateMove], plan: _Plan, k: int) -> list[CandidateMove]:
    """The `SHORTLIST` moves still open to `plan` worth most from period `k` on, one at a time."""

    def worth(move: CandidateMove) -> float:
        return sum(move.gains[k:])

    open_ = [
        m
        for m in candidates
        if m.move_id not in plan.made and not ({m.add_id, m.drop_id} & plan.players) and worth(m) > 0
    ]
    return sorted(open_, key=lambda m: (-worth(m), m.move_id))[:SHORTLIST]


def _made(plan: _Plan, moves: Sequence[CandidateMove]) -> tuple[int | None, tuple[tuple[str, int], ...]] | None:
    """The money and the room left once `moves` are made together; None where they clash, overspend or overfill."""
    ids = [i for m in moves for i in (m.add_id, m.drop_id)]
    if len(set(ids)) != len(ids):
        return None
    cost = sum(m.cost for m in moves)
    if plan.funds is not None and cost > plan.funds:
        return None
    room = dict(plan.room)
    for m in moves:
        if m.joins and m.joins != m.leaves and m.joins in room:
            room[m.joins] -= 1
            if room[m.joins] < 0:
                return None
        if m.leaves and m.joins != m.leaves and m.leaves in room:
            room[m.leaves] += 1
    return (None if plan.funds is None else plan.funds - cost), tuple(sorted(room.items()))


def _renewed(inputs: PlanInputs, free: int, used: int) -> int:
    """Free moves going into the next period, after `used` of `free` in this one."""
    renewal = inputs.renewal
    if not renewal.rolls:
        return renewal.per_period
    banked = max(0, free - used) + renewal.per_period
    return banked if renewal.cap is None else min(renewal.cap, banked)


def _signature(plan: _Plan) -> tuple[object, ...]:
    return tuple((tuple(m.move_id for m in s.moves), s.boost.id if s.boost else "") for s in plan.steps)


def _option(plan: _Plan, inputs: PlanInputs) -> PlanOption:
    """A plan as the page reads it: each period's moves, allowance, boost and what it expects with them."""
    steps = []
    for period, step in zip(inputs.periods, plan.steps, strict=True):
        steps.append(
            PlanStep(
                period=period.period,
                label=period.label,
                moves=[PlanMove.model_validate(m.model_dump(include=set(PlanMove.model_fields))) for m in step.moves],
                free=step.free,
                hits=step.hits,
                boost=step.boost.name if step.boost is not None else "",
                expected=round(period.base + step.gained - step.hits, 1),
                rolled=not step.moves and step.free > 0 and step.boost is None and inputs.renewal.rolls,
            )
        )
    return PlanOption(steps=steps, gain=round(plan.past, 1))
