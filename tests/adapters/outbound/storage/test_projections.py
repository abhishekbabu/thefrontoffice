"""Tests for keeping pre-game projections on disk: `storage/projections.py`."""

from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.nba.pregame import Kept
from thefrontoffice.adapters.outbound.storage.projections import FPL_PREFIX, DiskGameProjectionLog, DiskProjectionLog


def test_a_weeks_projections_survive_the_round_trip_and_a_week_not_kept_is_none(tmp_path: Path) -> None:
    DiskProjectionLog(DiskCache(tmp_path)).keep("2026", 12, {"12518": 10.4})

    # A fresh log on the same directory: what a restarted server reads.
    log = DiskProjectionLog(DiskCache(tmp_path))
    assert log.week("2026", 12) == {"12518": 10.4}
    assert log.week("2026", 11) is None
    assert log.week("2025", 12) is None


def test_each_competitions_projections_are_kept_apart(tmp_path: Path) -> None:
    DiskProjectionLog(DiskCache(tmp_path)).keep("2026", 12, {"12518": 10.4})
    DiskProjectionLog(DiskCache(tmp_path), FPL_PREFIX).keep("2026", 12, {"8": 5.1})

    assert DiskProjectionLog(DiskCache(tmp_path), FPL_PREFIX).week("2026", 12) == {"8": 5.1}


def test_a_days_projected_lines_survive_the_round_trip_their_reading_in_utc(tmp_path: Path) -> None:
    day = date(2026, 12, 6)
    read = datetime(2026, 12, 5, 12, tzinfo=timezone(timedelta(hours=-8)))
    DiskGameProjectionLog(DiskCache(tmp_path)).keep(day, {"4866": Kept({"pts": 21.5, "reb": 6.0}, read)})

    log = DiskGameProjectionLog(DiskCache(tmp_path))
    [(pid, kept)] = log.day(day).items()
    assert (pid, kept.stats, kept.kept_at) == ("4866", {"pts": 21.5, "reb": 6.0}, read)
    assert kept.kept_at.tzinfo == UTC
    assert log.day(date(2026, 12, 7)) == {}
