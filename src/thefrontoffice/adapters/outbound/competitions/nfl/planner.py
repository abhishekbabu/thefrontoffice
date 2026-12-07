"""What the move planner is handed for a football league's weekly adds (`adds_plan`).

The weeks are the outlook's (`outlook.WEEKS_AHEAD`), on Sleeper's projections for each, byes
included. A week is valued as the outlook values it: the best legal lineup's projected points,
nobody under a long ruling in it (`outlook.available_lineup`). A pickup gains what that lineup
gains with him in a drop's place.

The pickups are the free agents projected most over the weeks, signable and under no long ruling;
the drops are the to-do list's own (`actions.drop_candidate`) taken in turn, so an untouchable, a
starter or a player whose role grew is never let go.

Sleeper caps no week's adds, so the plan does (`WEEKLY_ADDS`).
"""

from collections.abc import Callable, Sequence

from thefrontoffice.adapters.outbound.competitions import adds_plan
from thefrontoffice.adapters.outbound.competitions.nfl.actions import drop_candidate
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import lineup_points
from thefrontoffice.adapters.outbound.competitions.nfl.model import NFLSource, Projection, active
from thefrontoffice.adapters.outbound.competitions.nfl.outlook import available_lineup, projected, weeks_ahead
from thefrontoffice.adapters.outbound.competitions.nfl.rules import long_term
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.domain.models import MoveBudget, PlanInputs

WEEKLY_ADDS = 2
"""Adds a plan makes in one week where the league sets no limit: a bye's hole and an injury's, no more churn."""

PICKUPS = 4
"""Free agents tried at each position, projected most over the weeks: ranked across positions, the wire's best
are all quarterbacks, none of whom a one-quarterback lineup starts."""

DROPS = 3
"""Players tried as the one to make way, the to-do list's first: past three it is cutting a starter."""


def inputs(client: NFLSource, state: Week, signable: Callable[[str], bool], budget: Sequence[MoveBudget]) -> PlanInputs:
    """The outlook's weeks, the wire's best paired with the to-do's drops, and `WEEKLY_ADDS` a week."""
    weeks = weeks_ahead(state)
    shown = [MoveBudget(kind="adds", amount=WEEKLY_ADDS, limit=WEEKLY_ADDS), *budget]
    if not weeks:
        return adds_plan.nothing(WEEKLY_ADDS, shown)
    projections = projected(client, state, weeks)

    def value(k: int, ids: Sequence[str]) -> float:
        return lineup_points(available_lineup(state, ids, projections[weeks[k]]))

    totals: dict[str, float] = {}
    for found in projections.values():
        for pid, p in found.items():
            totals[pid] = totals.get(pid, 0.0) + p.points
    seen = {pid: p for found in projections.values() for pid, p in found.items()}
    ranked = sorted(
        (
            pid
            for pid in totals
            if pid not in state.owned and signable(pid) and not _long(state, pid) and totals[pid] > 0
        ),
        key=lambda pid: (-totals[pid], pid),
    )
    by_position: dict[str, list[str]] = {}
    for pid in ranked:
        by_position.setdefault(seen[pid].position, []).append(pid)
    pickups = [pid for found in by_position.values() for pid in found[:PICKUPS]]
    return adds_plan.inputs(
        weeks,
        active(state.roster),
        [adds_plan.Person(pid, seen[pid].name) for pid in pickups],
        [adds_plan.Person(p.player_id, p.name) for p in _drops(state)],
        value,
        limit=WEEKLY_ADDS,
        budget=shown,
    )


def _drops(state: Week) -> list[Projection]:
    """The to-do list's drops in turn: its first, then its first once he is kept, `DROPS` of them."""
    found: list[Projection] = []
    held = set(active(state.roster))
    among = [p for p in state.projected if p.player_id in held]
    while len(found) < DROPS and (drop := drop_candidate(state, among, {p.player_id for p in found})) is not None:
        found.append(drop)
    return found


def _long(state: Week, player_id: str) -> bool:
    meta = state.players.get(player_id)
    return meta is not None and long_term(meta.injury_status)
