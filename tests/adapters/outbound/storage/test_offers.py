"""Tests for keeping the trade offers seen waiting on disk: `storage/offers.py`."""

from datetime import date
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.perceived import REFUSED, Offered
from thefrontoffice.adapters.outbound.storage.offers import PREFIX, DiskOfferLog

OFFER = Offered(
    key="466.l.1.pt.3",
    sides=(("466.p.1", "466.p.2"), ("466.p.9",)),
    teams=("466.l.1.t.1", "466.l.1.t.4"),
    day=date(2026, 12, 7),
    status=REFUSED,
)


def test_offers_survive_the_round_trip_by_league_and_a_league_never_seen_has_none(tmp_path: Path) -> None:
    DiskOfferLog(DiskCache(tmp_path)).keep("466.l.1", [OFFER])

    # A fresh log on the same directory: what a restarted server reads.
    log = DiskOfferLog(DiskCache(tmp_path))
    assert log.offers("466.l.1") == [OFFER]
    assert log.offers("466.l.2") == []


def test_what_no_longer_reads_as_an_offer_is_left_out(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(f"{PREFIX}466.l.1", [{"key": "x", "gives": "not a list"}, "garbled"])
    cache.set(f"{PREFIX}466.l.2", {"not": "a list"})

    log = DiskOfferLog(cache)
    assert log.offers("466.l.1") == [] and log.offers("466.l.2") == []
