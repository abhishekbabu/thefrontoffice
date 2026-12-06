"""Yahoo read with the session cookie, brought up to date by the server itself: the sync bookmark's plan, fetched here.

With the cookie the server can ask Yahoo whenever it likes, so what a browser
sync would fetch — each league's reads not held fresh — is fetched on a timer
instead, and a page opened afterwards reads it fresh rather than serving a stale
copy while it refreshes behind it.
"""

import logging
from collections.abc import Sequence
from datetime import timedelta
from typing import Protocol

from thefrontoffice.adapters.outbound.platforms.yahoo.capture import YahooCapture
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import YahooRead
from thefrontoffice.domain.errors import FrontOfficeError, SessionExpiredError

logger = logging.getLogger(__name__)

ROUNDS = 6
"""How many times the plan is read again: what one round stores (a league's teams) decides what the next asks for
(their rosters), as it does for the bookmark."""


class Fetching(Protocol):
    """What the sync fetches through: Yahoo asked now, whatever is held (`SessionResponses.fetch`)."""

    def fetch(self, read: YahooRead) -> str: ...


class SessionSync:
    """Fetches everything a sync would plan that is held past its TTL, through the session, every `every`."""

    def __init__(self, capture: YahooCapture, responses: Fetching, *, every: timedelta) -> None:
        self._capture = capture
        self._responses = responses
        self._every = every

    @property
    def every(self) -> timedelta:
        return self._every

    def sync(self, leagues: Sequence[str] = ()) -> int:
        """Fetch what is due of `leagues` (every one, where empty), round after round until nothing new is, each
        read once; how many were stored.

        A read Yahoo fails is skipped and said in the log: one bad page should not keep the rest stale.

        Raises:
            SessionExpiredError: Yahoo refused the cookie; nothing more is asked.
        """
        fetched: set[str] = set()
        stored = 0
        for _ in range(ROUNDS):
            due = [read for read in self._capture.due(leagues) if read.path not in fetched]
            if not due:
                break
            for read in due:
                fetched.add(read.path)
                try:
                    self._responses.fetch(read)
                except SessionExpiredError:
                    raise
                except FrontOfficeError as e:
                    logger.warning(f"Yahoo sync skipped {read.path}: {e}")
                    continue
                stored += 1
        if stored:
            self._capture.synced()
        logger.info(f"Yahoo sync stored {stored} of {len(fetched)} reads due")
        return stored
