"""Tests for when a waiver claim clears: `domain/models/claims.py`."""

from datetime import date

from thefrontoffice.domain.models import ClaimWindow


def test_a_claim_in_time_for_every_game_says_only_when_it_clears() -> None:
    window = ClaimWindow(player_id="p", clears=date(2026, 11, 25))

    assert (window.label, window.plays_before, window.tone) == ("Clears Wed 25 Nov", False, "neutral")


def test_a_claim_too_late_for_some_games_counts_them_and_warns() -> None:
    one = ClaimWindow(player_id="p", clears=date(2026, 11, 25), missed=1)
    two = ClaimWindow(player_id="p", clears=date(2026, 11, 25), missed=2)

    assert (one.label, one.plays_before, one.tone) == ("Clears Wed 25 Nov · misses 1 game", True, "warning")
    assert two.label == "Clears Wed 25 Nov · misses 2 games"
