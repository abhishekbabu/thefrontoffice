"""What the multi-gameweek planner is handed for an FPL squad (`PlanInputs`).

The gameweeks are the valuation's own horizon (`worth.HORIZON`), read off the same fixtures every
other figure is, so no fixture is fetched twice. Each gameweek's base is the best eleven of the
squad as it stands, captain doubled; a transfer's gain in a gameweek is what the best eleven gains
with it made, so a bench player bought for a bench player gains nothing. The moves on offer are the
to-do list's transfers (`rules.affordable_transfers`, untouchables never sold), each kept only where
it clears the to-do's own margin over the horizon. The chips are those left in each gameweek: the
Bench Boost is worth the best bench that week, the Triple Captain the captain once more, and the
Wildcard and Free Hit what the moves they free gain.
"""

from collections.abc import Sequence
from statistics import median

from thefrontoffice.adapters.outbound.competitions.premier_league.actions import TRANSFER_MARGIN, Plan
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import (
    MAX_FREE_TRANSFERS,
    MAX_PER_CLUB,
    Transfer,
    Value,
    affordable_transfers,
    best_lineup,
    chips_left,
    club_counts,
)
from thefrontoffice.adapters.outbound.platforms.fpl.types import Player, as_millions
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

BOOSTS = {"bboost": "bench", "3xc": "captain"}
"""Chips worth points of their own in a gameweek, by what they add: the bench, or the captain once more."""

FREES = {"wildcard": False, "freehit": True}
"""Chips whose worth is in the transfers they free, by whether those are undone after the gameweek."""

KEEP = 1.5
"""How much more than its usual gameweek in the horizon a Bench Boost or Triple Captain with weeks left past it must
add to be played: a half more is about what a double gameweek brings, and a chip spent on an ordinary week is one
not there for the double."""

FREES_LEAST = {"wildcard": 20.0, "freehit": 15.0}
"""Points a Wildcard (over the horizon) or a Free Hit (in its gameweek) with weeks left past the horizon must add
to be played inside it: about a captain's haul, since three transfers the free ones would have made anyway are not
what either is kept for."""


def inputs(plan: Plan, budget: Sequence[MoveBudget], *, over: bool) -> PlanInputs:
    """The gameweeks of the horizon, the transfers worth making and the chips left, for the search; no gameweeks
    once the season is `over`."""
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
    return PlanInputs(
        **shared,
        periods=[PlanPeriod(period=week, label=f"GW{week}", base=b) for week, b in zip(weeks, base, strict=True)],
        candidates=candidates(plan, values, base),
        boosts=boosts(plan, weeks, values, active=allowance.chip),
        funds=bank,
        funds_label=as_millions(bank),
        room={club: MAX_PER_CLUB - count for club, count in clubs.items()},
    )


def candidates(plan: Plan, values: Sequence[Value], base: Sequence[float]) -> list[CandidateMove]:
    """The to-do list's transfers, each with what the best eleven gains by it in every gameweek."""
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
        found.append(
            CandidateMove(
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
        )
    return found


def _swapped(plan: Plan, transfer: Transfer) -> list[Player]:
    return [transfer.incoming if p.id == transfer.out.id else p for p in plan.roster.players]


def boosts(plan: Plan, weeks: Sequence[int], values: Sequence[Value], *, active: str | None) -> list[Boost]:
    """Each chip left in any gameweek of the horizon, with the gameweeks it can go on, what it adds in each, and the
    least it must add to be played inside the horizon rather than kept (`least`).

    A chip already played on the first gameweek (`active`) is the search's to place there, not one to offer.
    """
    squad = plan.roster.players
    found: dict[str, Boost] = {}
    expires: set[str] = set()
    for i, week in enumerate(weeks):
        for chip in chips_left(plan.chips, plan.played, week):
            if (i == 0 and active) or (chip.name not in BOOSTS and chip.name not in FREES):
                continue
            boost = found.setdefault(
                chip.name,
                Boost(
                    name=chip.label,
                    periods=[],
                    gains=[0.0] * len(weeks) if chip.name in BOOSTS else [],
                    frees_moves=chip.name in FREES,
                    reverts=FREES.get(chip.name, False),
                ),
            )
            boost.periods.append(week)
            if chip.stop_event <= weeks[-1]:
                expires.add(chip.name)
            if chip.name in BOOSTS:
                boost.gains[i] = round(_added(squad, values[i], BOOSTS[chip.name]), 2)
    return [
        boost if name in expires else boost.model_copy(update={"least": least(name, boost, weeks)})
        for name, boost in found.items()
    ]


def least(name: str, boost: Boost, weeks: Sequence[int]) -> float:
    """What a chip with weeks left past the horizon must add to be played inside it (`KEEP`, `FREES_LEAST`)."""
    if name in FREES_LEAST:
        return FREES_LEAST[name]
    usual = median(boost.gains[i] for i, week in enumerate(weeks) if week in boost.periods)
    return round(KEEP * usual, 2)


def _added(squad: list[Player], value: Value, what: str) -> float:
    """What a chip adds to the best eleven of `squad` by `value`: its bench, or its captain once more."""
    best = best_lineup(squad, value)
    if what == "bench":
        return sum(value(p) for p in best.bench)
    return value(best.captain) if best.captain else 0.0
