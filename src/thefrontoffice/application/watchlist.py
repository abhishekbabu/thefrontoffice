"""The free agents the manager is watching, and the to-do item each becomes once his role opens.

A backup is worth adding the day the starter ahead of him is ruled out, not
the week after the league has noticed. Starring him on the wire asks for
that: each week the to-do list reads every watched player's teammate splits
(`PlayerDetail.dependences`), and names an add for any whose role is boosted
by a teammate out now and who nobody holds. Such a role is borrowed, so the
add is a streamer, never a keeper.
"""

import logging
from collections.abc import Iterable

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import Action, PlayerDetail, RoleDependence, RosterMove, Watchlist, WatchMark
from thefrontoffice.domain.ports import PlayerListStore, SubjectProvider

logger = logging.getLogger(__name__)

MAX_WATCHED = 12
"""Players a league's watchlist holds: each is a drawer read on every week page, so the oldest star goes past it."""


def watch_scope(key: str, league_id: str) -> str:
    """Where one league's watchlist is kept, under the competition's registry key."""
    return scope("watchlist", key, league_id)


def opened(dependence: RoleDependence) -> bool:
    """Whether his role is open now: he does more without a teammate, and that teammate is out."""
    return dependence.direction == "boosted" and not dependence.back


class WatchedPlayers:
    """One competition's watchlists, per league: what the page stars, and what the to-do list flags."""

    def __init__(
        self, store: PlayerListStore, key: str, provider: SubjectProvider | None = None, move: RosterMove = "waiver"
    ):
        """
        Args:
            provider: whom a watched player's drawer is read from; None where only the list is kept or read.
            move: how the competition brings a player in, which a flagged add is filed as.
        """
        self._store = store
        self._key = key
        self._provider = provider
        self._move = move

    def listed(self, league_id: str) -> Watchlist:
        return Watchlist(player_ids=self._store.player_ids(watch_scope(self._key, league_id)))

    def mark(self, league_id: str, mark: WatchMark) -> Watchlist:
        """Star one player or clear his star; the watchlist after it, the oldest let go past `MAX_WATCHED`."""
        where = watch_scope(self._key, league_id)
        ids = [pid for pid in self._store.player_ids(where) if pid != mark.player_id]
        if mark.watched:
            ids.append(mark.player_id)
        ids = ids[-MAX_WATCHED:]
        self._store.save(where, ids)
        return Watchlist(player_ids=ids)

    def items(self, league_id: str, skip: Iterable[str] = ()) -> list[Action]:
        """An add for each watched player nobody holds whose role is open now, leaving out those in `skip`
        (whom the list already moves). A drawer that will not load leaves its player out, not the week."""
        if self._provider is None:
            return []
        moved = set(skip)
        found = []
        for pid in self.listed(league_id).player_ids:
            if pid in moved:
                continue
            try:
                detail = self._provider.player(league_id, pid)
            except FrontOfficeError as e:
                logger.warning(f"Leaving watched player {pid} off the to-do list: {e}")
                continue
            role = next((d for d in detail.dependences if opened(d)), None)
            if detail.available and role is not None:
                found.append(_item(detail, role, self._move))
        return found


def _item(detail: PlayerDetail, role: RoleDependence, kind: RosterMove) -> Action:
    """'Add Jalen Duren': watched, and his role open while the teammates it hangs on are out."""
    names = " and ".join(mate.name for mate in role.teammates)
    return Action(
        kind=kind,
        urgency="soon",
        key=f"watch:{detail.player_id}:{':'.join(sorted(mate.name for mate in role.teammates))}",
        title=f"Add {detail.name}",
        reason=f"Streamer: watched, and his role is open while {names} {'is' if len(role.teammates) == 1 else 'are'} "
        f"out. {role.label}: {role.figures}.",
        player_id=detail.player_id,
        pickup="streamer",
    )
