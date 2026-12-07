"""The moves the app suggested that the manager made: why each was suggested then, and how it has gone since.

Every read of the week keeps the moves its to-do list suggests, as they read
then. A later read that finds one made — the player in, the other out, on the
roster the league now shows — dates it and keeps it. Read off the roster
rather than the league's transaction feed, so a lineup move counts as well as
an add, and so it works alike wherever a platform has no feed. A suggestion
that leaves the list unmade is let go: the app suggested something else.

How each move went is the competition's to say, in its own scoring, for the
players it moved, from the round it was made in (`OutcomeProvider`).
"""

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import Action, ActionKind, LoggedMove, MovedPlayer, Side, Stat
from thefrontoffice.domain.ports import MoveStore, OutcomeProvider

logger = logging.getLogger(__name__)

TRACKED: frozenset[ActionKind] = frozenset({"lineup", "waiver", "transfer"})
"""The moves a roster shows made: who starts, who is held. A trade is the other manager's to accept, a chip
leaves no player moved."""

KEPT = 50
"""Made moves kept per league, newest: a season's worth for anybody, and a page's worth to read."""


def log_scope(key: str, league_id: str) -> str:
    """Where one league's moves are kept, under the competition's registry key."""
    return scope("moves", key, league_id)


def _rows(side: Side) -> tuple[set[str], set[str]]:
    """The ids `side` starts, and every id it holds."""
    lineup = {row.player_id for row in side.lineup if row.player_id}
    return lineup, lineup | {row.player_id for row in [*side.bench, *side.reserve] if row.player_id}


def made(move: LoggedMove, side: Side) -> bool:
    """Whether `side` shows `move` made: everyone it brings in there, nobody it takes out.

    A lineup move is read against who starts; any other against who is held at all.
    """
    lineup, held = _rows(side)
    among = lineup if move.kind == "lineup" else held
    return all(p.player_id in among for p in move.into) and not any(p.player_id in among for p in move.out)


def suggested(action: Action, side: Side, now: datetime) -> LoggedMove | None:
    """`action` as a move to watch for; None for one a roster cannot show made."""
    if action.kind not in TRACKED or not action.key or not action.player_id:
        return None
    # A waiver add names the starter it would replace only to say where he plays: who leaves is the drop.
    leaving = action.drop if action.kind == "waiver" else action.replaces
    names = {row.player_id: row.player for row in [*side.lineup, *side.bench, *side.reserve]}
    names |= {player.player_id: player.name for player in action.players}
    return LoggedMove(
        key=action.key,
        kind=action.kind,
        title=action.title,
        reason=action.reason,
        verdict=action.verdict,
        win_change=action.win_change,
        pickup=action.pickup,
        swings=action.swings,
        into=[MovedPlayer(player_id=action.player_id, name=names.get(action.player_id, ""))],
        out=[MovedPlayer(player_id=leaving, name=names.get(leaving, ""))] if leaving else [],
        suggested_at=now,
    )


class DecisionLog:
    """Keeps each league's suggested moves and notices which the manager made."""

    def __init__(self, store: MoveStore, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._store = store
        self._clock = clock

    def observe(self, key: str, league_id: str, actions: Sequence[Action], side: Side, week: int | None) -> None:
        """Date every pending move `side` shows made, and keep what `actions` suggests now as pending.

        A failure to keep them is logged and dropped: the week is read either way.
        """
        try:
            self._observe(log_scope(key, league_id), actions, side, week)
        except FrontOfficeError as e:
            logger.warning(f"Not logging this week's moves: {e}")

    def _observe(self, where: str, actions: Sequence[Action], side: Side, week: int | None) -> None:
        kept = self._store.moves(where)
        now = self._clock()
        done = [move for move in kept if move.made_at is not None]
        pending = {move.key: move for move in kept if move.made_at is None}
        names = {row.player_id: row.player for row in [*side.lineup, *side.bench, *side.reserve]}
        newly = [
            move.model_copy(update={"made_at": now, "week": week, "into": _named(move.into, names)})
            for move in pending.values()
            if made(move, side)
        ]
        listed = []
        for action in actions:
            move = suggested(action, side, now)
            if move is None or move.key in {m.key for m in newly} or made(move, side):
                continue
            first = pending.get(move.key)
            # Its reasoning as it last read, from when it was first suggested.
            listed.append(move.model_copy(update={"suggested_at": first.suggested_at}) if first else move)
        if newly or listed or pending:
            self._store.save(where, [*(done + newly)[-KEPT:], *listed])

    def made(self, key: str, league_id: str) -> list[LoggedMove]:
        """Every move the manager made of those suggested, newest first."""
        moves = [move for move in self._store.moves(log_scope(key, league_id)) if move.made_at is not None]
        return sorted(moves, key=lambda move: move.made_at or move.suggested_at, reverse=True)


def _named(players: list[MovedPlayer], names: dict[str, str]) -> list[MovedPlayer]:
    """Each player with the name the roster now gives him, where the suggestion could not: a free agent added."""
    return [p if p.name else p.model_copy(update={"name": names.get(p.player_id, "")}) for p in players]


def with_outcomes(moves: list[LoggedMove], provider: OutcomeProvider, league_id: str) -> list[LoggedMove]:
    """Each move with what every player it moved has scored since its round; as it was where that cannot be read.

    One read per round moves were made in, not per move.
    """
    rounds = sorted({move.week for move in moves if move.week is not None})
    scored: dict[int, dict[str, Stat]] = {}
    for week in rounds:
        ids = sorted({p.player_id for move in moves if move.week == week for p in [*move.into, *move.out]})
        try:
            scored[week] = provider.scored_since(league_id, ids, week)
        except FrontOfficeError as e:
            logger.warning(f"Showing the moves of round {week} without how they went: {e}")
    return [_scored(move, scored.get(move.week, {}) if move.week is not None else {}) for move in moves]


def _scored(move: LoggedMove, scored: dict[str, Stat]) -> LoggedMove:
    lines = [
        stat.model_copy(update={"label": f"{side} · {player.name or player.player_id}"})
        for side, players in (("In", move.into), ("Out", move.out))
        for player in players
        if (stat := scored.get(player.player_id)) is not None
    ]
    return move.model_copy(update={"outcome": lines})
