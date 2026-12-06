"""Each platform the server can read unattended, brought up to date in the background while the app is open.

The server runs every platform's sync once it starts and again whenever one is
due, on a thread of its own, so a page opened later finds its reads fresh rather
than serving a stale copy while it refreshes. Which platforms, and how often, is
theirs to say (`PlatformSync`): this knows none of them.

A person can also ask for one now ("Sync now"), of one league or every one: it
runs on a thread of its own and is watched through `run`, never waited on inside
a request. One platform syncs once at a time, whoever asked.
"""

import logging
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.errors import FrontOfficeError, NotFoundError
from thefrontoffice.domain.ports import PlatformSync

logger = logging.getLogger(__name__)

TICK = timedelta(minutes=1)
"""How often the thread looks for a sync that has come due: the finest interval a platform can usefully name."""


class SyncRun(BaseModel):
    """A sync a person asked for: under way, finished, or failed. `idle` before the first."""

    status: Literal["idle", "running", "done", "failed"]
    league: str = Field(default="", description="The league it brings up to date; empty for every one.")
    stored: int = Field(default=0, description="How many reads it stored, once done.")
    started_at: datetime | None = None
    finished_at: datetime | None = None
    detail: str = Field(default="", description="Why it failed, in words; empty otherwise.")


def _thread(work: Callable[[], None]) -> None:
    threading.Thread(target=work, name="platform-sync-now", daemon=True).start()


class Syncing:
    """Runs each platform's sync when due: at once on start, then every `PlatformSync.every`; and on request."""

    def __init__(
        self,
        syncs: Mapping[str, Callable[[], PlatformSync | None]],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        spawn: Callable[[Callable[[], None]], None] = _thread,
    ) -> None:
        """
        Args:
            syncs: each platform's sync, built as its settings stand when asked; None where it is not to sync now.
            clock: the time now, aware UTC.
            spawn: runs a requested sync off the request's thread; a test runs it in place.
        """
        self._syncs = syncs
        self._clock = clock
        self._spawn = spawn
        self._last: dict[str, datetime] = {}
        self._busy: dict[str, threading.Lock] = {platform: threading.Lock() for platform in syncs}
        self._runs: dict[str, SyncRun] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def _sync(self, platform: str) -> PlatformSync | None:
        build = self._syncs.get(platform)
        return build() if build is not None else None

    def offers(self, platform: str) -> bool:
        """Whether `platform` can be synced now, on request: it has a sync, and its settings have it on."""
        return self._sync(platform) is not None

    def run_due(self) -> dict[str, int]:
        """Sync each platform whose last sync is older than it asks, or that has not synced in this process; how
        many reads each stored. A sync that fails is logged and tried again when next due, never raised: the pages
        say how stale they are on their own. A platform already syncing on request is left to it."""
        now = self._clock()
        stored: dict[str, int] = {}
        for platform in self._syncs:
            sync = self._sync(platform)
            last = self._last.get(platform)
            if sync is None or (last is not None and now - last < sync.every):
                continue
            if not self._busy[platform].acquire(blocking=False):
                continue
            try:
                self._last[platform] = now
                stored[platform] = sync.sync()
            except FrontOfficeError as e:
                logger.warning(f"Background sync of {platform} failed: {e}")
            finally:
                self._busy[platform].release()
        return stored

    def request(self, platform: str, league: str = "") -> SyncRun:
        """Start syncing `platform` now, `league` alone or every league where empty, and return at once; the run
        already under way where there is one.

        Raises:
            NotFoundError: `platform` has no sync, or its settings have it off.
        """
        sync = self._sync(platform)
        if sync is None:
            raise NotFoundError(f"a sync for {platform!r}")
        if not self._busy[platform].acquire(blocking=False):
            return self.run(platform)
        started = self._clock()
        self._runs[platform] = SyncRun(status="running", league=league, started_at=started)

        def work() -> None:
            try:
                stored = sync.sync([league] if league else [])
            except FrontOfficeError as e:
                logger.warning(f"Requested sync of {platform} failed: {e}")
                self._runs[platform] = self._finished(platform, "failed", detail=str(e))
            except Exception as e:  # a fault on this thread would otherwise leave the run reading as running
                logger.exception(f"Requested sync of {platform} failed unexpectedly")
                self._runs[platform] = self._finished(platform, "failed", detail=f"Sync failed: {e}")
            else:
                self._last[platform] = started
                self._runs[platform] = self._finished(platform, "done", stored=stored)
            finally:
                self._busy[platform].release()

        self._spawn(work)
        return self.run(platform)

    def _finished(self, platform: str, status: Literal["done", "failed"], stored: int = 0, detail: str = "") -> SyncRun:
        return self._runs[platform].model_copy(
            update={"status": status, "stored": stored, "detail": detail, "finished_at": self._clock()}
        )

    def run(self, platform: str) -> SyncRun:
        """The last sync asked of `platform`: `idle` before any.

        Raises:
            NotFoundError: `platform` has no sync.
        """
        if platform not in self._syncs:
            raise NotFoundError(f"a sync for {platform!r}")
        return self._runs.get(platform, SyncRun(status="idle"))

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
