"""Tests for keeping the calls on offers on disk: `storage/verdicts.py`."""

from datetime import UTC, datetime
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.verdicts import DiskVerdictStore
from thefrontoffice.domain.models import KeptVerdict

SCOPE = "verdicts:nba-yahoo:L1"

CALL = KeptVerdict(
    team_id="t.2",
    giving_ids=["m3"],
    receiving_ids=["b1"],
    call="decline",
    playoffs_change=-0.03,
    total=-0.7,
    measure="categories",
    at=datetime(2026, 11, 20, 18, tzinfo=UTC),
)


def test_calls_survive_the_round_trip_through_the_file(tmp_path: Path) -> None:
    DiskVerdictStore(DiskCache(tmp_path)).save(SCOPE, [CALL])

    # A fresh store on the same directory: what a restarted server reads.
    assert DiskVerdictStore(DiskCache(tmp_path)).verdicts(SCOPE) == [CALL]


def test_a_league_with_no_call_kept_has_none(tmp_path: Path) -> None:
    assert DiskVerdictStore(DiskCache(tmp_path)).verdicts(SCOPE) == []


def test_what_no_longer_reads_as_calls_is_none(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(SCOPE, [{"team_id": "t.2"}])

    assert DiskVerdictStore(cache).verdicts(SCOPE) == []
