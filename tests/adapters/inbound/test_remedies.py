"""Tests for what can be done about a failure: `adapters/inbound/remedies.py`."""

from urllib.parse import urlparse

import pytest

from thefrontoffice.adapters.inbound import remedies
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import (
    YahooAuthError,
    YahooCaptureMissingError,
    YahooLoginRequiredError,
    YahooSessionExpiredError,
)
from thefrontoffice.domain.errors import (
    AccessNotApprovedError,
    FrontOfficeError,
    LoginRequiredError,
    UnknownCompetitionError,
)

EVERY = [
    *remedies.REMEDIES.values(),
    *remedies.LOGINS.values(),
    *remedies.APPROVALS.values(),
    *remedies.RENEWALS.values(),
]


def test_an_unapproved_application_is_sent_to_yahoos_real_developer_page() -> None:
    """The page once linked a host that does not exist, so the one remedy offered went nowhere."""
    fix = remedies.remedy(YahooAuthError())

    assert fix is not None and urlparse(fix.url).netloc == "sports.yahoo.com"
    assert fix.url in fix.command  # the terminal names the same page


def test_a_link_is_the_only_remedy_that_goes_anywhere() -> None:
    assert all(bool(fix.url) == (fix.action == "link") for fix in EVERY)


def test_a_condition_with_nothing_to_offer_has_no_remedy() -> None:
    assert remedies.remedy(UnknownCompetitionError("cricket")) is None


def test_a_missing_login_offers_the_login_of_the_platform_that_needs_it() -> None:
    fix = remedies.remedy(YahooLoginRequiredError())

    assert fix is not None and (fix.action, fix.platform) == ("authorize", "yahoo")


@pytest.mark.parametrize("error", [YahooCaptureMissingError(), YahooSessionExpiredError()], ids=["sync", "session"])
def test_a_browser_session_condition_sends_you_to_settings_not_the_oauth_login(error: FrontOfficeError) -> None:
    """The sync bookmark and the session cookie both live in Settings; a fresh login fixes neither."""
    fix = remedies.remedy(error)

    assert fix is not None and fix.action == "settings"


def test_a_platform_with_no_login_to_offer_has_no_remedy() -> None:
    """Better no button than one that starts some other platform's handshake."""

    class Elsewhere(LoginRequiredError):
        login = "elsewhere"

    assert remedies.remedy(Elsewhere()) is None


def test_an_unapproved_application_elsewhere_is_not_sent_to_yahoo() -> None:
    """Approval is asked for per platform: Yahoo's developer page fixes nothing for another one."""

    class Elsewhere(AccessNotApprovedError):
        login = "elsewhere"

    assert remedies.remedy(Elsewhere()) is None


def test_every_condition_fixed_in_settings_tells_a_terminal_what_to_do_instead() -> None:
    """A terminal has no Settings page, and the domain's message no longer names one."""
    assert all(fix.command for fix in EVERY if fix.action == "settings")


def test_a_refused_session_is_renewed_from_the_browser_only_where_it_can_be() -> None:
    renewed = remedies.remedy(YahooSessionExpiredError(), renewable={"yahoo"})
    pasted = remedies.remedy(YahooSessionExpiredError())

    assert renewed is not None and (renewed.action, renewed.platform) == ("renew", "yahoo")
    assert renewed.command  # a terminal has its own way to do it
    assert pasted is not None and pasted.action == "settings"


def test_a_session_renewable_elsewhere_is_not_offered_for_this_one() -> None:
    fix = remedies.remedy(YahooSessionExpiredError(), renewable={"elsewhere"})

    assert fix is not None and fix.action == "settings"
