"""Refresh YAHOO_SESSION_COOKIE from the Yahoo session in Ardia, instead of copying it out of DevTools.

Asks the running app to do it, so the app reads Ardia itself and reloads at once
— the cookie never crosses HTTP. With no app answering, it renews `.env` here
instead, which the app reads when it starts. Either way nothing prints a value:
only how many cookies were kept.

Run with `just yahoo-cookie`, or `just yahoo-cookie --app http://127.0.0.1:8001` for an
app serving on another port.
"""

import argparse
import logging
from collections.abc import Callable, Sequence

import requests

from thefrontoffice.adapters.inbound.cli.output import print_error
from thefrontoffice.adapters.inbound.remedies import ErrorBody
from thefrontoffice.bootstrap import ardia_installed, yahoo_renewal
from thefrontoffice.config.logging import setup_logging
from thefrontoffice.config.settings import settings
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import RenewedSession
from thefrontoffice.domain.ports import SessionRenewal

logger = logging.getLogger(__name__)

ROUTE = "/api/platforms/yahoo/session/refresh"

Post = Callable[[str], tuple[int, object]]
"""POSTs to a URL, returning the response's status and its JSON body."""


class AppUnreachableError(FrontOfficeError):
    """No app answered at the URL given, so `.env` is renewed here instead."""


def _post(url: str) -> tuple[int, object]:
    response = requests.post(url, timeout=60)
    return response.status_code, response.json()


class RunningApp:
    """The running app's own renewal, which reads Ardia in the app and reloads its settings in place."""

    def __init__(self, url: str, *, post: Post = _post) -> None:
        self.url = url.rstrip("/")
        self._post = post

    def renew(self) -> RenewedSession:
        """
        Raises:
            AppUnreachableError: nothing answered there.
            FrontOfficeError: the app answered with a failure, in its own words.
        """
        try:
            status, body = self._post(self.url + ROUTE)
        except (requests.ConnectionError, requests.Timeout) as e:
            logger.info(f"No app answered at {self.url}")
            raise AppUnreachableError(f"No app answered at {self.url}.") from e
        except ValueError as e:
            logger.warning(f"The app at {self.url} answered without JSON")
            raise FrontOfficeError(f"The app at {self.url} answered unreadably.") from e
        if 200 <= status < 300:
            return RenewedSession.model_validate(body)
        logger.warning(f"The app at {self.url} answered {status} renewing the Yahoo session")
        raise FrontOfficeError(ErrorBody.model_validate(body).detail)


def run(*, app: SessionRenewal, local: SessionRenewal | None) -> int:
    """Renew through the app if one answers, else here; `local` is None where Ardia is not installed."""
    try:
        try:
            renewed, where = app.renew(), "the running app"
        except AppUnreachableError as e:
            if local is None:
                raise FrontOfficeError("Ardia isn't installed.") from e
            print(f"  {e} Saving to .env instead; the app reads it when it starts.")
            renewed, where = local.renew(), ".env"
    except FrontOfficeError as e:
        print_error(e)
        return 1
    unchanged = "" if renewed.changed else " (unchanged)"
    print(f"  ✅ Stored {renewed.cookies} Yahoo cookies in {where}{unchanged}, with YAHOO_SOURCE=session.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    setup_logging()
    parser = argparse.ArgumentParser(description="Refresh YAHOO_SESSION_COOKIE from the Yahoo session in Ardia.")
    parser.add_argument("--app", default=f"http://127.0.0.1:{settings.port}", help="the running app's URL")
    args = parser.parse_args(argv)
    return run(app=RunningApp(args.app), local=yahoo_renewal() if ardia_installed() else None)


if __name__ == "__main__":
    raise SystemExit(main())
