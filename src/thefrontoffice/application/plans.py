"""Moves the manager has planned for a later day, and the to-do item each becomes on it.

A pickup made because a starter is hurt has an end date: the day he is back.
Deciding then what goes is a decision for now — "when Schröder returns, drop
Reaves" — and the list should bring it back on that day rather than leave it
to memory. Kept per league, the same in every competition: a day, who goes,
who comes.

A plan never drops an untouchable: one is refused when it is made, and one
whose player has been marked since is held back from the list rather than
offered.

A move overtaken before its day — his drop already off your roster, his add
taken by somebody else — is marked void, with why, rather than cleared: the
manager sees the decision he made and what undid it, and forgets or re-plans
it himself. Void is read against the rosters on every listing and never kept,
so a roster read that fails or lags voids nothing for good. A void move is
never put on the to-do list.

A move carried out is done, not void: the decision log (`decisions.py`) saw
its to-do item made, or failing that the rosters show it on or after its day —
the drop gone and the add held. A done move says when, and is never put on the
to-do list again.

A planned move is filed as the competition's own: an add or claim where the
league has a pool nobody holds, a transfer where it trades against a market.

A planned day is a date on the league's calendar, not an instant. It is
offered from the day before, so whichever side of midnight the league's clock
sits on, it is on the list by its day.
"""

import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.errors import FrontOfficeError, InvalidRequestError, NotFoundError
from thefrontoffice.domain.models import Action, LoggedMove, PlannedMove, PlannedMoveDraft, RosterMove, RosterPlan
from thefrontoffice.domain.ports import RosterPlanStore, SubjectProvider, UntouchableSource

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
        rosters: SubjectProvider | None = None,
        made: Callable[[str], Sequence[LoggedMove]] | None = None,
        today: Callable[[], date] = utc_today,
    ):
        """
        Args:
            move: how the competition brings a player in (`CompetitionProvider.roster_move`), which a planned
                move is filed as on the to-do list.
            rosters: whose roster and drawers a move is read against for being void; None reads none.
            made: the moves the decision log saw made in a league, a planned one's to-do item among them.
        """
        self._store = store
        self._move = move
        self._rosters = rosters
        self._made = made
        self._key = key
        self._untouchable = untouchable
        self._today = today

    def listed(self, league_id: str) -> RosterPlan:
        """Every move planned in `league_id`, soonest first, each marked done where it was made and void where the
        rosters have overtaken it."""
        moves = sorted(self._store.moves(plan_scope(self._key, league_id)), key=lambda m: m.day)
        return RosterPlan(moves=self._voided(league_id, moves), move=self._move)

    def _voided(self, league_id: str, moves: list[PlannedMove]) -> list[PlannedMove]:
        """`moves`, each made marked done with its day, and each whose drop is no longer yours or whose add is held
        already marked void with why.

        A roster that will not load voids nothing; a drawer that will not load leaves its add as planned.
        """
        if not moves:
            return moves
        logged = self._logged(league_id)
        moves = [move.model_copy(update={"done": logged.get(move.move_id)}) for move in moves]
        if self._rosters is None:
            return moves
        try:
            yours = {card.player_id for card in self._rosters.roster(league_id)}
        except FrontOfficeError as e:
            logger.warning(f"{self._key}: reading no plan as void, the roster will not load: {e}")
            return moves
        today = self._today()
        return [
            move
            if move.done
            else move.model_copy(update={"done": move.day})
            if move.day <= today and carried(move, yours)
            else move.model_copy(update={"void": self._why_void(league_id, move, yours)})
            for move in moves
        ]

    def _logged(self, league_id: str) -> dict[str, date]:
        """The day each planned move's to-do item was seen made, by the move's id."""
        if self._made is None:
            return {}
        prefix = f"{PLAN_KEY}:"
        return {
            move.key.removeprefix(prefix): move.made_at.date()
            for move in self._made(league_id)
            if move.key.startswith(prefix) and move.made_at is not None
        }

    def _why_void(self, league_id: str, move: PlannedMove, yours: set[str]) -> str:
        if move.drop_id and move.drop_id not in yours:
            return f"{move.drop_name or move.drop_id} is no longer on your roster."
        if not move.add_id:
            return ""
        if move.add_id in yours:
            return f"{move.add_name or move.add_id} is on your roster already."
        if self._rosters is None:
            return ""
        try:
            detail = self._rosters.player(league_id, move.add_id)
        except FrontOfficeError as e:
            logger.warning(f"{self._key}: reading planned add {move.add_id} as open, his drawer will not load: {e}")
            return ""
        # `owner` is empty where any number of managers can hold one player, which no rival's pick undoes.
        return f"{detail.name} is on {detail.owner}." if detail.owner and not detail.available else ""

    def plan(self, league_id: str, draft: PlannedMoveDraft) -> RosterPlan:
        """Keep `draft` for its day; every move planned after it.

        Raises:
            InvalidRequestError: it drops an untouchable, or its day has passed.
        """
        self._check(league_id, draft)
        where = plan_scope(self._key, league_id)
        move = PlannedMove(move_id=uuid.uuid4().hex[:12], **draft.model_dump())
        self._store.save(where, [*self._store.moves(where), move])
        return self.listed(league_id)

    def edit(self, league_id: str, move_id: str, draft: PlannedMoveDraft) -> RosterPlan:
        """Make the move planned under `move_id` `draft` instead, keeping its id; every move planned after it.

        Raises:
            NotFoundError: nothing is planned under `move_id`.
            InvalidRequestError: it drops an untouchable, or its day has passed.
        """
        where = plan_scope(self._key, league_id)
        moves = self._store.moves(where)
        if all(m.move_id != move_id for m in moves):
            raise NotFoundError(f"a planned move {move_id!r}")
        self._check(league_id, draft)
        edited = PlannedMove(move_id=move_id, **draft.model_dump())
        self._store.save(where, [edited if m.move_id == move_id else m for m in moves])
        return self.listed(league_id)

    def _check(self, league_id: str, draft: PlannedMoveDraft) -> None:
        reasons = []
        if draft.drop_id and draft.drop_id in self._untouchable.of(league_id):
            reasons.append(f"{draft.drop_name or draft.drop_id} is untouchable: never a drop.")
        if draft.day < self._today() - AHEAD:
            reasons.append("A planned move's day has to be today or later.")
        if reasons:
            raise InvalidRequestError(reasons)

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
        """Each planned move whose day has come, or comes tomorrow, as a to-do item; none void or dropping an
        untouchable. Only those are read against the rosters."""
        horizon = self._today() + AHEAD
        held = self._untouchable.of(league_id)
        found = []
        for move in sorted(self._store.moves(plan_scope(self._key, league_id)), key=lambda m: m.day):
            if move.day > horizon:
                continue
            if move.drop_id in held:
                logger.info(f"{self._key}: holding back a plan that drops untouchable {move.drop_id}")
                continue
            found.append(move)
        return [action(move, self._move) for move in self._voided(league_id, found) if not move.void and not move.done]


def carried(move: PlannedMove, yours: set[str]) -> bool:
    """Whether the rosters show `move` made: his drop gone, where it has one, and his add held, where it has one."""
    return (not move.drop_id or move.drop_id not in yours) and (not move.add_id or move.add_id in yours)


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
