"""What can be done about a failure, for the conditions this app knows how to fix.

The domain describes a condition and names no command, button or file, because
the same error is read in a terminal and in a browser. This is where each
inbound adapter's way of fixing it lives, side by side, so the two cannot drift
apart: the web page offers `action`, the terminal prints `command`.
"""

from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.errors import (
    AccessNotApprovedError,
    ErrorCode,
    FrontOfficeError,
    LoginRequiredError,
    SessionExpiredError,
)

YAHOO_DEVELOPER_ACCESS = "https://sports.yahoo.com/developer/access/"
"""Where a Yahoo application applies for Fantasy Sports API access."""


class Remedy(BaseModel):
    """The one thing worth offering for a failure."""

    action: Literal["authorize", "renew", "settings", "retry", "link"] = Field(
        description=(
            "What the page offers: start the platform login, renew its session from the browser, open Settings, "
            "ask again, or follow `url` off the app."
        )
    )
    label: str = Field(description="The control's words: 'Apply for API access'.")
    url: str = Field(default="", description="Where a link goes; empty for every other action.")
    platform: str = Field(
        default="", description="Whose login an authorize starts, or whose session a renew: 'yahoo'; empty otherwise."
    )
    command: str = Field(
        default="",
        description="What a terminal does instead, or empty where it has nothing to run.",
    )


SETTINGS = "Open Settings"

LOGINS: dict[str, Remedy] = {
    "yahoo": Remedy(
        action="authorize",
        label="Authorize Yahoo",
        platform="yahoo",
        command="Run `just yahoo-login` to authorize.",
    ),
}
"""Each platform's login, by the registry's name for the platform."""

APPROVALS: dict[str, Remedy] = {
    "yahoo": Remedy(
        action="link",
        label="Apply for API access",
        url=YAHOO_DEVELOPER_ACCESS,
        command=f"Apply at {YAHOO_DEVELOPER_ACCESS}, then `just yahoo-login --force`.",
    ),
}
"""Where each platform's application applies for API access, by the registry's name for the platform."""

RENEWALS: dict[str, Remedy] = {
    "yahoo": Remedy(
        action="renew",
        label="Refresh from Ardia",
        platform="yahoo",
        command="Sign in to Yahoo Fantasy in Ardia, then run `just yahoo-cookie`.",
    ),
}
"""Each platform whose session cookie can be renewed from the person's browser, by the registry's name for it."""

REMEDIES: dict[ErrorCode, Remedy] = {
    "not_configured": Remedy(
        action="settings", label=SETTINGS, command="Set it in .env; `just doctor` shows what is set."
    ),
    "ai_key_invalid": Remedy(action="settings", label=SETTINGS, command="Correct it in .env."),
    "ai_unavailable": Remedy(action="settings", label=SETTINGS, command="Set one in .env to turn analysis on."),
    # A platform that is down: waiting is the remedy, and asking again is the
    # one thing a page can do about it.
    "platform_unavailable": Remedy(action="retry", label="Try again"),
    # The sync bookmark lives on the Settings page, beside when it last ran.
    "capture_required": Remedy(
        action="settings", label=SETTINGS, command="Run the sync bookmark from Settings in the web app."
    ),
    # The session cookie is a setting: a fresh one pasted there is the whole fix.
    "session_expired": Remedy(
        action="settings", label=SETTINGS, command="Paste a fresh session cookie into .env (see the README)."
    ),
}


def remedy(error: FrontOfficeError, *, renewable: Collection[str] = ()) -> Remedy | None:
    """The remedy for `error`, or None where there is nothing to offer but the message.

    Args:
        renewable: the platforms whose session can be renewed from the browser here; a refused session on
            one of them is fixed with one click, and on any other by pasting a fresh cookie in Settings.
    """
    if isinstance(error, SessionExpiredError) and error.login in renewable:
        return RENEWALS.get(error.login)
    if isinstance(error, LoginRequiredError):
        return LOGINS.get(error.login)
    if isinstance(error, AccessNotApprovedError):
        return APPROVALS.get(error.login)
    return REMEDIES.get(error.code)


class ErrorBody(BaseModel):
    """A failure as every inbound adapter reports it: what went wrong, which condition, and what can be done."""

    detail: str
    code: ErrorCode
    remedy: Remedy | None = None

    @classmethod
    def of(cls, error: FrontOfficeError, *, renewable: Collection[str] = ()) -> ErrorBody:
        return cls(detail=str(error), code=error.code, remedy=remedy(error, renewable=renewable))
