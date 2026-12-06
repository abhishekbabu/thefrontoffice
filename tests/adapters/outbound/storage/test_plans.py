"""Tests for keeping planned moves on disk: `storage/plans.py`."""

from datetime import date
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.plans import DiskPlanStore
from thefrontoffice.domain.models import PlannedMove


def test_moves_survive_the_round_trip_through_the_file(tmp_path: Path) -> None:
    move = PlannedMove(move_id="a", day=date(2026, 12, 12), drop_id="reaves", returning="Dennis Schröder")
    DiskPlanStore(DiskCache(tmp_path)).save("plans:nba-yahoo:L1", [move])

    # A fresh store on the same directory: what a restarted server reads.
    assert DiskPlanStore(DiskCache(tmp_path)).moves("plans:nba-yahoo:L1") == [move]


def test_a_league_with_nothing_planned_has_no_moves(tmp_path: Path) -> None:
    assert DiskPlanStore(DiskCache(tmp_path)).moves("plans:nba-yahoo:L9") == []


def test_whether_a_move_is_void_is_never_kept(tmp_path: Path) -> None:
    move = PlannedMove(
        move_id="a", day=date(2026, 12, 12), drop_id="reaves", void="Reaves is no longer on your roster."
    )
    DiskPlanStore(DiskCache(tmp_path)).save("plans:nba-yahoo:L1", [move])

    assert DiskPlanStore(DiskCache(tmp_path)).moves("plans:nba-yahoo:L1")[0].void == ""
