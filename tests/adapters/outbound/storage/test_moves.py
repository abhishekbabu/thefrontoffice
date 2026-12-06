"""Tests for keeping the logged moves on disk: `storage/moves.py`."""

from datetime import UTC, datetime
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.moves import DiskMoveStore
from thefrontoffice.domain.models import LoggedMove, MovedPlayer


def test_moves_survive_the_round_trip_through_the_file(tmp_path: Path) -> None:
    moves = [
        LoggedMove(
            key="swap:b:a",
            kind="lineup",
            title="Start B over A",
            reason="+4",
            into=[MovedPlayer(player_id="b", name="B")],
            out=[MovedPlayer(player_id="a", name="A")],
            suggested_at=datetime(2026, 12, 6, tzinfo=UTC),
            made_at=datetime(2026, 12, 7, tzinfo=UTC),
            week=13,
        )
    ]
    DiskMoveStore(DiskCache(tmp_path)).save("moves:nfl-sleeper:L1", moves)

    # A fresh store on the same directory: what a restarted server reads.
    assert DiskMoveStore(DiskCache(tmp_path)).moves("moves:nfl-sleeper:L1") == moves


def test_a_league_with_no_moves_has_none(tmp_path: Path) -> None:
    assert DiskMoveStore(DiskCache(tmp_path)).moves("moves:nfl-sleeper:L9") == []
