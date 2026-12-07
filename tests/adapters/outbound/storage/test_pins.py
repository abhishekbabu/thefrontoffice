"""Tests for keeping the pinned leagues on disk: `storage/pins.py`."""

from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.pins import DiskLeaguePinStore
from thefrontoffice.domain.models import PinnedLeague

GM3 = PinnedLeague(key="nba-yahoo", league_id="466.l.1")


def test_pins_survive_the_round_trip_through_the_file(tmp_path: Path) -> None:
    DiskLeaguePinStore(DiskCache(tmp_path)).save([GM3])

    # A fresh store on the same directory: what a restarted server reads.
    assert DiskLeaguePinStore(DiskCache(tmp_path)).pinned() == [GM3]


def test_nothing_pinned_is_no_pins(tmp_path: Path) -> None:
    assert DiskLeaguePinStore(DiskCache(tmp_path)).pinned() == []
