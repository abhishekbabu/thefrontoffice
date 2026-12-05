"""Each platform the server can read unattended, brought up to date in the background while the app is open.

The server runs every platform's sync once it starts and again whenever one is
due, on a thread of its own, so a page opened later finds its reads fresh rather
than serving a stale copy while it refreshes. Which platforms, and how often, is
theirs to say (`PlatformSync`): this knows none of them.
"""

import logging
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta

from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.ports import PlatformSync

logger = logging.getLogger(__name__)

TICK = timedelta(minutes=1)
"""How often the thread looks for a sync that has come due: the finest interval a platform can usefully name."""


class Syncing:
    """Runs each platform's sync when due: at once on start, then every `PlatformSync.every`."""

    def __init__(
        self,
        syncs: Mapping[str, Callable[[], PlatformSync | None]],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        """
        Args:
            syncs: each platform's sync, built as its settings stand when asked; None where it is not to sync now.
            clock: the time now, aware UTC.
        """
        self._syncs = syncs
        self._clock = clock
        self._last: dict[str, datetime] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_due(self) -> dict[str, int]:
        """Sync each platform whose last sync is older than it asks, or that has not synced in this process; how
        many reads each stored. A sync that fails is logged and tried again when next due, never raised: the pages
        say how stale they are on their own."""
        now = self._clock()
        stored: dict[str, int] = {}
        for platform, build in self._syncs.items():
            sync = build()
            last = self._last.get(platform)
            if sync is None or (last is not None and now - last < sync.every):
                continue
            self._last[platform] = now
            try:
                stored[platform] = sync.sync()
            except FrontOfficeError as e:
                logger.warning(f"Background sync of {platform} failed: {e}")
        return stored

    def start(self) -> None:
        """Run what is due now, and every `TICK` after, on a daemon thread until `stop`."""
        if self._thread is not None or not self._syncs:
            return
        self._thread = threading.Thread(target=self._run, name="platform-sync", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
            self._thread = None

    def _run(self) -> None:
        """A round at once, however soon the app stops, then one each `TICK` until it does."""
        while True:
            try:
                self.run_due()
            except Exception:  # a fault in one round must not end the thread every later round runs on
                logger.exception("Background sync failed unexpectedly")
            if self._stop.wait(TICK.total_seconds()):
                return
