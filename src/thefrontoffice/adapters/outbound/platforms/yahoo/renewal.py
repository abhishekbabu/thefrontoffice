"""A fresh Yahoo session cookie, taken from the person's browser instead of copied out of DevTools.

The browser is asked for the cookies a request to the frontend the session
reader fetches from would carry; those still live there are kept, joined into one
Cookie header, and saved with `YAHOO_SOURCE=session` through the settings
writer, which reloads the settings in place. Nothing here logs or returns a
value: what comes back is how many cookies were kept, and whether they changed.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Protocol
from urllib.parse import urlsplit

from thefrontoffice.adapters.outbound.platforms.cookies import BrowserCookie, cookie_header
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooSessionExpiredError
from thefrontoffice.domain.models import RenewedSession

logger = logging.getLogger(__name__)

_FRONTEND = urlsplit(paths.FRONTEND)
HOST, PATH = _FRONTEND.hostname or "", _FRONTEND.path
"""Where the session reader fetches from: the cookies kept are the ones a request there sends."""

COOKIE, SOURCE = "YAHOO_SESSION_COOKIE", "YAHOO_SOURCE"


class CookieSource(Protocol):
    """The person's browser, as far as its cookies go."""

    def cookies(self, url: str) -> list[BrowserCookie]: ...


class SettingsWriter(Protocol):
    """Where the cookie is saved: the `.env` writer, which reloads the settings it was handed."""

    def write_values(self, updates: dict[str, str]) -> None: ...


class YahooSessionRenewal:
    """Yahoo's session cookie, renewed from `browser` and saved through `env`."""

    def __init__(
        self,
        browser: CookieSource,
        *,
        env: SettingsWriter,
        current: Callable[[], str | None],
        clock: Callable[[], datetime],
    ) -> None:
        """
        Args:
            current: the cookie set now, to tell whether the browser's differs.
            clock: now, aware, to drop an expired cookie.
        """
        self._browser = browser
        self._env = env
        self._current = current
        self._clock = clock

    def renew(self) -> RenewedSession:
        """Save the Yahoo session the browser holds now.

        Raises:
            ArdiaUnavailableError: the browser could not be read.
            ArdiaError: it answered with anything but its cookies.
            YahooSessionExpiredError: it holds no cookie a request to Yahoo would carry — signed out.
        """
        header, count = cookie_header(self._browser.cookies(paths.FRONTEND), host=HOST, path=PATH, now=self._clock())
        if not count:
            logger.warning("The browser holds no Yahoo session")
            raise YahooSessionExpiredError("No Yahoo session in your browser — sign in to Yahoo Fantasy there.")
        changed = header != (self._current() or "")
        self._env.write_values({COOKIE: header, SOURCE: "session"})
        logger.info(f"Saved {count} Yahoo cookies from the browser ({'changed' if changed else 'unchanged'})")
        return RenewedSession(cookies=count, changed=changed)
