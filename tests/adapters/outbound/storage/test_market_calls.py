"""Tests for keeping the calls on players' prices on disk: `storage/market_calls.py`."""

from datetime import UTC, datetime
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.market_calls import DiskMarketCallStore
from thefrontoffice.domain.models import KeptMarketCall

SCOPE = "market:nba-yahoo:L1"

CALL = KeptMarketCall(
    player_id="k", player="Kyrie", call="sell_high", then=30.0, measure="value", at=datetime(2026, 11, 2, tzinfo=UTC)
)


def test_calls_survive_the_round_trip_through_the_file(tmp_path: Path) -> None:
    DiskMarketCallStore(DiskCache(tmp_path)).save(SCOPE, [CALL])

    assert DiskMarketCallStore(DiskCache(tmp_path)).calls(SCOPE) == [CALL]


def test_what_no_longer_reads_as_calls_is_none(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(SCOPE, [{"player_id": "k"}])

    assert DiskMarketCallStore(cache).calls(SCOPE) == []
