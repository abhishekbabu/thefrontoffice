"""Tests for reading how managers saw players on a past day: `competitions/perceived.py`."""

from datetime import date, timedelta

from support.stores import FakeOfferLog, FakeRankLog

from thefrontoffice.adapters.outbound.competitions.perceived import (
    FORGETFUL,
    LOOKBACK,
    PENDING,
    REFUSED,
    TAKEN,
    UNRECORDED,
    Offered,
    kept_on,
    ranked_against,
    settle,
)

MONDAY = date(2026, 12, 7)


def test_a_trades_day_reads_the_ranks_kept_that_day_or_the_latest_within_the_lookback() -> None:
    log = FakeRankLog({("466.l.1", MONDAY): {"466.p.1": [6.0]}})

    assert kept_on(log, "466.l.1", MONDAY) == {"466.p.1": [6.0]}
    assert kept_on(log, "466.l.1", MONDAY + LOOKBACK) == {"466.p.1": [6.0]}
    assert kept_on(log, "466.l.1", MONDAY + LOOKBACK + timedelta(days=1)) == {}
    assert kept_on(log, "466.l.1", MONDAY - timedelta(days=1)) == {}
    assert kept_on(log, "466.l.2", MONDAY) == {}


def test_a_value_is_placed_one_above_every_value_in_the_pool_beating_it() -> None:
    assert ranked_against(10.0, [12.0, 11.0, 9.0, 10.0]) == 3.0
    assert ranked_against(10.0, []) == 1.0


def test_a_forgetful_log_keeps_nothing() -> None:
    FORGETFUL.keep("466.l.1", MONDAY, {"466.p.1": [6.0]})

    assert FORGETFUL.signals("466.l.1", MONDAY) == {}


# ── offers turned down ───────────────────────────────────────────────────


def _offer(key: str, gives: str = "a", asks: str = "b", status: str = PENDING) -> Offered:
    return Offered(key=key, sides=((gives,), (asks,)), teams=("t.1", "t.2"), day=MONDAY, status=status)


def test_an_offer_seen_waiting_is_kept_and_none_is_turned_down_yet() -> None:
    log = FakeOfferLog()

    assert settle(log, "466.l.1", [_offer("o1")], []) == []
    assert log.offers("466.l.1") == [_offer("o1")]


def test_an_offer_gone_without_a_trade_moving_its_players_is_turned_down_and_one_gone_through_is_taken() -> None:
    log = FakeOfferLog({"466.l.1": [_offer("o1"), _offer("o2", gives="c", asks="d")]})

    refused = settle(log, "466.l.1", [], [(("d",), ("c",))])

    assert refused == [_offer("o1", status=REFUSED)]
    assert [offer.status for offer in log.offers("466.l.1")] == [REFUSED, TAKEN]


def test_an_offer_still_waiting_stays_waiting_and_nothing_unchanged_is_written_again() -> None:
    log = FakeOfferLog({"466.l.1": [_offer("o1"), _offer("o2", status=REFUSED)]})

    assert settle(log, "466.l.1", [_offer("o1")], []) == [_offer("o2", status=REFUSED)]
    assert log.writes == 0


def test_a_log_keeping_nothing_turns_nothing_down() -> None:
    assert settle(UNRECORDED, "466.l.1", [_offer("o1")], []) == []
    assert settle(UNRECORDED, "466.l.1", [], []) == []
