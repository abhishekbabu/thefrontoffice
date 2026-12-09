"""The leagues the manager pinned, to head every list of leagues.

A pin is the manager's own word on which league matters: no figure says it,
and a heuristic — private before public — only orders what nobody pinned.
"""

from thefrontoffice.domain.models import LeaguePin, PinnedLeague, PinnedLeagues
from thefrontoffice.domain.ports import LeaguePinStore


class LeaguePins:
    """Every pinned league, across every competition."""

    def __init__(self, store: LeaguePinStore):
        self._store = store

    def of(self) -> frozenset[tuple[str, str]]:
        """Each pinned league as (competition key, league id)."""
        return frozenset((league.key, league.league_id) for league in self._store.pinned())

    def pinned(self) -> PinnedLeagues:
        """Every pinned league, in the order pinned."""
        return PinnedLeagues(leagues=list(self._store.pinned()))

    def pin(self, change: LeaguePin) -> PinnedLeagues:
        """Pin one league or take its pin off; every pinned league after it."""
        leagues = [
            league
            for league in self._store.pinned()
            if (league.key, league.league_id) != (change.key, change.league_id)
        ]
        if change.pinned:
            leagues.append(PinnedLeague(key=change.key, league_id=change.league_id))
        self._store.save(leagues)
        return PinnedLeagues(leagues=leagues)
