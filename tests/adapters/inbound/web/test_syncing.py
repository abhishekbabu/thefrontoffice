"""Tests for the background sync: which platform's sync runs when, and that a failure never stops the next."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from support.wiring import FakeSync

from thefrontoffice.adapters.inbound.web.syncing import Syncing
from thefrontoffice.domain.errors import NotFoundError, SessionExpiredError
from thefrontoffice.domain.ports import PlatformSync

START = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class Later:
    """Holds each requested sync until `finish`, as a thread would run it while the request returns."""

    def __init__(self) -> None:
        self.waiting: list[Callable[[], None]] = []

    def __call__(self, work: Callable[[], None]) -> None:
        self.waiting.append(work)

    def finish(self) -> None:
        while self.waiting:
            self.waiting.pop(0)()


def _syncing(**syncs: PlatformSync | None) -> tuple[Syncing, Clock]:
    syncing, clock, _ = _requested(**syncs)
    return syncing, clock


def _requested(**syncs: PlatformSync | None) -> tuple[Syncing, Clock, Later]:
    clock, later = Clock(), Later()
    built: dict[str, Callable[[], PlatformSync | None]] = {name: (lambda s=s: s) for name, s in syncs.items()}
    return Syncing(built, clock=clock, spawn=later), clock, later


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


def test_a_sync_asked_for_runs_off_the_request_for_the_league_named_and_says_when_it_is_done() -> None:
    sync = FakeSync(stored=3)
    syncing, clock, later = _requested(yahoo=sync)

    asked = syncing.request("yahoo", "900")
    clock.now += timedelta(seconds=5)
    later.finish()
    done = syncing.run("yahoo")

    assert (asked.status, asked.league, asked.started_at) == ("running", "900", START)
    assert (done.status, done.stored, done.finished_at) == ("done", 3, START + timedelta(seconds=5))
    assert sync.leagues == [("900",)]


def test_a_sync_asked_for_every_league_names_none() -> None:
    sync = FakeSync()
    syncing, _, later = _requested(yahoo=sync)

    syncing.request("yahoo")
    later.finish()

    assert sync.leagues == [()]


def test_a_second_ask_while_one_runs_is_answered_with_it_and_the_timer_waits_for_it() -> None:
    sync = FakeSync()
    syncing, _, later = _requested(yahoo=sync)

    first = syncing.request("yahoo", "900")
    again = syncing.request("yahoo")
    due = syncing.run_due()
    later.finish()

    assert again == first
    assert due == {}
    assert sync.runs == 1


def test_a_failed_sync_asked_for_says_why_and_frees_the_platform() -> None:
    syncing, _, later = _requested(yahoo=FakeSync(error=SessionExpiredError("Yahoo")))

    syncing.request("yahoo")
    later.finish()
    failed = syncing.run("yahoo")

    assert (failed.status, bool(failed.detail)) == ("failed", True)
    assert syncing.request("yahoo").status == "running"


def test_a_fault_in_a_sync_asked_for_reads_as_failed_rather_than_running_for_ever() -> None:
    syncing, _, later = _requested(yahoo=FakeSync(error=RuntimeError("boom")))

    syncing.request("yahoo")
    later.finish()

    assert syncing.run("yahoo").status == "failed"


def test_a_sync_is_offered_only_where_the_platform_has_one_set_on() -> None:
    syncing, _, _ = _requested(yahoo=FakeSync(), sleeper=None)

    assert (syncing.offers("yahoo"), syncing.offers("sleeper"), syncing.offers("fpl")) == (True, False, False)
    assert syncing.run("yahoo").status == "idle"
    with pytest.raises(NotFoundError):
        syncing.request("sleeper")
    with pytest.raises(NotFoundError):
        syncing.run("fpl")


def test_the_timer_counts_a_sync_asked_for_as_its_last() -> None:
    sync = FakeSync()
    syncing, clock, later = _requested(yahoo=sync)

    syncing.request("yahoo")
    later.finish()
    clock.now += timedelta(minutes=10)

    assert syncing.run_due() == {}
