"""The moves worth making over the periods ahead, searched as a whole rather than one period at a time.

Generic: a competition hands over the periods, the moves on offer with what each adds per period
it is held, the free moves and how they come back, and its boosts (`PlanInputs`). This searches
which moves to make in which period, which boost to play when, and when a free move is worth
keeping for a later one, for the schedule that gains most over making none (`MovePlan`).

A beam search, period by period: every plan kept so far is extended by each set of moves the
allowance and the money allow — a few at most — with or without each boost it can play, and only
the `BEAM` best survive to the next period. Small enough to need no solver library; the bounds
below are what keep it so, and what it cannot find because of them:

- moves are judged one at a time: what two add together is what each adds alone;
- a period makes at most `MOST_MOVES`, and past its free ones at most `HITS`;
- only the `SHORTLIST` moves worth most from a period on are tried in it;
- a move brings in someone from outside the roster, never someone a move brought in earlier;
- a boost is played only where it adds its `least`, what keeping it past the periods is worth.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from itertools import combinations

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

MOST_MOVES = 3
"""Moves made in one period, a boost freeing them included: past three it is a rebuild, not a plan."""

HITS = 1
"""Moves past the free ones in one period: one taken for a clear gain is a decision; two is a rebuild."""

ALTERNATIVES = 2
"""Runners-up shown beside the best plan."""


@dataclass(frozen=True)
class _Step:
    moves: tuple[CandidateMove, ...]
    free: int
    hits: float
    boost: Boost | None
    held: bool
    """Whether its moves stay made after the period: false for a boost that reverts them."""


@dataclass(frozen=True)
class _Plan:
    free: int
    funds: int | None
    room: tuple[tuple[str, int], ...]
    made: frozenset[str]
    players: frozenset[str]
    boosts: frozenset[str]
    value: float = 0.0
    steps: tuple[_Step, ...] = field(default=())

    def key(self) -> tuple[object, ...]:
        """What the periods after it depend on: two plans alike in it can only differ by what they gained so far."""
        return (self.free, self.funds, self.room, self.made, self.boosts)


def plan_moves(inputs: PlanInputs) -> MovePlan:
    """The best schedule of moves and boosts over `inputs.periods`, making every move now, and the runners-up."""
    plan = MovePlan(budget=inputs.budget, funds=inputs.funds_label)
    if not inputs.periods:
        return plan
    searched = _search(inputs, boosts=True, now_only=False)
    best, *rest = searched
    now = _search(inputs, boosts=False, now_only=True)[0]
    seen = {_signature(best)}
    alternatives = []
    for each in rest:
        if len(alternatives) == ALTERNATIVES or each.value <= 0:
            break
        if (signature := _signature(each)) not in seen:
            seen.add(signature)
            alternatives.append(_option(each, inputs.periods))
    return plan.model_copy(
        update={
            "span": span(inputs.periods),
            "best": _option(best, inputs.periods),
            "now": _option(now, inputs.periods),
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


def _search(inputs: PlanInputs, *, boosts: bool, now_only: bool) -> list[_Plan]:
    """Every plan the beam kept to the last period, best first; with `now_only`, moves only in the first."""
    start = _Plan(
        free=inputs.allowance.amount,
        funds=inputs.funds,
        room=tuple(sorted(inputs.room.items())),
        made=frozenset(),
        players=frozenset(),
        boosts=frozenset(),
    )
    beam = [start]
    for k in range(len(inputs.periods)):
        kept: dict[tuple[object, ...], _Plan] = {}
        for plan in beam:
            for boost in _boosts(inputs, plan, k, offered=boosts):
                most = 0 if now_only and k > 0 else None
                for nxt in _extend(inputs, plan, k, boost, most):
                    known = kept.get(nxt.key())
                    if known is None or nxt.value > known.value:
                        kept[nxt.key()] = nxt
        beam = sorted(kept.values(), key=_rank)[:BEAM]
    return beam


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
        *((b for b in inputs.boosts if b.name not in plan.boosts and period in b.periods) if offered else ()),
    ]


def _extend(inputs: PlanInputs, plan: _Plan, k: int, boost: Boost | None, most: int | None) -> list[_Plan]:
    """`plan` carried through period `k` by each set of moves it can make there, with `boost` played."""
    freed = boost is not None and (boost.frees_moves or boost.reverts)
    held = not (boost is not None and boost.reverts)
    hit = inputs.allowance.hit
    limit = MOST_MOVES if freed else min(MOST_MOVES, plan.free + (HITS if hit > 0 else 0))
    if most is not None:
        limit = min(limit, most)
    pool = _shortlist(inputs.candidates, plan, k, held=held)
    played = boost.gains[k] if boost is not None and k < len(boost.gains) else 0.0
    found = []
    for n in range(min(limit, len(pool)) + 1):
        for moves in combinations(pool, n):
            if (made := _made(plan, moves, held=held)) is None:
                continue
            funds, room = made
            hits = 0.0 if freed else max(0, n - plan.free) * float(hit)
            gained = sum(sum(m.gains[k:]) if held else m.gains[k] for m in moves)
            if boost is not None and played + (gained if freed else 0.0) < boost.least:
                continue
            found.append(
                _Plan(
                    free=plan.free if freed else _renewed(inputs, plan.free, n),
                    funds=funds,
                    room=room,
                    made=plan.made | ({m.move_id for m in moves} if held else set()),
                    players=plan.players | ({i for m in moves for i in (m.add_id, m.drop_id)} if held else set()),
                    boosts=plan.boosts | ({boost.name} if boost is not None else set()),
                    value=plan.value + gained + played - hits,
                    steps=(*plan.steps, _Step(moves=moves, free=plan.free, hits=hits, boost=boost, held=held)),
                )
            )
    return found


def _shortlist(candidates: Sequence[CandidateMove], plan: _Plan, k: int, *, held: bool) -> list[CandidateMove]:
    """The `SHORTLIST` moves still open to `plan` worth most from period `k` on — in it alone, where they revert."""

    def worth(move: CandidateMove) -> float:
        return sum(move.gains[k:]) if held else move.gains[k]

    open_ = [
        m
        for m in candidates
        if m.move_id not in plan.made and not ({m.add_id, m.drop_id} & plan.players) and worth(m) > 0
    ]
    return sorted(open_, key=lambda m: (-worth(m), m.move_id))[:SHORTLIST]


def _made(
    plan: _Plan, moves: Sequence[CandidateMove], *, held: bool
) -> tuple[int | None, tuple[tuple[str, int], ...]] | None:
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
    if not held:
        return plan.funds, plan.room
    return (None if plan.funds is None else plan.funds - cost), tuple(sorted(room.items()))


def _renewed(inputs: PlanInputs, free: int, used: int) -> int:
    """Free moves going into the next period, after `used` of `free` in this one."""
    renewal = inputs.renewal
    if not renewal.rolls:
        return renewal.per_period
    banked = max(0, free - used) + renewal.per_period
    return banked if renewal.cap is None else min(renewal.cap, banked)


def _signature(plan: _Plan) -> tuple[object, ...]:
    return tuple((tuple(m.move_id for m in s.moves), s.boost.name if s.boost else "") for s in plan.steps)


def _option(plan: _Plan, periods: Sequence[PlanPeriod]) -> PlanOption:
    """A plan as the page reads it: each period's moves, allowance, boost and what it expects with them."""
    steps = []
    for k, (period, step) in enumerate(zip(periods, plan.steps, strict=True)):
        held = sum(m.gains[k] for j, s in enumerate(plan.steps[: k + 1]) if s.held or j == k for m in s.moves)
        boosted = step.boost.gains[k] if step.boost is not None and k < len(step.boost.gains) else 0.0
        steps.append(
            PlanStep(
                period=period.period,
                label=period.label,
                moves=[PlanMove.model_validate(m.model_dump(include=set(PlanMove.model_fields))) for m in step.moves],
                free=step.free,
                hits=step.hits,
                boost=step.boost.name if step.boost is not None else "",
                expected=round(period.base + held + boosted - step.hits, 1),
            )
        )
    return PlanOption(steps=steps, gain=round(plan.value, 1))
