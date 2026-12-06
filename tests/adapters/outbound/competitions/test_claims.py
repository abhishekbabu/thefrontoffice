"""Tests for when a waiver claim clears: `adapters/outbound/competitions/claims.py`."""

from datetime import date

from thefrontoffice.adapters.outbound.competitions import claims


def test_a_claim_misses_his_games_from_today_up_to_the_day_before_it_clears() -> None:
    nights = [date(2026, 11, 22), date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 24)]

    window = claims.window("p", date(2026, 11, 25), nights, today=date(2026, 11, 23))

    assert window.missed == 2
