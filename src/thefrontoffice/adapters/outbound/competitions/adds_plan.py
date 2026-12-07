"""What the move planner is handed for a league that rations adds by the week (`PlanInputs`).

Shared by every competition whose moves are an add and a drop: each coming week is a period,
its base the best lineup the roster as it stands makes that week, and a move one free agent for
one of yours, gaining what the best lineup gains with him in the other's place. The weeks are
scored jointly (`Rosters`): a week with several adds held re-picks its lineup with all of them, so
two pickups for one slot count once. The competition says only how a roster's lineup is valued in
a week (`Value`), and who is on offer and who could make way.

Free adds come back each week to the league's limit and never carry over; past it an add is refused,
never charged.
"""

from collections.abc import Callable, Sequence, Set
from dataclasses import dataclass

from thefrontoffice.domain.models import CandidateMove, MoveBudget, MoveRenewal, PlanInputs, PlanPeriod

CANDIDATES = 16
"""Moves handed to the search, those gaining most over the weeks: more than any plan makes."""

PER_DROP = 4
"""Moves letting go of one player: past a few, the list is one drop wearing many pickups."""

type Value = Callable[[int, Sequence[str]], float]
"""What the best lineup of a roster, by player id, makes in week `k` of the plan."""


@dataclass(frozen=True)
class Person:
    """One player as a move names him."""

    player_id: str
    name: str


@dataclass(frozen=True)
class Swap:
    """One add: who comes in, and who goes."""

    add: Person
    drop: Person

    @property
    def move_id(self) -> str:
        return f"{self.add.player_id}:{self.drop.player_id}"


class Rosters:
    """A week's best lineup with every add held so far made: the moves scored jointly (`Lineups`)."""

    def __init__(self, roster: Sequence[str], value: Value) -> None:
        self.roster = list(roster)
        self.value = value
        self.swaps: dict[str, Swap] = {}
        self._known: dict[tuple[int, frozenset[str]], float] = {}

    def made(self, swaps: Sequence[Swap]) -> list[str]:
        """The roster with each of `swaps` made: every drop out, every add in."""
        out = {s.drop.player_id for s in swaps}
        return [pid for pid in self.roster if pid not in out] + [s.add.player_id for s in swaps]

    def score(self, k: int, swaps: Sequence[Swap]) -> float:
        """What week `k` expects with `swaps` made, remembered."""
        ids = self.made(swaps)
        key = (k, frozenset(ids))
        if key not in self._known:
            self._known[key] = self.value(k, ids)
        return self._known[key]

    def expected(self, k: int, moves: Set[str], boost: str) -> float:
        """Week `k` with `moves` (by `move_id`) made; a league of adds plays no boost."""
        return self.score(k, [self.swaps[m] for m in sorted(moves) if m in self.swaps])


def inputs(
    weeks: Sequence[int],
    roster: Sequence[str],
    pickups: Sequence[Person],
    drops: Sequence[Person],
    value: Value,
    *,
    limit: int,
    budget: Sequence[MoveBudget],
    unit: str = "pts",
) -> PlanInputs:
    """The weeks ahead, each pickup paired with the drops he gains most over, and `limit` adds a week, in `unit`.

    Every pickup is tried over every drop; a pair is kept where it gains over the weeks at all, best first,
    `CANDIDATES` of them and `PER_DROP` letting any one player go. No weeks: nothing to plan.
    """
    if not weeks or limit <= 0:
        return nothing(limit, budget)
    rosters = Rosters(roster, value)
    base = [rosters.score(k, []) for k in range(len(weeks))]
    paired: list[tuple[float, Swap, list[float]]] = []
    for add in pickups:
        for drop in drops:
            swap = Swap(add=add, drop=drop)
            gains = [round(rosters.score(k, [swap]) - b, 2) for k, b in enumerate(base)]
            if sum(gains) > 0:
                paired.append((sum(gains), swap, gains))
    paired.sort(key=lambda found: (-found[0], found[1].move_id))
    kept: list[tuple[Swap, list[float]]] = []
    letting: dict[str, int] = {}
    for _, swap, gains in paired:
        if len(kept) == CANDIDATES:
            break
        if letting.get(swap.drop.player_id, 0) >= PER_DROP:
            continue
        letting[swap.drop.player_id] = letting.get(swap.drop.player_id, 0) + 1
        kept.append((swap, gains))
    rosters.swaps = {swap.move_id: swap for swap, _ in kept}
    return nothing(limit, budget).model_copy(
        update={
            "periods": [
                PlanPeriod(period=week, label=f"Week {week}", base=b) for week, b in zip(weeks, base, strict=True)
            ],
            "candidates": [
                CandidateMove(
                    move_id=swap.move_id,
                    title=f"{swap.add.name} for {swap.drop.name}",
                    add_id=swap.add.player_id,
                    add_name=swap.add.name,
                    drop_id=swap.drop.player_id,
                    drop_name=swap.drop.name,
                    gains=gains,
                )
                for swap, gains in kept
            ],
            "lineups": rosters,
            "unit": unit,
        }
    )


def nothing(limit: int, budget: Sequence[MoveBudget]) -> PlanInputs:
    """No weeks to plan, only the allowance: `limit` adds a week, refused past it, never carried over."""
    return PlanInputs(
        allowance=MoveBudget(kind="adds", amount=limit, limit=limit),
        renewal=MoveRenewal(per_period=limit, rolls=False),
        budget=list(budget),
    )
