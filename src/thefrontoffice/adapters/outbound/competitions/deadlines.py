"""When each to-do item locks, alike in every competition: at a game's start, or at the round's deadline.

A competition whose players lock one by one (the NFL at kickoff, the NBA at
tip-off) dates a move by the earlier start of the players it moves, read off
the rows its summary already shows (`Spot.kickoff`). One whose whole round
locks at once (FPL) dates every move by that. Neither dates a move for a week
still to come, nor one it cannot place: a guessed lock is worse than none.
"""

from collections.abc import Sequence
from datetime import datetime

from thefrontoffice.domain.models import Action, Deadline, Side

LOCKED_BY_PLAYERS = frozenset({"lineup", "waiver"})
"""The moves that lock with the players they move; a trade or a chip locks on the platform's own clock."""


def kickoffs(side: Side | None) -> dict[str, datetime]:
    """When each of a side's players' games start, by player id, for those not yet under way."""
    if side is None:
        return {}
    rows = [*side.lineup, *side.bench, *side.reserve]
    return {row.player_id: row.kickoff for row in rows if row.player_id and row.kickoff is not None}


def at_kickoff(actions: list[Action] | None, side: Side | None, locks: str) -> list[Action] | None:
    """Each lineup or waiver move of this week dated by the earliest start among the players it moves.

    Only the players on `side` count: a free agent's game says nothing of when the starter he would replace
    locks, so an add dates by who it puts out, and one that puts out nobody of `side`'s is not dated.
    """
    if actions is None:
        return None
    starts = kickoffs(side)
    dated = []
    for action in actions:
        times = [starts[p] for p in (action.player_id, action.replaces) if p in starts]
        if action.kind in LOCKED_BY_PLAYERS and action.urgency != "later" and times:
            action = action.model_copy(update={"deadline": Deadline(at=min(times), locks=locks)})
        dated.append(action)
    return dated


def at_round(actions: Sequence[Action], deadline: Deadline) -> list[Action]:
    """Every move dated by the round's one deadline: the caller passes only moves of the round it closes."""
    return [action.model_copy(update={"deadline": deadline}) for action in actions]
