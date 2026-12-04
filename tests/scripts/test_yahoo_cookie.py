"""Tests for refreshing the Yahoo session cookie from Ardia: which cookies it keeps, where it saves them, and that it never shows one."""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest
import requests
import yahoo_cookie
from support.settings import isolated_settings
from yahoo_cookie import (
    AppUnreachableError,
    BrowserCookie,
    BrowserReadError,
    BrowserUnreachableError,
    RunningApp,
    SettingsUnsavedError,
    SignedOutError,
)

from thefrontoffice.config.env_file import EnvFile
from thefrontoffice.domain.errors import FrontOfficeError

NOW = datetime(2026, 12, 3, 12, tzinfo=UTC)
SECRET = "s3cret-value"


def cookie(name: str = "T", domain: str = ".yahoo.com", path: str = "/", **extra: object) -> dict[str, object]:
    return {"name": name, "value": SECRET, "domain": domain, "path": path, "expires": -1, "session": True} | extra


def parsed(*cookies: dict[str, object]) -> list[BrowserCookie]:
    return [BrowserCookie.model_validate(c) for c in cookies]


def ardia(status: int, out: str) -> yahoo_cookie.Runner:
    def run(command: Sequence[str]) -> tuple[int, str]:
        assert "Storage.getCookies" in command
        return status, out

    return run


def reply(*cookies: dict[str, object]) -> str:
    return json.dumps({"success": True, "data": {"result": {"cookies": list(cookies)}}, "error": None})


class Recorder:
    def __init__(self, error: FrontOfficeError | None = None) -> None:
        self.writes: list[dict[str, str]] = []
        self.error = error

    def write_values(self, updates: dict[str, str]) -> None:
        if self.error:
            raise self.error
        self.writes.append(updates)


# ── Reading Ardia ────────────────────────────────────────────────────────


def test_reads_the_cookie_list_around_a_trailing_note() -> None:
    out = reply(cookie("A"), cookie("B")) + "\n→ This session's DevTools connection was reopened\n"

    assert [c.name for c in yahoo_cookie.browser_cookies(ardia(0, out))] == ["A", "B"]


def test_an_unreachable_ardia_is_its_own_failure() -> None:
    with pytest.raises(BrowserUnreachableError):
        yahoo_cookie.browser_cookies(ardia(2, ""))


@pytest.mark.parametrize(
    ("status", "out"),
    [
        (1, ""),
        (0, "no json here"),
        (0, json.dumps({"success": False, "data": None, "error": "boom"})),
    ],
)
def test_anything_but_the_cookie_list_fails(status: int, out: str) -> None:
    with pytest.raises(BrowserReadError):
        yahoo_cookie.browser_cookies(ardia(status, out))


def test_a_malformed_cookie_fails_without_quoting_its_value() -> None:
    broken: dict[str, object] = {"name": "T", "value": SECRET}

    with pytest.raises(BrowserReadError) as raised:
        yahoo_cookie.browser_cookies(ardia(0, reply(broken)))

    assert SECRET not in str(raised.value)
    assert SECRET not in str(raised.value.__cause__)


def test_a_cookie_value_never_shows_in_its_repr() -> None:
    assert SECRET not in repr(parsed(cookie()))


# ── Choosing the cookies ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("domain", "path", "sent"),
    [
        (".yahoo.com", "/", True),
        (".fantasysports.yahoo.com", "/", True),
        (".pub-api-ro.fantasysports.yahoo.com", "/", True),
        ("pub-api-ro.fantasysports.yahoo.com", "/", True),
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
def test_keeps_what_a_request_to_the_fantasy_api_would_send(domain: str, path: str, sent: bool) -> None:
    (each,) = parsed(cookie(domain=domain, path=path))

    assert yahoo_cookie.sent_to(each, host=yahoo_cookie.YAHOO_HOST, path=yahoo_cookie.YAHOO_PATH, now=NOW) is sent


@pytest.mark.parametrize(
    ("expires", "session", "sent"),
    [
        (NOW.timestamp() + 60, False, True),
        (NOW.timestamp() - 60, False, False),
        (-1, False, True),
        (0, True, True),
    ],
)
def test_drops_an_expired_cookie(expires: float, session: bool, sent: bool) -> None:
    (each,) = parsed(cookie(expires=expires, session=session))

    assert yahoo_cookie.sent_to(each, host=yahoo_cookie.YAHOO_HOST, path=yahoo_cookie.YAHOO_PATH, now=NOW) is sent


def test_the_header_joins_the_kept_cookies_longest_path_first() -> None:
    cookies = parsed(
        cookie("A", path="/"),
        cookie("B", path="/fantasy"),
        cookie("C", domain="login.yahoo.com"),
    )

    header, count = yahoo_cookie.cookie_header(cookies, now=NOW)

    assert header == f"B={SECRET}; A={SECRET}"
    assert count == 2


def test_no_yahoo_cookie_is_a_signed_out_session() -> None:
    with pytest.raises(SignedOutError):
        yahoo_cookie.cookie_header(parsed(cookie(domain="login.yahoo.com")), now=NOW)


# ── Saving ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("url", ["http://127.0.0.1:8000", "http://localhost:8037/", "http://[::1]:8000"])
def test_the_app_may_be_on_this_machine(url: str) -> None:
    assert RunningApp(url).url == url.rstrip("/")


@pytest.mark.parametrize("url", ["http://example.com", "https://192.168.1.4:8000", "file:///tmp/x"])
def test_the_cookie_is_never_sent_off_this_machine(url: str) -> None:
    with pytest.raises(FrontOfficeError):
        RunningApp(url)


def test_the_app_is_handed_the_values_on_its_settings_route() -> None:
    sent: list[tuple[str, dict[str, object]]] = []

    def put(url: str, body: dict[str, object]) -> int:
        sent.append((url, body))
        return 200

    RunningApp("http://127.0.0.1:8037", put=put).write_values({"YAHOO_SOURCE": "session"})

    assert sent == [("http://127.0.0.1:8037/api/settings", {"values": {"YAHOO_SOURCE": "session"}})]


def test_an_app_that_does_not_answer_is_unreachable() -> None:
    def put(url: str, body: dict[str, object]) -> int:
        raise requests.ConnectionError()

    with pytest.raises(AppUnreachableError):
        RunningApp("http://127.0.0.1:8037", put=put).write_values({})


def test_an_app_that_refuses_the_values_is_a_failure() -> None:
    with pytest.raises(SettingsUnsavedError):
        RunningApp("http://127.0.0.1:8037", put=lambda url, body: 422).write_values({})


# ── The whole run ────────────────────────────────────────────────────────


def read(*cookies: dict[str, object]) -> yahoo_cookie.Reader:
    return lambda: parsed(*cookies)


def test_saves_through_the_running_app_without_printing_a_value(capsys: pytest.CaptureFixture[str]) -> None:
    app, env = Recorder(), Recorder()

    assert yahoo_cookie.run(read=read(cookie("A"), cookie("B")), app=app, env=env, now=NOW) == 0

    assert app.writes == [{"YAHOO_SESSION_COOKIE": f"A={SECRET}; B={SECRET}", "YAHOO_SOURCE": "session"}]
    assert env.writes == []
    out = capsys.readouterr().out
    assert "2" in out
    assert SECRET not in out


def test_writes_env_when_no_app_answers(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    env = EnvFile(tmp_path / ".env", settings=isolated_settings(tmp_path))
    app = Recorder(error=AppUnreachableError("No app answered."))

    assert yahoo_cookie.run(read=read(cookie("A")), app=app, env=env, now=NOW) == 0

    assert env.read_values() == {"YAHOO_SESSION_COOKIE": f"A={SECRET}", "YAHOO_SOURCE": "session"}
    assert env.settings.yahoo_source == "session"
    assert SECRET not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("reader", "app"),
    [
        (read(cookie(domain="login.yahoo.com")), Recorder()),
        (read(cookie()), Recorder(error=SettingsUnsavedError("refused"))),
    ],
)
def test_a_failure_saves_nothing_and_exits_1(reader: yahoo_cookie.Reader, app: Recorder) -> None:
    env = Recorder()

    assert yahoo_cookie.run(read=reader, app=app, env=env, now=NOW) == 1

    assert app.writes == env.writes == []


def test_an_unreachable_browser_exits_1() -> None:
    def unreachable() -> list[BrowserCookie]:
        raise BrowserUnreachableError("Ardia isn't running.")

    assert yahoo_cookie.run(read=unreachable, app=Recorder(), env=Recorder(), now=NOW) == 1


def test_an_app_off_this_machine_is_refused_before_reading_anything() -> None:
    assert yahoo_cookie.main(["--app", "http://example.com"]) == 1
