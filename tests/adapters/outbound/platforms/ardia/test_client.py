"""Tests for reading the browser's cookies through Ardia's command line.

The command is a Python one-liner standing in for `ardia`: it prints what Ardia
would and exits as Ardia would, so the real subprocess path runs and nothing
reaches a browser.
"""

import json
import logging
import sys

import pytest
from support.logs import capture_logs

from thefrontoffice.adapters.outbound.platforms import ardia
from thefrontoffice.adapters.outbound.platforms.ardia.client import ArdiaClient, cookies_args
from thefrontoffice.adapters.outbound.platforms.ardia.errors import ArdiaError, ArdiaUnavailableError

SECRET = "s3cret-value"
URL = "https://pub-api-ro.fantasysports.yahoo.com/fantasy/v2/"


def cookie(name: str) -> dict[str, object]:
    return {"name": name, "value": SECRET, "domain": ".yahoo.com", "path": "/", "expires": -1, "session": True}


def reply(*cookies: dict[str, object]) -> str:
    return json.dumps({"success": True, "data": {"value": {"cookies": list(cookies)}, "logs": []}, "error": None})


def ardia_printing(out: str, status: int = 0) -> ArdiaClient:
    """A client whose `ardia` prints `out` and exits `status`, after checking it was asked for URL's cookies."""
    script = (
        f"import sys; assert sys.argv[1:] == {list(cookies_args(URL))!r}, sys.argv; "
        f"sys.stdout.write({out!r}); sys.exit({status})"
    )
    return ArdiaClient((sys.executable, "-c", script))


def test_reads_the_cookie_list_before_a_trailing_note() -> None:
    client = ardia_printing(reply(cookie("A"), cookie("B")) + "\n→ This session's DevTools connection was reopened\n")

    assert [c.name for c in client.cookies(URL)] == ["A", "B"]


def test_ardia_not_running_is_unavailable() -> None:
    with pytest.raises(ArdiaUnavailableError):
        ardia_printing("", status=2).cookies(URL)


def test_ardia_not_installed_is_unavailable() -> None:
    with pytest.raises(ArdiaUnavailableError):
        ArdiaClient(("no-such-ardia-command-here",)).cookies(URL)


def test_ardia_not_answering_in_time_is_unavailable() -> None:
    with pytest.raises(ArdiaUnavailableError):
        ArdiaClient((sys.executable, "-c", "import time; time.sleep(5)"), timeout=0.2).cookies(URL)


@pytest.mark.parametrize(
    ("status", "out"),
    [
        (1, ""),
        (0, "no json here"),
        (0, json.dumps({"success": False, "data": None, "error": "boom"})),
    ],
)
def test_anything_but_the_cookie_list_fails(status: int, out: str) -> None:
    with pytest.raises(ArdiaError):
        ardia_printing(out, status).cookies(URL)


def test_a_malformed_cookie_fails_without_quoting_or_logging_its_value() -> None:
    with capture_logs(ardia.__name__, logging.DEBUG) as logs, pytest.raises(ArdiaError) as raised:
        ardia_printing(reply({"name": "T", "value": SECRET})).cookies(URL)

    assert SECRET not in str(raised.value)
    assert SECRET not in str(raised.value.__cause__)
    assert SECRET not in logs.text


def test_reads_from_a_closed_tab_never_the_whole_browser() -> None:
    args = cookies_args(URL)

    assert "--close" in args
    assert "--target" not in args
    assert "Storage.getCookies" not in args[-1]


def test_the_url_reaches_the_script_as_a_string_literal() -> None:
    assert json.dumps("https://a.example/it's\"here") in cookies_args("https://a.example/it's\"here")[-1]
