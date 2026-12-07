"""Tests for keeping each week's reserve slots on disk: `storage/reserves.py`."""

from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.reserves import DiskReserveLog


def test_a_weeks_slots_survive_the_round_trip_and_a_week_not_kept_is_none(tmp_path: Path) -> None:
    DiskReserveLog(DiskCache(tmp_path)).keep("L1", 5, {"4881": True, "9493": False})

    # A fresh log on the same directory: what a restarted server reads.
    log = DiskReserveLog(DiskCache(tmp_path))
    assert log.week("L1", 5) == {"4881": True, "9493": False}
    assert log.week("L1", 6) is None
    assert log.week("L2", 5) is None
