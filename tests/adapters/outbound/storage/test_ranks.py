"""Tests for keeping each day's public ranks of a league's players on disk: `storage/ranks.py`."""

from datetime import date
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.perceived import Reported
from thefrontoffice.adapters.outbound.storage.ranks import PREFIX, REPORTS, DiskRankLog


def test_a_days_signals_survive_the_round_trip_by_league_and_a_day_not_kept_is_empty(tmp_path: Path) -> None:
    monday = date(2026, 12, 7)
    DiskRankLog(DiskCache(tmp_path)).keep("466.l.1", monday, {"466.p.1": [6.0, 8.0, 21.0], "466.p.2": [140.0]})

    # A fresh log on the same directory: what a restarted server reads.
    log = DiskRankLog(DiskCache(tmp_path))
    assert log.signals("466.l.1", monday) == {"466.p.1": [6.0, 8.0, 21.0], "466.p.2": [140.0]}
    assert log.signals("466.l.2", monday) == {}
    assert log.signals("466.l.1", date(2026, 12, 8)) == {}


def test_a_day_kept_again_is_replaced(tmp_path: Path) -> None:
    log = DiskRankLog(DiskCache(tmp_path))
    log.keep("466.l.1", date(2026, 12, 7), {"466.p.1": [6.0]})
    log.keep("466.l.1", date(2026, 12, 7), {"466.p.2": [9.0]})

    assert log.signals("466.l.1", date(2026, 12, 7)) == {"466.p.2": [9.0]}


def test_what_no_longer_reads_as_signals_is_left_out(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(f"{PREFIX}466.l.1:2026-12-07", {"466.p.1": [6, "x", 8.5], "466.p.2": "garbled"})
    cache.set(f"{PREFIX}466.l.1:2026-12-08", ["not", "a", "map"])

    log = DiskRankLog(cache)
    assert log.signals("466.l.1", date(2026, 12, 7)) == {"466.p.1": [6.0, 8.5]}
    assert log.signals("466.l.1", date(2026, 12, 8)) == {}


def test_a_days_espn_report_survives_the_round_trip_and_a_garbled_row_is_left_out(tmp_path: Path) -> None:
    monday = date(2026, 12, 7)
    DiskRankLog(DiskCache(tmp_path)).keep_reports(
        "espn:466.l.1",
        monday,
        {"466.p.1": Reported("Out", date(2026, 12, 21), "Knee"), "466.p.2": Reported("Questionable")},
    )
    cache = DiskCache(tmp_path)
    cache.set(f"{REPORTS}espn:466.l.1:2026-12-08", {"466.p.1": "garbled"})

    log = DiskRankLog(cache)
    assert log.reports("espn:466.l.1", monday) == {
        "466.p.1": Reported("Out", date(2026, 12, 21), "Knee"),
        "466.p.2": Reported("Questionable"),
    }
    assert log.reports("espn:466.l.1", date(2026, 12, 8)) == {}
    assert log.reports("espn:466.l.1", date(2026, 12, 9)) == {}
