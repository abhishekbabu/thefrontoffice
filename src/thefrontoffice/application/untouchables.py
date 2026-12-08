"""The players the manager will not let go, whatever the figures say.

A drop is chosen by worth, and worth is a reading of the past and a
projection: it cannot see a role about to grow, a rookie being brought on,
or a manager's own conviction. Marking a player untouchable is that
conviction, kept per league, and every chooser of a drop, a trade or a
transfer out reads it before it reads any figure.

Where one squad plays every league — FPL, whose mini-leagues are tables over
the same fifteen — the marks are kept per squad instead, so one mark holds in
each of them. Marks once kept per league there are read with the squad's, and
moved onto it by the next mark made in that league.

Reading never writes. A mark on a player who has left your roster is kept,
not deleted: the list shows only the players you hold, as the roster reads
now, but a roster read short or failed — or a player traded back — loses no
mark. It can change no choice meanwhile: every chooser reads your roster alone.
Only the manager clears a mark.
"""

import logging
from collections.abc import Callable, Iterable

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import UntouchableMark, Untouchables
from thefrontoffice.domain.ports import MarkBindingProvider, UntouchableSource, UntouchableStore

logger = logging.getLogger(__name__)

SQUAD = "squad"
"""The segment a squad's scope carries, so a squad id never reads as a league id that happens to match it."""


def untouchable_scope(key: str, league_id: str) -> str:
    """Where one league's untouchables are kept, under the competition's registry key."""
    return scope("untouchables", key, league_id)


def squad_scope(key: str, squad_id: str) -> str:
    """Where one squad's untouchables are kept, for a competition whose every league plays the same squad."""
    return scope("untouchables", key, SQUAD, squad_id)


class UntouchableMarks:
    """One competition's untouchables, per league or per squad: what its provider reads, and what the page marks."""

    def __init__(self, store: UntouchableStore, key: str, squad: Callable[[str], str] | None = None):
        """
        Args:
            squad: the squad a league is played with, where one squad plays every league; None keeps marks per league.
        """
        self._store = store
        self._key = key
        self._squad = squad

    def of(self, league_id: str) -> frozenset[str]:
        return frozenset(self._read(league_id)[1])

    def listed(self, league_id: str, held: Callable[[], Iterable[str]] | None = None) -> Untouchables:
        """Every untouchable, shown only where on the roster `held` reads, where it reads one; nothing is deleted.

        `held` is asked only here, where the page lists the marks: a provider reading them already reads its
        own roster, and a mark outside it changes nothing there. A roster that will not load, or reads empty,
        hides nothing.
        """
        _, ids = self._read(league_id)
        roster = self._roster(held) if held is not None and ids else None
        return Untouchables(player_ids=[pid for pid in ids if pid in roster] if roster else ids)

    def mark(self, league_id: str, mark: UntouchableMark) -> Untouchables:
        """Mark one player untouchable or clear his mark; every untouchable in the league after it.

        The one write: any marks still kept per league are moved onto its squad with it.
        """
        where, ids = self._read(league_id)
        ids = [pid for pid in ids if pid != mark.player_id]
        if mark.untouchable:
            ids.append(mark.player_id)
        self._store.save(where, ids)
        former = untouchable_scope(self._key, league_id)
        if where != former and self._store.player_ids(former):
            self._store.save(former, [])
        return Untouchables(player_ids=ids)

    def _read(self, league_id: str) -> tuple[str, list[str]]:
        """Where `league_id`'s marks are kept, and what is kept there, with any still kept per league before its squad
        was; nothing is written."""
        if self._squad is None:
            where = untouchable_scope(self._key, league_id)
            return where, self._store.player_ids(where)
        where = squad_scope(self._key, self._squad(league_id))
        ids = self._store.player_ids(where)
        former = self._store.player_ids(untouchable_scope(self._key, league_id))
        return where, [*ids, *(pid for pid in former if pid not in ids)]

    def _roster(self, held: Callable[[], Iterable[str]]) -> set[str]:
        try:
            return set(held())
        except FrontOfficeError as e:
            logger.warning(f"{self._key}: showing every untouchable, the roster would not load: {e}")
            return set()


class BindingMarks:
    """The untouchables that bind a drop, per league: every mark, read through the provider where it waives some
    (`MarkBindingProvider`). What every chooser of a drop outside the provider reads — the inbox's best add, a
    planned move — so none of them refuses a drop the to-do list itself names."""

    def __init__(self, marks: UntouchableSource, provider: object):
        self._marks = marks
        self._provider = provider

    def of(self, league_id: str) -> frozenset[str]:
        marks = self._marks.of(league_id)
        if not marks or not isinstance(self._provider, MarkBindingProvider):
            return marks
        return self._provider.binding(league_id, marks)
