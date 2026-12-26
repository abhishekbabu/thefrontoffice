"""Tests for renewing Yahoo's session cookie from the browser: what is saved, what comes back, and what never does."""

import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest
from support.logs import capture_logs
from support.settings import isolated_settings

from thefrontoffice.adapters.outbound import platforms
from thefrontoffice.adapters.outbound.platforms.ardia.errors import ArdiaUnavailableError
from thefrontoffice.adapters.outbound.platforms.cookies import BrowserCookie
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooSessionExpiredError
from thefrontoffice.adapters.outbound.platforms.yahoo.renewal import YahooSessionRenewal
from thefrontoffice.config.env_file import EnvFile

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)
SECRET = "s3cret-value"


def cookie(name: str, domain: str = ".yahoo.com") -> BrowserCookie:
    return BrowserCookie.model_validate({"name": name, "value": SECRET, "domain": domain, "session": True})


class FakeBrowser:
    def __init__(self, *cookies: BrowserCookie, error: Exception | None = None) -> None:
        self._cookies = list(cookies)
        self._error = error
        self.asked: list[str] = []

    def cookies(self, url: str) -> list[BrowserCookie]:
        self.asked.append(url)
        if self._error is not None:
            raise self._error
        return self._cookies


def renewal(tmp_path: Path, browser: FakeBrowser, current: str | None = None) -> tuple[YahooSessionRenewal, EnvFile]:
    env = EnvFile(tmp_path / ".env", settings=isolated_settings(tmp_path, yahoo_session_cookie=current))
    return YahooSessionRenewal(
        browser, env=env, current=lambda: env.settings.yahoo_session_cookie, clock=lambda: NOW
    ), env


def test_saves_the_yahoo_cookies_and_reads_by_session_from_then_on(tmp_path: Path) -> None:
    renew, env = renewal(tmp_path, FakeBrowser(cookie("A"), cookie("B"), cookie("L", domain="login.yahoo.com")))

    renewed = renew.renew()

    assert (renewed.cookies, renewed.changed) == (2, True)
    assert env.read_values() == {"YAHOO_SESSION_COOKIE": f"A={SECRET}; B={SECRET}", "YAHOO_SOURCE": "session"}
    assert env.settings.yahoo_session_cookie == f"A={SECRET}; B={SECRET}"
    assert env.settings.yahoo_source == "session"


def test_asks_the_browser_only_for_what_the_session_reader_would_send(tmp_path: Path) -> None:
    browser = FakeBrowser(cookie("A"))
    renew, _ = renewal(tmp_path, browser)

    renew.renew()

    assert browser.asked == [paths.FRONTEND]


def test_the_same_cookies_again_are_unchanged(tmp_path: Path) -> None:
    renew, _ = renewal(tmp_path, FakeBrowser(cookie("A")), current=f"A={SECRET}")

    assert not renew.renew().changed


def test_a_browser_signed_out_of_yahoo_saves_nothing(tmp_path: Path) -> None:
    renew, env = renewal(tmp_path, FakeBrowser(cookie("L", domain="login.yahoo.com")))

    with pytest.raises(YahooSessionExpiredError):
        renew.renew()

    assert env.read_values() == {}


def test_a_browser_that_cannot_be_read_saves_nothing(tmp_path: Path) -> None:
    renew, env = renewal(tmp_path, FakeBrowser(error=ArdiaUnavailableError("Ardia isn't running.")))

    with pytest.raises(ArdiaUnavailableError):
        renew.renew()

    assert env.read_values() == {}


def test_no_value_is_returned_or_logged(tmp_path: Path) -> None:
    renew, _ = renewal(tmp_path, FakeBrowser(cookie("A")))

    with capture_logs(platforms.__name__, logging.DEBUG) as logs:
        renewed = renew.renew()

    assert SECRET not in renewed.model_dump_json()
    assert SECRET not in logs.text
