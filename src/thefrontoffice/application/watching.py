"""Trade offers looked at in the background, so what became of one does not wait on the app being opened.

A platform that lists an offer only while it waits (`OfferWatchProvider`) says
nothing of one gone: the app must have seen it waiting, and seen the answer the
other way come up, to read it as countered rather than unknown. Run by the
server's background sync alongside each platform's own (`PlatformSync`), every
league of every competition that offers it, a league that will not load left to
the next round.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta

from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.ports import LeagueRef

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WatchedLeagues:
    """One competition's leagues, as the watch reads them: how to list them, and how to look at one's offers."""

    key: str
    leagues: Callable[[], Sequence[LeagueRef]]
    watch: Callable[[str], int]
    """Record the offers waiting in a league now, settling any gone; how many still wait (`watch_offers`)."""


class OfferWatch:
    """Every watched league's offers looked at, every `every`: a `PlatformSync` the server's sync runs when due."""

    def __init__(self, sources: Callable[[], Sequence[WatchedLeagues]], *, every: timedelta) -> None:
        """`sources` lists the competitions to watch, built anew each round, so one configured since is watched."""
        self._sources = sources
        self._every = every

    @property
    def every(self) -> timedelta:
        return self._every

    def sync(self, leagues: Sequence[str] = ()) -> int:
        """Look at the offers of `leagues`, every watched league where empty; how many offers still wait across them. A
        competition or league that will not load is logged and left to the next round."""
        waiting = 0
        for source in self._sources():
            try:
                found = source.leagues()
            except FrontOfficeError as e:
                logger.warning(f"Watching no offers in {source.key}, whose leagues would not list: {e}")
                continue
            for league in found:
                if leagues and league.league_id not in leagues:
                    continue
                try:
                    waiting += source.watch(league.league_id)
                except FrontOfficeError as e:
                    logger.warning(f"Watching no offers in {source.key} league {league.league_id} this round: {e}")
        return waiting
