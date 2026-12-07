"""What the move planner is handed for a basketball league's weekly adds (`adds_plan`).

The weeks are the outlook's (`outlook.WEEKS_AHEAD`), read off the same schedule and the same
readings. A week is valued as the wire is ranked: in what a game of each player is worth
(`worth.game_value`, the league's points or its categories' spreads), summed over the games the
daily lineups start. Each night seats the most valuable players its slots can hold at once — the
sets of players one lineup can seat are a matroid, so seating them best first is the best seating
(`lineup.seated`). A pickup gains the nights he starts that nobody as good would have, a drop
loses those nobody fills.

The pickups are the wire's best by that week's worth, never one ruled out; the drops are the to-do
list's (`actions.droppable`), so an untouchable, a riser or a hot hand is never let go.
"""

from collections.abc import Collection, Mapping, Sequence
from datetime import date

from thefrontoffice.adapters.outbound.competitions import adds_plan
from thefrontoffice.adapters.outbound.competitions.nba.actions import droppable
from thefrontoffice.adapters.outbound.competitions.nba.lineup import seated
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.outlook import Window
from thefrontoffice.adapters.outbound.competitions.nba.rules import INJURED_SLOTS, ruled_out
from thefrontoffice.adapters.outbound.competitions.nba.strength import nights
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading, game_value
from thefrontoffice.domain.models import MoveBudget, PlanInputs

PICKUPS = 12
"""Free agents tried, worth most over the weeks: past a dozen the wire is nobody's start."""

DROPS = 3
"""Players tried as the one to make way, the to-do list's first: past three it is cutting a regular."""


def inputs(
    windows: Sequence[Window],
    roster: Sequence[Player],
    wire: Sequence[Player],
    readings: Mapping[str, Reading],
    returns: Mapping[str, date],
    lineup: Sequence[str],
    *,
    limit: int,
    budget: Sequence[MoveBudget],
    untouchable: Collection[str] = (),
    points: bool = False,
) -> PlanInputs:
    """The weeks of `windows`, the wire's best paired with the to-do's drops, and `limit` adds a week; in points where
    the league is won on `points`, else in the categories' value."""
    owned = {p.player_key for p in roster}
    players = {p.player_key: p for p in [*wire, *roster]}
    per_game = {key: v for key, r in readings.items() if (v := game_value(r)) is not None}
    playing = [{key: nights(p, w.games, returns.get(key)) for key, p in players.items()} for w in windows]
    active = [p for p in roster if p.slot not in INJURED_SLOTS]
    slots = sum(1 for p in active if p.slot and p.slot != "BN") or len(active)

    def value(k: int, ids: Sequence[str]) -> float:
        by_night: dict[date, list[Player]] = {}
        for pid in ids:
            player = players[pid]
            if pid in owned and player.slot in INJURED_SLOTS:
                continue
            for night in playing[k].get(pid, []):
                by_night.setdefault(night, []).append(player)
        return round(sum(_seated(found, lineup, slots, per_game) for found in by_night.values()), 2)

    def worth(p: Player) -> float:
        return per_game.get(p.player_key, 0.0) * sum(len(week.get(p.player_key, [])) for week in playing)

    pickups = sorted(
        (p for p in wire if p.player_key not in owned and not ruled_out(p.status) and p.player_key in per_game),
        key=lambda p: (-worth(p), p.player_key),
    )[:PICKUPS]
    drops = [r.player for r in droppable(roster, readings, set(untouchable))][:DROPS]
    return adds_plan.inputs(
        [w.week for w in windows],
        [p.player_key for p in roster],
        [adds_plan.Person(p.player_key, p.name) for p in pickups],
        [adds_plan.Person(p.player_key, p.name) for p in drops],
        value,
        limit=limit,
        budget=budget,
        unit="pts" if points else "value",
    )


def _seated(playing: Sequence[Player], lineup: Sequence[str], slots: int, per_game: Mapping[str, float]) -> float:
    """What one night's best lineup is worth: its players seated best first while a slot still takes them; without
    the league's slots, the best `slots` of them."""
    ranked = sorted(playing, key=lambda p: (-per_game.get(p.player_key, 0.0), p.player_key))
    if not lineup:
        return sum(per_game.get(p.player_key, 0.0) for p in ranked[:slots])
    chosen: list[Player] = []
    for player in ranked:
        if seated([*chosen, player], lineup) > len(chosen):
            chosen.append(player)
    return sum(per_game.get(p.player_key, 0.0) for p in chosen)
