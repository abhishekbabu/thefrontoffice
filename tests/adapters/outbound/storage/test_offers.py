"""Tests for keeping the trade offers seen waiting on disk: `storage/offers.py`."""

from datetime import date
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.competitions.perceived import Offered
from thefrontoffice.adapters.outbound.storage.offers import PREFIX, DiskOfferLog

OFFER = Offered(
    key="466.l.1.pt.3",
    sides=(("466.p.1", "466.p.2"), ("466.p.9",)),
    teams=("466.l.1.t.1", "466.l.1.t.4"),
    day=date(2026, 12, 7),
    status="countered",
    last_seen=date(2026, 12, 8),
    stage="proposed",
)


def test_offers_survive_the_round_trip_by_league_and_a_league_never_seen_has_none(tmp_path: Path) -> None:
    DiskOfferLog(DiskCache(tmp_path)).keep("466.l.1", [OFFER, Offered("x", ((), ()), ("a", "b"), date(2026, 12, 1))])

    # A fresh log on the same directory: what a restarted server reads.
    log = DiskOfferLog(DiskCache(tmp_path))
    assert log.offers("466.l.1") == [OFFER, Offered("x", ((), ()), ("a", "b"), date(2026, 12, 1))]
    assert log.offers("466.l.2") == []


def test_an_offer_kept_as_refused_before_its_kind_was_told_reads_as_unknown(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    entry = {"key": "k", "gives": ["a"], "asks": ["b"], "teams": ["t1", "t2"], "day": "2026-12-07", "status": "refused"}
    cache.set(f"{PREFIX}466.l.1", [entry])

    [offer] = DiskOfferLog(cache).offers("466.l.1")

    assert offer.refusal == "unknown" and offer.last_seen is None and offer.stage == ""


def test_what_no_longer_reads_as_an_offer_is_left_out(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(f"{PREFIX}466.l.1", [{"key": "x", "gives": "not a list"}, "garbled"])
    cache.set(f"{PREFIX}466.l.2", {"not": "a list"})

    log = DiskOfferLog(cache)
    assert log.offers("466.l.1") == [] and log.offers("466.l.2") == []
