"""A browser's cookies, and which of them a request to one URL would carry.

Read where a platform is fetched with the person's own session: the browser
holds every cookie, and only those a browser would send to the platform's host
and path belong in the Cookie header. A cookie's value is a password in all but
name, so it is held as a secret: no repr, log line or validation error quotes one.
"""

from collections.abc import Sequence
from datetime import datetime

from pydantic import BaseModel, ConfigDict, SecretStr


class BrowserCookie(BaseModel):
    """One cookie as the DevTools protocol reports it."""

    # A validation error quotes its input by default, and the input here holds cookie values.
    model_config = ConfigDict(hide_input_in_errors=True)

    name: str
    value: SecretStr
    domain: str
    path: str = "/"
    expires: float = -1
    """Seconds since the epoch; -1 for a session cookie."""

    session: bool = False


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


def cookie_header(cookies: Sequence[BrowserCookie], *, host: str, path: str, now: datetime) -> tuple[str, int]:
    """The Cookie header a request to `host` at `path` would carry, and how many cookies it joins.

    Longer paths first, as a browser orders them. None sent is an empty header, which is an answer.
    """
    kept = sorted(
        (c for c in cookies if sent_to(c, host=host, path=path, now=now)), key=lambda c: len(c.path), reverse=True
    )
    return "; ".join(f"{c.name}={c.value.get_secret_value()}" for c in kept), len(kept)
