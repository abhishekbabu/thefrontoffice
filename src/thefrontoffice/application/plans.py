"""Moves the manager has planned for a later day, and the to-do item each becomes on it.

A pickup made because a starter is hurt has an end date: the day he is back.
Deciding then what goes is a decision for now — "when Schröder returns, drop
Reaves" — and the list should bring it back on that day rather than leave it
to memory. Kept per league, the same in every competition: a day, who goes,
who comes.

A plan never drops an untouchable: one is refused when it is made, and one
whose player has been marked since is held back from the list rather than
offered.

A planned move is filed as the competition's own: an add or claim where the
league has a pool nobody holds, a transfer where it trades against a market.

A planned day is a date on the league's calendar, not an instant. It is
offered from the day before, so whichever side of midnight the league's clock
sits on, it is on the list by its day.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.errors import InvalidRequestError, NotFoundError
from thefrontoffice.domain.models import Action, PlannedMove, PlannedMoveDraft, RosterMove, RosterPlan
from thefrontoffice.domain.ports import RosterPlanStore, UntouchableSource

logger = logging.getLogger(__name__)

AHEAD = timedelta(days=1)
"""How early a planned move is put on the list: a day, so a league's day that starts before UTC's still has it."""

PLAN_KEY = "plan"
"""What a planned move's to-do key starts with, so a decision on it is kept as on any other item."""


def plan_scope(key: str, league_id: str) -> str:
    """Where one league's planned moves are kept, under the competition's registry key."""
    return scope("plans", key, league_id)


def utc_today() -> date:
    return datetime.now(UTC).date()


class RosterPlans:
    """One competition's planned moves, per league: what the page edits, and what the to-do list brings back."""

    def __init__(
        self,
        store: RosterPlanStore,
        key: str,
        untouchable: UntouchableSource,
        move: RosterMove = "waiver",
        today: Callable[[], date] = utc_today,
    ):
        """
        Args:
            move: how the competition brings a player in (`CompetitionProvider.roster_move`), which a planned
                move is filed as on the to-do list.
        """
        self._store = store
        self._move = move
        self._key = key
        self._untouchable = untouchable
        self._today = today

    def listed(self, league_id: str) -> RosterPlan:
        """Every move planned in `league_id`, soonest first."""
        moves = sorted(self._store.moves(plan_scope(self._key, league_id)), key=lambda m: m.day)
        return RosterPlan(moves=moves, move=self._move)

    def plan(self, league_id: str, draft: PlannedMoveDraft) -> RosterPlan:
        """Keep `draft` for its day; every move planned after it.

        Raises:
            InvalidRequestError: it drops an untouchable, or its day has passed.
        """
        reasons = []
        if draft.drop_id and draft.drop_id in self._untouchable.of(league_id):
            reasons.append(f"{draft.drop_name or draft.drop_id} is untouchable: never a drop.")
        if draft.day < self._today() - AHEAD:
            reasons.append("A planned move's day has to be today or later.")
        if reasons:
            raise InvalidRequestError(reasons)
        where = plan_scope(self._key, league_id)
        move = PlannedMove(move_id=uuid.uuid4().hex[:12], **draft.model_dump())
        self._store.save(where, [*self._store.moves(where), move])
        return self.listed(league_id)

    def remove(self, league_id: str, move_id: str) -> RosterPlan:
        """Forget one planned move; every move planned after it.

        Raises:
            NotFoundError: nothing is planned under `move_id`.
        """
        where = plan_scope(self._key, league_id)
        moves = self._store.moves(where)
        kept = [m for m in moves if m.move_id != move_id]
        if len(kept) == len(moves):
            raise NotFoundError(f"a planned move {move_id!r}")
        self._store.save(where, kept)
        return self.listed(league_id)

    def due(self, league_id: str) -> list[Action]:
        """Each planned move whose day has come, or comes tomorrow, as a to-do item; none dropping an untouchable."""
        horizon = self._today() + AHEAD
        held = self._untouchable.of(league_id)
        found = []
        for move in self.listed(league_id).moves:
            if move.day > horizon:
                continue
            if move.drop_id in held:
                logger.info(f"{self._key}: holding back a plan that drops untouchable {move.drop_id}")
                continue
            found.append(action(move, self._move))
        return found


def action(move: PlannedMove, kind: RosterMove = "waiver") -> Action:
    """A planned move as the to-do list shows it: the competition's own roster move, due on its day."""
    reason = f"Planned for when {move.returning} is back." if move.returning else "Planned for this day."
    return Action(
        kind=kind,
        urgency="soon",
        key=f"{PLAN_KEY}:{move.move_id}",
        title=move.title(),
        reason=reason,
        when=f"{move.day:%a} {move.day.day} {move.day:%b}",
        player_id=move.add_id or move.drop_id,
        drop=move.drop_id if move.add_id else "",
    )
