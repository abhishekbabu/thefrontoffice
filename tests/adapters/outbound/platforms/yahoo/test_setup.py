"""Tests for how each way of reading Yahoo is set up: what is wrong, what fixes it, and which is unfinished."""

from datetime import UTC, datetime

import pytest

from thefrontoffice.adapters.outbound.platforms.yahoo.setup import API_HOST, methods
from thefrontoffice.domain.models import SessionStatus, SyncMethod

NOW = datetime(2026, 1, 5, tzinfo=UTC)


def _way(
    way: str,
    *,
    mode: str = "",
    session: SessionStatus | None = None,
    synced_at: datetime | None = None,
    renews: bool = False,
) -> SyncMethod:
    """The description of `way`, read in `mode` (`way` itself unless said)."""
    found = methods(mode=mode or way, session=session, synced_at=synced_at, renews=renews)
    return next(method for method in found if method.mode == way)


def test_every_way_the_setting_offers_is_described_once() -> None:
    found = methods(mode="oauth", session=None, synced_at=None, renews=False)
    assert [method.mode for method in found] == ["oauth", "session", "browser"]


def test_the_session_cookie_steps_name_the_host_whose_requests_carry_it() -> None:
    assert any(f"`{API_HOST}`" in step for step in _way("session").steps)


@pytest.mark.parametrize(
    ("status", "unfinished"),
    [
        (None, True),
        (SessionStatus(), True),
        (SessionStatus(expired=True), True),
        (SessionStatus(fetched_at=NOW), False),
    ],
)
def test_the_session_cookie_is_unfinished_until_a_read_with_it_went_through(
    status: SessionStatus | None, unfinished: bool
) -> None:
    assert _way("session", session=status).unfinished is unfinished


def test_a_refused_cookie_is_said_first_and_the_browser_offered_only_where_it_can_renew() -> None:
    expired = SessionStatus(expired=True)
    by_hand = _way("session", session=expired)
    renewing = _way("session", session=expired, renews=True)

    assert by_hand.problem and renewing.problem
    assert (by_hand.renew, by_hand.lead) == ("", "")
    assert renewing.renew and renewing.lead
    assert _way("session").problem == ""


def test_a_way_not_in_use_is_never_unfinished() -> None:
    assert _way("browser", mode="session").unfinished is False
    assert _way("session", mode="browser").unfinished is False


def test_the_bookmark_is_unfinished_until_a_sync_stored_anything() -> None:
    assert _way("browser").unfinished
    assert not _way("browser", synced_at=NOW).unfinished
    assert _way("browser").bookmark
