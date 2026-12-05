"""Tests for a live-read competition's freshness."""

from datetime import UTC, datetime

from thefrontoffice.adapters.outbound.competitions.freshness import live


def test_a_platform_asked_as_each_page_needs_it_is_current_now_with_nothing_stale() -> None:
    before = datetime.now(UTC)

    fresh = live()

    assert (fresh.session, fresh.stale, fresh.synced_at) == ("live", 0, None)
    assert fresh.as_of is not None and fresh.as_of >= before and fresh.as_of.tzinfo is not None
