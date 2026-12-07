"""What the multi-gameweek planner is handed for an FPL squad (`PlanInputs`).

The gameweeks are the valuation's own horizon (`worth.HORIZON`), read off the same fixtures every
other figure is, so no fixture is fetched twice. Each gameweek's base is the best eleven of the
squad as it stands, captain doubled. The moves on offer are the to-do list's transfers
(`rules.affordable_transfers`, untouchables never sold), each kept only where it clears the to-do's
own margin over the horizon; each carries what the best eleven gains with it alone, which the search
shortlists on.

What a gameweek expects with several transfers made is scored jointly (`Squads`): the best eleven is
re-picked from the squad with every one of them made, and a Bench Boost or Triple Captain is valued
on that squad, not the one before the transfers. A Free Hit fields that gameweek's best affordable
fifteen (`freehit.best_fifteen`), and a Wildcard is worth the transfers it frees. Each chip issued is
its own boost, so one issued in both halves of the season is two, each played once inside its own
window; one whose window runs past the horizon has its gameweeks `later`, which the search weighs keeping it for.
"""

from collections.abc import Sequence, Set
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions.premier_league.actions import TRANSFER_MARGIN, Plan
from thefrontoffice.adapters.outbound.competitions.premier_league.freehit import best_fifteen
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import (
    MAX_FREE_TRANSFERS,
    MAX_PER_CLUB,
    Lineup,
    Transfer,
    Value,
    affordable_transfers,
    best_lineup,
    chips_left,
    club_counts,
)
from thefrontoffice.adapters.outbound.platforms.fpl.types import Chip, Player, as_millions
from thefrontoffice.domain.models import (
    Boost,
    CandidateMove,
    MoveBudget,
    MoveRenewal,
    PlanInputs,
    PlanPeriod,
)

CANDIDATES = 12
"""Transfers handed to the search: the best few by the horizon, more than any plan makes."""

BOOSTS = {"bboost": "bench", "3xc": "captain", "freehit": "fifteen"}
"""Chips worth points of their own in a gameweek, by what they add: the bench, the captain once more, or that
week's best fifteen."""

FREES = frozenset({"wildcard"})
"""Chips whose worth is in the transfers they free, which stay made."""


@dataclass(frozen=True)
class Squads:
    """What each gameweek of the horizon expects with transfers made together and a chip played (`Lineups`)."""

    squad: Sequence[Player]
    values: Sequence[dict[int, float]]
    """Each gameweek's worth of everyone a transfer or the squad holds, by element id."""

    transfers: dict[str, Transfer]
    """Each candidate by `move_id`."""

    chips: dict[str, str]
    """What each chip offered adds, by `Boost.id`: `BOOSTS`' bench, captain or fifteen."""

    fifteens: Sequence[float]
    """What each gameweek's Free Hit fifteen expects, captain doubled."""

    def expected(self, k: int, moves: Set[str], boost: str) -> float:
        """Gameweek `k`'s best eleven, captain doubled, with every transfer in `moves` made and `boost` played."""
        what = self.chips.get(boost, "")
        if what == "fifteen":
            return self.fifteens[k]
        incoming = {t.out.id: t.incoming for i in moves if (t := self.transfers.get(i)) is not None}
        week = self.values[k]

        def value(p: Player) -> float:
            return week.get(p.id, 0.0)

        best = best_lineup([incoming.get(p.id, p) for p in self.squad], value)
        return best.points + _added(best, value, what)


def inputs(plan: Plan, budget: Sequence[MoveBudget], *, over: bool) -> PlanInputs:
    """The gameweeks of the horizon, the transfers worth making and the chips left, for the search, with the squads
    that score them together; no gameweeks once the season is `over`."""
    allowance = next((b for b in budget if b.kind == "transfers"), MoveBudget(kind="transfers", amount=1, hit=4))
    renewal = MoveRenewal(per_period=1, cap=MAX_FREE_TRANSFERS, rolls=True)
    bank = plan.roster.squad.bank
    shared = {"allowance": allowance, "renewal": renewal, "budget": list(budget)}
    if over:
        return PlanInputs(**shared)
    weeks = sorted(plan.value.weeks) or [plan.upcoming.id]
    values = [plan.value.in_week(i) for i in range(len(weeks))]
    squad = plan.roster.players
    base = [best_lineup(squad, value).points for value in values]
    clubs = club_counts(squad)
    offered = transfers(plan, values, base)
    fifteens = [
        best_lineup(best_fifteen(squad, plan.market, bank, value, plan.selling), value).points for value in values
    ]
    chips = boosts(plan, weeks, values, base, fifteens, active=allowance.chip)
    everyone = [*squad, *(t.incoming for _, t in offered)]
    return PlanInputs(
        **shared,
        periods=[PlanPeriod(period=week, label=f"GW{week}", base=b) for week, b in zip(weeks, base, strict=True)],
        candidates=[move for move, _ in offered],
        boosts=[boost for boost, _ in chips],
        funds=bank,
        funds_label=as_millions(bank),
        room={club: MAX_PER_CLUB - count for club, count in clubs.items()},
        lineups=Squads(
            squad=squad,
            values=[{p.id: value(p) for p in everyone} for value in values],
            transfers={move.move_id: transfer for move, transfer in offered},
            chips={boost.id: BOOSTS[name] for boost, name in chips if name in BOOSTS},
            fifteens=fifteens,
        ),
    )


def transfers(plan: Plan, values: Sequence[Value], base: Sequence[float]) -> list[tuple[CandidateMove, Transfer]]:
    """The to-do list's transfers, each with what the best eleven gains by it alone in every gameweek."""
    options = affordable_transfers(
        plan.roster.players,
        list(plan.market),
        plan.roster.squad.bank,
        selling=dict(plan.selling),
        limit=CANDIDATES,
        value=plan.value.horizon,
        keep=plan.untouchable,
    )
    found = []
    for transfer in options:
        gains = [
            round(best_lineup(_swapped(plan, transfer), value).points - b, 2)
            for value, b in zip(values, base, strict=True)
        ]
        if sum(gains) < TRANSFER_MARGIN:
            continue
        out, incoming = transfer.out, transfer.incoming
        move = CandidateMove(
            move_id=f"{incoming.id}:{out.id}",
            title=f"{incoming.name} for {out.name}",
            add_id=str(incoming.id),
            add_name=incoming.name,
            drop_id=str(out.id),
            drop_name=out.name,
            gains=gains,
            cost=transfer.cost,
            joins=incoming.team,
            leaves=out.team,
        )
        found.append((move, transfer))
    return found


def _swapped(plan: Plan, transfer: Transfer) -> list[Player]:
    return [transfer.incoming if p.id == transfer.out.id else p for p in plan.roster.players]


def boosts(
    plan: Plan,
    weeks: Sequence[int],
    values: Sequence[Value],
    base: Sequence[float],
    fifteens: Sequence[float],
    *,
    active: str | None,
) -> list[tuple[Boost, str]]:
    """Each chip issued that is left in any gameweek of the horizon, by the game's name, with the gameweeks it can go
    on and what it adds in each on the squad as it stands; one issued in both halves is two.

    A chip already played on the first gameweek (`active`) is the search's to place there, not one to offer.
    """
    squad = plan.roster.players
    found: dict[Chip, Boost] = {}
    for i, week in enumerate(weeks):
        for chip in chips_left(plan.chips, plan.played, week):
            if (i == 0 and active) or (chip.name not in BOOSTS and chip.name not in FREES):
                continue
            what = BOOSTS.get(chip.name, "")
            boost = found.setdefault(
                chip,
                Boost(
                    name=chip.label,
                    key=f"{chip.name}:{chip.start_event}-{chip.stop_event}",
                    periods=[],
                    # Every gameweek's, its window's or not: the others are what its week is measured against.
                    gains=[
                        round(_alone(squad, v, b, f, what), 2) for v, b, f in zip(values, base, fifteens, strict=True)
                    ]
                    if what
                    else [],
                    frees_moves=chip.name in FREES,
                    rebuilds=what == "fifteen",
                    later=max(0, chip.stop_event - weeks[-1]),
                ),
            )
            boost.periods.append(week)
    return [(boost, chip.name) for chip, boost in found.items()]


def _alone(squad: list[Player], value: Value, base: float, fifteen: float, what: str) -> float:
    """What a chip adds to the squad as it stands: its bench, its captain once more, or the Free Hit's fifteen over it."""
    if what == "fifteen":
        return fifteen - base
    best = best_lineup(squad, value)
    return _added(best, value, what)


def _added(best: Lineup, value: Value, what: str) -> float:
    """What a chip adds to a best eleven: its bench, or its captain once more; nothing for any other."""
    if what == "bench":
        return sum(value(p) for p in best.bench)
    if what == "captain" and best.captain is not None:
        return value(best.captain)
    return 0.0
