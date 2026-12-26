"""Yahoo read by this server from Yahoo's own frontend host, with the person's session cookie.

Yahoo's API refuses this app until Yahoo reviews it, but the read-only host
Yahoo's pages fetch from answers anyone carrying a signed-in session. The
person copies their Cookie header once; each read is then fetched from that
host by path — the same paths the browser capture plans, kept under the same
cache keys — and read by the same reader. No SDK is involved.

Undocumented and temporary, like the capture: the host is Yahoo's frontend's
and may change without notice. The cookie is a password in all but name, so it
goes out in the request header to Yahoo and nowhere else: no log line, error
or status carries it. What is kept of it is a short digest, to tell whether
the cookie Yahoo last refused is still the one set.
"""

import hashlib
import logging
import threading
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta
from http.cookiejar import DefaultCookiePolicy
from typing import Protocol

import requests

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.http import DEFAULT_TIMEOUT_SECONDS
from thefrontoffice.adapters.outbound.platforms.retry import DENIED, RetryPolicy
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.client import (
    LiveResponses,
    Refresh,
    YahooContext,
    call,
    leagues_in,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooSessionExpiredError
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import YahooRead
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import RenewedSession, SessionStatus
from thefrontoffice.domain.ports import SessionRenewal

logger = logging.getLogger(__name__)

SITE = "https://basketball.fantasysports.yahoo.com"
"""The page the frontend host expects its requests from."""

HEADERS = {
    "Accept": "application/xml, text/xml, */*",
    "Origin": SITE,
    "Referer": f"{SITE}/",
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/142.0.0.0 Safari/537.36"
    ),
}
"""What a browser on a Yahoo Fantasy page sends beside its cookie."""

REFUSED = frozenset({301, 302, 303, 307, 308, 401, 403})
"""How the host turns away a session it no longer accepts: refused outright, or sent off to sign in."""

STATE = "session"
"""The entry recording how the last read with a cookie went. No Yahoo path has this shape."""


class Response(Protocol):
    status_code: int
    text: str

    @property
    def headers(self) -> Mapping[str, str]: ...

    def raise_for_status(self) -> None: ...


class HttpGet(Protocol):
    """The slice of a `requests` session the reader uses."""

    def get(self, url: str, *, headers: Mapping[str, str], timeout: int, allow_redirects: bool) -> Response: ...


def _cookieless() -> requests.Session:
    """A session that keeps no cookie Yahoo sets: the one sent is the one configured, and only that."""
    session = requests.Session()
    session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    return session


def _denied(headers: Mapping[str, str]) -> requests.Response:
    """Yahoo's 999 as a `requests` response, so the retry policy reads its status and its `Retry-After`."""
    denied = requests.Response()
    denied.status_code = DENIED
    denied.headers.update(headers)
    return denied


def _digest(cookie: str) -> str:
    return hashlib.sha256(cookie.encode("utf-8")).hexdigest()[:16]


class SessionState:
    """Whether Yahoo last accepted the cookie now set, kept beside Yahoo's responses.

    Requests run on several threads, and the cache is written from one, so a
    request only notes how it went here and `record` writes it down afterwards.
    """

    def __init__(self, cache: DiskCache, cookie: str) -> None:
        self._cache = cache
        self._digest = _digest(cookie)
        self._answered = False
        self._refused = False

    def switch(self, cookie: str) -> None:
        """Record for `cookie` from now on, forgetting a refusal the one before it earned."""
        self._digest = _digest(cookie)
        self._refused = False

    def answered(self) -> None:
        self._answered = True

    def refused(self) -> None:
        self._refused = True

    def record(self) -> None:
        """Write down what the requests since the last record found, if they fetched anything at all."""
        if self._refused or self._answered:
            self._cache.set(STATE, {"cookie": self._digest, "expired": self._refused})
        self._answered = self._refused = False

    def status(self) -> SessionStatus:
        """How the last read with this cookie went; nothing known for a cookie never yet used."""
        hit = self._cache.lookup(STATE, timedelta.max)
        if hit is None or not isinstance(hit.value, dict) or hit.value.get("cookie") != self._digest:
            return SessionStatus()
        if hit.value.get("expired"):
            return SessionStatus(expired=True)
        return SessionStatus(fetched_at=hit.stored_at)

    def ensure_accepted(self) -> None:
        """Refuse a cookie Yahoo has already refused. Cheap: one file.

        Raises:
            YahooSessionExpiredError: Yahoo refused this cookie the last time it was sent.
        """
        if self.status().expired:
            raise YahooSessionExpiredError()


class YahooSession:
    """The transport the reader asks through, fetching each path from Yahoo's frontend host with the cookie."""

    def __init__(
        self, cookie: str, *, state: SessionState, http: HttpGet | None = None, timeout: int = DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        self._cookie = cookie
        self._state = state
        self._http = http or _cookieless()
        self._timeout = timeout

    def make_request(self, url: str, league: str | bool = False) -> str:
        """The raw XML Yahoo serves at `url`, below the league where one is named.

        Raises:
            YahooSessionExpiredError: Yahoo refused the cookie.
            requests.HTTPError: any other failure, for `call` to retry or translate — Yahoo's 999,
                its "too many requests", among them, though `requests` raises on no status past 599.
        """
        response = self._http.get(
            paths.FRONTEND + paths.served_at(url, league if isinstance(league, str) else ""),
            headers={**HEADERS, "Cookie": self._cookie},
            timeout=self._timeout,
            allow_redirects=False,
        )
        if response.status_code in REFUSED:
            self._state.refused()
            logger.warning(f"Yahoo refused the session cookie ({response.status_code}) for {url}")
            raise YahooSessionExpiredError()
        if response.status_code == DENIED:
            logger.warning(f"Yahoo asked for fewer requests ({DENIED}) for {url}")
            raise requests.HTTPError(f"{DENIED} Request denied for {url}", response=_denied(response.headers))
        response.raise_for_status()
        self._state.answered()
        return response.text


class Renewals:
    """Renewing a refused cookie from the browser, at most once for each cookie refused, across the process.

    Every request that finds the cookie refused — by Yahoo, or by the pause the
    refusal opened — asks here; only the first for a given cookie reaches the
    browser. Signed out there, the next request finds that cookie already tried
    and fails as it always did, so nothing can loop or hammer either side.
    """

    def __init__(self, renewal: SessionRenewal, *, current: Callable[[], str | None]) -> None:
        """
        Args:
            current: the cookie set now, which a renewal replaces in place.
        """
        self._renewal = renewal
        self._current = current
        self._tried: set[str] = set()
        self._lock = threading.Lock()

    def after_refusal(self, refused: str) -> str | None:
        """The cookie to try again with once `refused` was refused, or None where there is none to try."""
        with self._lock:
            key = _digest(refused)
            now = self._current() or ""
            if now and _digest(now) != key:
                return now  # replaced already: by another request, the button, or Settings
            if key in self._tried:
                return None
            self._tried.add(key)
            try:
                renewed = self._renewal.renew()
            except FrontOfficeError as e:
                logger.warning(f"Yahoo refused the session cookie and the browser's could not be read: {e}")
                return None
            fresh = self._current() or ""
            if not renewed.changed or not fresh or _digest(fresh) == key:
                logger.warning("Yahoo refused the session cookie, and the browser holds the same one")
                return None
            logger.info(f"Renewed the Yahoo session from the browser ({renewed.cookies} cookies); trying again once")
            return fresh


class RequestedRenewal:
    """A renewal the person asked for: it saves the browser's session, then lets the next read try it.

    A refusal is remembered for its cookie — on disk, and as a pause in the
    process — so that cookie is not sent again. Signing back in can leave the
    browser holding that same cookie, which Yahoo accepts again, so once the
    person renews, the refusal is forgotten even when the cookie is unchanged.
    The renewal a read makes on its own after a refusal stays the bare one: it
    must not send Yahoo again a cookie Yahoo just refused.
    """

    def __init__(self, renewal: SessionRenewal, *, cache: DiskCache, unpause: Callable[[], None]) -> None:
        """
        Args:
            unpause: closes the pause a refusal opened for the cookie now set.
        """
        self._renewal = renewal
        self._cache = cache
        self._unpause = unpause

    def renew(self) -> RenewedSession:
        """As the wrapped renewal saves the browser's session; a refusal remembered is forgotten only once it has.

        Raises:
            PlatformUnavailableError: the browser could not be read.
            SessionExpiredError: the browser is not signed in to Yahoo.
        """
        renewed = self._renewal.renew()
        forgotten = self._cache.forget(lambda key: key == STATE)
        self._unpause()
        if forgotten:
            logger.info("Forgot Yahoo's last refusal: the next read tries the renewed session")
        return renewed


class RenewingContext:
    """A `YahooContext` that, when Yahoo refuses the cookie, renews it from the browser and asks once more.

    `connect` builds the context for a cookie: a `YahooSession` in its own budget,
    whose pause belongs to that cookie, so a renewed one starts unpaused.
    """

    def __init__(
        self, cookie: str, *, connect: Callable[[str], YahooContext], state: SessionState, renewals: Renewals
    ) -> None:
        self._connect = connect
        self._state = state
        self._renewals = renewals
        self._cookie = cookie
        self._context = connect(cookie)
        self._lock = threading.Lock()

    def make_request(self, url: str, league: str | bool = False) -> str:
        """As the wrapped context answers `url`, asked again at most once with a renewed cookie.

        Raises:
            YahooSessionExpiredError: Yahoo refused the cookie, and no different one could be had — or refused that too.
        """
        with self._lock:
            cookie, context = self._cookie, self._context
        try:
            return context.make_request(url, league)
        except YahooSessionExpiredError:
            fresh = self._renewals.after_refusal(cookie)
            if fresh is None:
                raise
        with self._lock:
            if self._cookie == cookie:
                self._cookie, self._context = fresh, self._connect(fresh)
                self._state.switch(fresh)
            context = self._context
        return context.make_request(url, league)


class SessionResponses:
    """Yahoo's answers fetched with the session, kept in the same cache under the same keys as a capture.

    `session` is a `YahooSession`, or one wrapped in the request budget, which is how bootstrap hands it over.
    """

    def __init__(
        self,
        session: YahooContext,
        *,
        state: SessionState,
        cache: DiskCache,
        retry: RetryPolicy,
        refresher: Refresh | None = None,
    ) -> None:
        self._session = session
        self._state = state
        self._cache = cache
        self._retry = retry
        self._live = LiveResponses(session, cache=cache, retry=retry, refresher=refresher)

    def raw(self, read: YahooRead) -> str:
        return self._recorded(lambda: self._live.raw(read))

    def many(self, reads: Mapping[str, YahooRead]) -> dict[str, str]:
        return self._recorded(lambda: self._live.many(reads))

    def forget(self, match: Callable[[str], bool]) -> int:
        return self._live.forget(match)

    def stored_at(self, read: YahooRead) -> datetime | None:
        return self._live.stored_at(read)

    def fetch(self, read: YahooRead) -> str:
        """`read` asked of Yahoo now with the cookie, and stored, whatever is held (`LiveResponses.fetch`).

        Raises:
            YahooSessionExpiredError: Yahoo refused the cookie.
            FrontOfficeError: Yahoo could not be reached, or answered unreadably.
        """
        return self._recorded(lambda: self._live.fetch(read))

    def find_leagues(self, game_code: str, season: int) -> list[YahooLeague]:
        """Every league the session's login plays in for one game and season; none is an answer.

        Signed out, Yahoo answers a league list empty rather than refusing it,
        which would read as having no leagues — so before fetching one, the
        profile is asked for, which does refuse.

        Raises:
            YahooSessionExpiredError: Yahoo refused the cookie.
            YahooAPIError: Yahoo could not be reached, or answered unreadably.
        """
        read = paths.leagues(game_code, season)
        if self._cache.lookup(read.path, read.ttl) is None:
            self._recorded(lambda: call(self._retry, lambda: self._session.make_request(paths.PROFILE)))
        return leagues_in(self.raw(read))

    def _recorded[T](self, fetch: Callable[[], T]) -> T:
        try:
            return fetch()
        finally:
            self._state.record()
