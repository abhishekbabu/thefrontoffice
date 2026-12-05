"""Tests for the background sync: which platform's sync runs when, and that a failure never stops the next."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from support.wiring import FakeSync

from thefrontoffice.adapters.inbound.web.syncing import Syncing
from thefrontoffice.domain.errors import SessionExpiredError
from thefrontoffice.domain.ports import PlatformSync

START = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


def _syncing(**syncs: PlatformSync | None) -> tuple[Syncing, Clock]:
    clock = Clock()
    built: dict[str, Callable[[], PlatformSync | None]] = {name: (lambda s=s: s) for name, s in syncs.items()}
    return Syncing(built, clock=clock), clock


def test_every_platform_syncs_at_once_and_again_only_once_it_is_due() -> None:
    sync = FakeSync()
    syncing, clock = _syncing(yahoo=sync)

    first = syncing.run_due()
    clock.now += timedelta(minutes=29)
    early = syncing.run_due()
    clock.now += timedelta(minutes=2)
    due = syncing.run_due()

    assert (first, early, due) == ({"yahoo": 4}, {}, {"yahoo": 4})
    assert sync.runs == 2


def test_a_platform_not_to_sync_now_is_skipped() -> None:
    syncing, _ = _syncing(yahoo=None)

    assert syncing.run_due() == {}


def test_a_failed_sync_is_tried_again_when_next_due_rather_than_raised() -> None:
    sync = FakeSync(error=SessionExpiredError("Yahoo"))
    syncing, clock = _syncing(yahoo=sync)

    syncing.run_due()
    clock.now += timedelta(minutes=31)
    syncing.run_due()

    assert sync.runs == 2


def test_a_started_thread_runs_what_is_due_and_stops() -> None:
    sync = FakeSync()
    syncing, _ = _syncing(yahoo=sync)

    syncing.start()
    syncing.stop()

    assert sync.runs == 1


def test_nothing_to_sync_starts_no_thread() -> None:
    syncing = Syncing({})

    syncing.start()
    syncing.stop()

    assert syncing.run_due() == {}
