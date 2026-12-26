"""The person's Ardia browser, read through its command line.

A script opens a blank background tab, asks it for the cookies a request to one
URL would carry (`Network.getCookies`), and closes it. Ardia refuses the
browser-wide read (`Storage.getCookies --target browser`), which would reach
every profile, private ones included. Its stdout holds cookie values, so it is
parsed and never logged; only exit statuses are.
"""

import json
import logging
import shutil
import subprocess
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, ValidationError

from thefrontoffice.adapters.outbound.platforms.ardia.errors import ArdiaError, ArdiaUnavailableError
from thefrontoffice.adapters.outbound.platforms.cookies import BrowserCookie

logger = logging.getLogger(__name__)

PROGRAM = ("ardia",)

SCRIPT = ("browse", "script", "--close", "--json", "--no-content-boundaries", "-e")
"""A script run in Ardia, its reply as JSON, and every tab it opened closed."""

COOKIES_FOR = (
    "return await withTab('about:blank', async p => "
    "({{cookies: (await p.cdp('Network.getCookies', {{urls: [{url}]}})).cookies}}))"
)
"""The script reading the cookies a request to `url` would carry, from a blank tab that loads nothing."""


def cookies_args(url: str) -> tuple[str, ...]:
    """The `ardia` arguments that read the cookies a request to `url` would carry."""
    return (*SCRIPT, COOKIES_FOR.format(url=json.dumps(url)))


UNREACHABLE = 2
"""Ardia's exit status when it is not running or closed the connection."""

TIMEOUT_SECONDS = 30


class _Strict(BaseModel):
    # A validation error quotes its input by default, and the input here holds cookie values.
    model_config = ConfigDict(hide_input_in_errors=True)


class _Cookies(_Strict):
    cookies: list[BrowserCookie]


class _Data(_Strict):
    value: _Cookies


class _Reply(_Strict):
    success: bool
    data: _Data | None = None


def installed() -> bool:
    """Whether the `ardia` command is on this machine's PATH: without it, nothing here is offered."""
    return shutil.which(PROGRAM[0]) is not None


class ArdiaClient:
    """Ardia, asked through `program`: the `ardia` command unless a test names another."""

    def __init__(self, program: Sequence[str] = PROGRAM, *, timeout: float = TIMEOUT_SECONDS) -> None:
        self._program = tuple(program)
        self._timeout = timeout

    def cookies(self, url: str) -> list[BrowserCookie]:
        """The cookies a request to `url` would carry, from the person's browser.

        Raises:
            ArdiaUnavailableError: Ardia is not running, not installed, or did not answer in time.
            ArdiaError: it answered with anything but the cookies.
        """
        status, out = self._run(cookies_args(url))
        if status == UNREACHABLE:
            logger.warning("Ardia could not be reached")
            raise ArdiaUnavailableError("Ardia isn't running. Open it, then try again.")
        if status != 0:
            logger.warning(f"Ardia exited {status} reading cookies")
            raise ArdiaError(f"Ardia couldn't read the browser's cookies (exit {status}).")
        start = out.find("{")
        try:
            reply = _Reply.model_validate(json.JSONDecoder().raw_decode(out, start)[0] if start >= 0 else None)
        except (ValueError, ValidationError) as e:
            logger.warning("Ardia's reply was not the cookie list")
            raise ArdiaError("Ardia's reply wasn't the browser's cookie list.") from e
        if not reply.success or reply.data is None:
            logger.warning("Ardia reported a failed cookie read")
            raise ArdiaError("Ardia couldn't read the browser's cookies.")
        return reply.data.value.cookies

    def _run(self, args: Sequence[str]) -> tuple[int, str]:
        try:
            done = subprocess.run(
                [*self._program, *args],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=self._timeout,
                check=False,
            )
        except FileNotFoundError as e:
            logger.warning("The ardia command was not found")
            raise ArdiaUnavailableError("Ardia isn't installed.") from e
        except subprocess.TimeoutExpired as e:
            logger.warning(f"Ardia did not answer within {self._timeout:.0f}s")
            raise ArdiaUnavailableError(f"Ardia didn't answer within {self._timeout:.0f}s.") from e
        return done.returncode, done.stdout
