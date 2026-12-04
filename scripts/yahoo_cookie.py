"""Refresh YAHOO_SESSION_COOKIE from the Yahoo session in Ardia, instead of copying it out of DevTools.

Ardia hands over every cookie the browser holds; this keeps only those a request to
Yahoo's frontend API host would carry, joins them into one Cookie header, and saves it
with `YAHOO_SOURCE=session`. It saves through the running app's settings API, so the app
reloads at once, and writes `.env` directly when no app answers there.

The cookie is a password: nothing here prints or logs a value, only how many cookies were
kept, and the app it is sent to must be on this machine.

Run with `just yahoo-cookie`, or `just yahoo-cookie --app http://127.0.0.1:8001` for an
app serving on another port.
"""

import argparse
import json
import logging
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urlsplit

import requests
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError

from thefrontoffice.adapters.inbound.cli.output import print_error
from thefrontoffice.bootstrap import env_file
from thefrontoffice.config.logging import setup_logging
from thefrontoffice.config.settings import settings
from thefrontoffice.domain.errors import FrontOfficeError

logger = logging.getLogger(__name__)

YAHOO_HOST = "pub-api-ro.fantasysports.yahoo.com"
YAHOO_PATH = "/fantasy/v2/"
"""Where the server reads Yahoo in session mode: the cookies kept are the ones a request there sends."""

ARDIA = ("ardia", "browse", "cdp", "Storage.getCookies", "--target", "browser", "--json", "--no-content-boundaries")
"""Every cookie the browser holds, as JSON; no tab needed."""

ARDIA_UNREACHABLE = 2
"""Ardia's exit status when it is not running or closed the connection."""

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
"""The only hosts the cookie is ever sent to."""

Runner = Callable[[Sequence[str]], tuple[int, str]]
"""Runs a command, returning its exit status and stdout."""

Reader = Callable[[], list["BrowserCookie"]]
"""Reads every cookie the browser holds."""

Put = Callable[[str, dict[str, object]], int]
"""PUTs a JSON body to a URL, returning the response's status code."""


class BrowserUnreachableError(FrontOfficeError):
    """Ardia is not running, or its command is not installed."""


class BrowserReadError(FrontOfficeError):
    """Ardia answered, but not with the browser's cookies."""


class SignedOutError(FrontOfficeError):
    """The browser holds no cookie Yahoo's Fantasy API would be sent."""

    def __init__(self) -> None:
        super().__init__("No Yahoo session in Ardia. Sign in to Yahoo Fantasy in Ardia, then run this again.")


class AppUnreachableError(FrontOfficeError):
    """No app answered at the URL given, so its settings can be written to `.env` instead."""


class SettingsUnsavedError(FrontOfficeError):
    """The app answered but refused the settings."""


class _Strict(BaseModel):
    # A validation error quotes its input by default, and the input here holds cookie values.
    model_config = ConfigDict(hide_input_in_errors=True)


class BrowserCookie(_Strict):
    """One cookie as the DevTools protocol reports it."""

    name: str
    value: SecretStr
    domain: str
    path: str = "/"
    expires: float = -1
    """Seconds since the epoch; -1 for a session cookie."""

    session: bool = False


class _Cookies(_Strict):
    cookies: list[BrowserCookie]


class _Data(_Strict):
    result: _Cookies


class _Reply(_Strict):
    success: bool
    data: _Data | None = None


class SettingsWriter(Protocol):
    def write_values(self, updates: dict[str, str]) -> None: ...


def _run(command: Sequence[str]) -> tuple[int, str]:
    try:
        done = subprocess.run(list(command), capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)
    except FileNotFoundError as e:
        logger.error("The ardia command was not found")
        raise BrowserUnreachableError("The ardia command isn't installed.") from e
    except subprocess.TimeoutExpired as e:
        logger.error("Ardia did not answer within 60 seconds")
        raise BrowserUnreachableError("Ardia didn't answer within 60 seconds.") from e
    return done.returncode, done.stdout


def browser_cookies(run: Runner = _run) -> list[BrowserCookie]:
    """Every cookie Ardia's browser holds.

    Raises:
        BrowserUnreachableError: Ardia is not running.
        BrowserReadError: it answered with anything but the cookies.
    """
    status, out = run(ARDIA)
    if status == ARDIA_UNREACHABLE:
        logger.error("Ardia could not be reached")
        raise BrowserUnreachableError("Ardia isn't running. Open it, then run this again.")
    if status != 0:
        logger.error(f"Ardia exited {status} reading cookies")
        raise BrowserReadError(f"Ardia couldn't read the browser's cookies (exit {status}).")
    start = out.find("{")
    try:
        reply = _Reply.model_validate(json.JSONDecoder().raw_decode(out, start)[0] if start >= 0 else None)
    except (ValueError, ValidationError) as e:
        logger.error("Ardia's reply was not the cookie list")
        raise BrowserReadError("Ardia's reply wasn't the browser's cookie list.") from e
    if not reply.success or reply.data is None:
        logger.error("Ardia reported a failed cookie read")
        raise BrowserReadError("Ardia couldn't read the browser's cookies.")
    return reply.data.result.cookies


def _domain_matches(domain: str, host: str) -> bool:
    """A leading dot covers the domain and every subdomain; without one, the host alone."""
    domain = domain.lower()
    if domain.startswith("."):
        bare = domain[1:]
        return host == bare or host.endswith("." + bare)
    return host == domain


def _path_matches(cookie_path: str, path: str) -> bool:
    """RFC 6265's path-match: a prefix ending at a `/`."""
    if not path.startswith(cookie_path):
        return False
    return cookie_path.endswith("/") or len(path) == len(cookie_path) or path[len(cookie_path)] == "/"


def sent_to(cookie: BrowserCookie, *, host: str, path: str, now: datetime) -> bool:
    """Whether a browser would send `cookie` with a request to `host` at `path`, at `now`."""
    live = cookie.session or cookie.expires < 0 or cookie.expires > now.timestamp()
    return live and _domain_matches(cookie.domain, host) and _path_matches(cookie.path, path)


def cookie_header(cookies: Sequence[BrowserCookie], *, now: datetime) -> tuple[str, int]:
    """The Cookie header a request to Yahoo's Fantasy API would carry, and how many cookies it joins.

    Longer paths first, as a browser orders them.

    Raises:
        SignedOutError: no cookie would be sent.
    """
    kept = [c for c in cookies if sent_to(c, host=YAHOO_HOST, path=YAHOO_PATH, now=now)]
    if not kept:
        logger.error("No Yahoo cookie would be sent to the Fantasy API")
        raise SignedOutError()
    kept.sort(key=lambda c: len(c.path), reverse=True)
    return "; ".join(f"{c.name}={c.value.get_secret_value()}" for c in kept), len(kept)


def _put(url: str, body: dict[str, object]) -> int:
    return requests.put(url, json=body, timeout=15).status_code


def local_url(url: str) -> str:
    """`url` without a trailing slash, once it is known to be on this machine.

    Raises:
        FrontOfficeError: it names another host, which the cookie must never reach.
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or parts.hostname not in LOCAL_HOSTS:
        raise FrontOfficeError(f"{url} isn't on this machine; the cookie is only ever sent to localhost.")
    return url.rstrip("/")


class RunningApp:
    """The app's settings API, which writes `.env` and reloads the app's settings in place."""

    def __init__(self, url: str, *, put: Put = _put) -> None:
        self.url = local_url(url)
        self._put = put

    def write_values(self, updates: dict[str, str]) -> None:
        """Save `updates` through the app.

        Raises:
            AppUnreachableError: nothing answered there.
            SettingsUnsavedError: the app refused them.
        """
        try:
            status = self._put(f"{self.url}/api/settings", {"values": updates})
        except (requests.ConnectionError, requests.Timeout) as e:
            logger.info(f"No app answered at {self.url}")
            raise AppUnreachableError(f"No app answered at {self.url}.") from e
        if not 200 <= status < 300:
            logger.error(f"The app at {self.url} answered {status} saving settings")
            raise SettingsUnsavedError(f"The app at {self.url} refused the settings (HTTP {status}).")


def run(*, read: Reader, app: SettingsWriter, env: SettingsWriter, now: datetime) -> int:
    """Read the browser's Yahoo session and save it, through the app if it answers, else to `.env`."""
    try:
        header, count = cookie_header(read(), now=now)
        values = {"YAHOO_SESSION_COOKIE": header, "YAHOO_SOURCE": "session"}
        try:
            app.write_values(values)
            where = "the running app"
        except AppUnreachableError as e:
            print(f"  {e} Writing .env instead; the app reads it when it starts.")
            env.write_values(values)
            where = ".env"
    except FrontOfficeError as e:
        print_error(e)
        return 1
    print(f"  ✅ Stored {count} Yahoo cookies in {where}, with YAHOO_SOURCE=session.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    setup_logging()
    parser = argparse.ArgumentParser(description="Refresh YAHOO_SESSION_COOKIE from the Yahoo session in Ardia.")
    parser.add_argument("--app", default=f"http://127.0.0.1:{settings.port}", help="the running app's URL")
    args = parser.parse_args(argv)
    try:
        app = RunningApp(args.app)
    except FrontOfficeError as e:
        print_error(e)
        return 1
    return run(read=browser_cookies, app=app, env=env_file(), now=datetime.now(UTC))


if __name__ == "__main__":
    raise SystemExit(main())
