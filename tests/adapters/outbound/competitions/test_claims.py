"""Tests for when a waiver claim clears: `adapters/outbound/competitions/claims.py`."""

from datetime import UTC, date, datetime, timedelta

from thefrontoffice.adapters.outbound.competitions import claims


def test_a_claim_misses_his_games_from_today_up_to_the_day_before_it_clears() -> None:
    nights = [date(2026, 11, 22), date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 24)]

    window = claims.window("p", date(2026, 11, 25), nights, today=date(2026, 11, 23))

    assert window.missed == 2


def test_the_next_run_is_the_first_after_now_at_the_leagues_cadence() -> None:
    last = datetime(2026, 11, 18, 10, tzinfo=UTC)

    assert claims.next_run(last, timedelta(days=7), now=datetime(2026, 11, 26, tzinfo=UTC)) == datetime(
        2026, 12, 2, 10, tzinfo=UTC
    )
    assert claims.next_run(last, timedelta(days=7), now=datetime(2026, 11, 19, tzinfo=UTC)) == datetime(
        2026, 11, 25, 10, tzinfo=UTC
    )
