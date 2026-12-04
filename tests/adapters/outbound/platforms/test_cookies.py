"""Tests for choosing a browser's cookies: the ones a request to one host and path would carry, and only those."""

from datetime import UTC, datetime

import pytest

from thefrontoffice.adapters.outbound.platforms.cookies import BrowserCookie, cookie_header, sent_to

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)
SECRET = "s3cret-value"
HOST, PATH = "pub-api-ro.fantasysports.yahoo.com", "/fantasy/v2/"


def cookie(name: str = "T", domain: str = ".yahoo.com", path: str = "/", **extra: object) -> BrowserCookie:
    given: dict[str, object] = {"name": name, "value": SECRET, "domain": domain, "path": path}
    return BrowserCookie.model_validate(given | {"expires": -1, "session": True} | extra)


@pytest.mark.parametrize(
    ("domain", "path", "sent"),
    [
        (".yahoo.com", "/", True),
        (".fantasysports.yahoo.com", "/", True),
        (".pub-api-ro.fantasysports.yahoo.com", "/", True),
        ("pub-api-ro.fantasysports.yahoo.com", "/", True),
        (".YAHOO.com", "/", True),
        ("basketball.fantasysports.yahoo.com", "/", False),
        ("login.yahoo.com", "/", False),
        (".sports.yahoo.com", "/", False),
        (".notyahoo.com", "/", False),
        (".yahoo.com", "/fantasy", True),
        (".yahoo.com", "/fantasy/v2/", True),
        (".yahoo.com", "/fantasysports", False),
        (".yahoo.com", "/login", False),
    ],
)
def test_keeps_what_a_request_to_the_host_and_path_would_send(domain: str, path: str, sent: bool) -> None:
    assert sent_to(cookie(domain=domain, path=path), host=HOST, path=PATH, now=NOW) is sent


@pytest.mark.parametrize(
    ("expires", "session", "sent"),
    [
        (NOW.timestamp() + 60, False, True),
        (NOW.timestamp() - 60, False, False),
        (-1, False, True),
        (0, True, True),
    ],
)
def test_drops_an_expired_cookie_and_keeps_a_session_one(expires: float, session: bool, sent: bool) -> None:
    assert sent_to(cookie(expires=expires, session=session), host=HOST, path=PATH, now=NOW) is sent


def test_the_header_joins_the_kept_cookies_longest_path_first() -> None:
    cookies = [cookie("A", path="/"), cookie("B", path="/fantasy"), cookie("C", domain="login.yahoo.com")]

    assert cookie_header(cookies, host=HOST, path=PATH, now=NOW) == (f"B={SECRET}; A={SECRET}", 2)


def test_none_sent_is_an_empty_header() -> None:
    assert cookie_header([cookie(domain="login.yahoo.com")], host=HOST, path=PATH, now=NOW) == ("", 0)


def test_a_cookie_value_never_shows_in_its_repr_or_a_validation_error() -> None:
    assert SECRET not in repr(cookie())
    with pytest.raises(ValueError) as raised:
        BrowserCookie.model_validate({"name": "T", "value": SECRET})
    assert SECRET not in str(raised.value)
