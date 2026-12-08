"""Tests for reading how managers saw players on a past day: `competitions/perceived.py`."""

from datetime import date, timedelta

from support.stores import FakeRankLog

from thefrontoffice.adapters.outbound.competitions.perceived import FORGETFUL, LOOKBACK, kept_on, ranked_against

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
