"""Domain exceptions.

Raised instead of returning `None`, `[]` or an error string, none of which a
caller can tell apart from a real result. The inbound adapters catch
`FrontOfficeError` and render it; nothing else prints.
"""

from collections.abc import Sequence
from typing import Literal

ErrorCode = Literal[
    "error",
    "platform_unavailable",
    "capture_required",
    "session_expired",
    "unknown_competition",
    "not_configured",
    "unsupported",
    "subject_gone",
    "item_decision",
    "ai_unavailable",
    "ai_key_invalid",
    "ai_quota",
    "ai_failed",
    "login_required",
    "access_not_approved",
    "chat_expired",
    "not_found",
    "invalid_request",
    "unknown_setting",
    "settings_unwritable",
    "trading_closed",
    "cache_unwritable",
    "platform_error",
]
"""Every condition an inbound adapter can tell apart, and so offer a remedy for.

A closed set, so a remedy table keyed by it is checked for typos, and the web
client's copy of it is generated rather than written: a code added here reaches
the browser's types without anyone restating it. Named for the condition, not
the platform: which platform's login is missing is the error's message to say."""


class FrontOfficeError(Exception):
    """Base class for every expected, user-facing failure.

    The message describes the condition; it never names a command or a button,
    because the same error is read in a terminal and in a browser and the
    remedy differs. `code` is how an inbound adapter recognizes a condition it
    can offer to fix, without matching on message text that is free to change.
    """

    code: ErrorCode = "error"


class TeamNotFoundError(FrontOfficeError):
    """The configured account does not own a team in this league, or no team has that identifier."""

    code = "not_found"

    def __init__(self, league_name: str = "", *, team_id: str = "") -> None:
        """Name `league_name` where you own no team in it, or `team_id` where no team has that identifier."""
        super().__init__(f"No team {team_id} in this league." if team_id else f"No team of yours in {league_name}.")
        self.league_name = league_name
        self.team_id = team_id


class PlatformError(FrontOfficeError):
    """A call to one of the platforms the app reads failed.

    Distinct from an empty result: a league with no transactions this week is
    a valid answer, a failed request is not. Each platform's adapter has its
    own subclass naming it, so the domain never names a vendor: a caller that
    carries on without a platform catches that adapter's class, and one that
    only renders an error catches this.
    """

    code = "platform_error"

    platform: str = "the platform"
    """The platform's name as people say it: 'Yahoo'. Each platform's subclass sets it once."""


class PlatformUnavailableError(PlatformError):
    """A platform is down, overloaded or not answering — nothing the user can fix but wait.

    Told apart from every other failed request because the remedy is different:
    a league that cannot be found is something to correct, a server answering
    503 is something to try again later. Each platform's subclass is also its
    ordinary error's, so whatever already catches that platform's error to
    carry on without it still does.
    """

    code = "platform_unavailable"

    def __init__(self, detail: str) -> None:
        super().__init__(f"{self.platform} is not responding ({detail}). Usually clears in a few minutes.")


class CaptureRequiredError(PlatformError):
    """The app reads a platform from what a browser captured of it, and the capture lacks what was asked.

    Raised rather than answering empty: a league with nothing captured is not a
    league with nothing in it. The remedy is another sync from the browser.
    """

    code = "capture_required"


class SessionExpiredError(PlatformError):
    """The app reads a platform with the person's own browser session, and the platform no longer accepts it.

    The session was signed out or timed out; nothing but a fresh one fixes it,
    so retrying is pointless and the remedy is replacing it.
    """

    code = "session_expired"

    login: str = ""
    """The registry's name for the platform: 'yahoo' — a key, not a name to show."""


class UnknownCompetitionError(FrontOfficeError):
    """Nothing in the registry goes by that name."""

    code = "unknown_competition"

    def __init__(self, key: str) -> None:
        super().__init__(f"Unknown competition {key!r}.")
        self.key = key


class NotConfiguredError(FrontOfficeError):
    """Something this machine has no credentials for: what to set, rather than an OAuth flow."""

    code = "not_configured"

    def __init__(self, what: str, requires: str) -> None:
        super().__init__(f"{what} is not configured: it needs {requires}.")
        self.requires = requires


class UnsupportedError(FrontOfficeError):
    """Something a competition cannot do: its provider does not implement the port asked for."""

    code = "unsupported"

    def __init__(self, label: str, what: str) -> None:
        super().__init__(f"{label} does not support {what}.")


class LeagueNotFoundError(FrontOfficeError):
    """The configured account has no matching league on its platform."""

    code = "not_found"

    def __init__(self, detail: str) -> None:
        super().__init__(f"Could not find your league: {detail}")


class PlayerNotFoundError(FrontOfficeError):
    """One or more players asked for — by name in a trade, or by identifier — could not be found in the league."""

    code = "not_found"

    def __init__(self, names: list[str]) -> None:
        joined = ", ".join(names)
        super().__init__(f"Not in the league: {joined}. Use the full name as the platform shows it.")
        self.names = names


class TradeParseError(FrontOfficeError):
    """The trade description could not be parsed into two sides."""

    code = "invalid_request"

    def __init__(self, text: str) -> None:
        super().__init__(f"Could not parse {text!r}. Use 'Give <players>, Get <players>'.")
        self.text = text


class SubjectGoneError(FrontOfficeError):
    """A question was asked about a to-do item the week no longer holds.

    Not a failure: the item was settled — the swap made, the player back —
    between the page loading and the question. Saying so beats answering
    about a move that is no longer on the table.
    """

    code = "subject_gone"

    def __init__(self) -> None:
        super().__init__("That item is no longer on the list. Reload.")


class ItemDecisionError(FrontOfficeError):
    """A decision about a to-do item that cannot be kept as given."""

    code = "item_decision"


class AccountError(FrontOfficeError):
    """A condition of this machine's account with one platform, which only that platform's remedy fixes.

    Which platform is the subclass's to say, so the remedy offered is that
    platform's rather than whichever one happened to exist first.
    """

    login: str = ""
    """The registry's name for the platform: 'yahoo' — a key, not a name to show."""


class LoginRequiredError(AccountError):
    """A platform this machine has not been authorized for yet, and cannot be without a person."""

    code = "login_required"


class AccessNotApprovedError(AccountError):
    """A platform accepted the login and refused the application itself: it has not approved this app's access yet."""

    code = "access_not_approved"


class AIUnavailableError(FrontOfficeError):
    """No model is configured, so there is no analysis to give.

    Not a failure so much as a smaller app: everything read from the platforms
    still works, and nothing needing a model should have been offered in the
    first place. A client that reaches this has offered something it should
    have hidden.
    """

    code = "ai_unavailable"

    def __init__(self, keys: Sequence[str] = ()) -> None:
        *rest, last = keys or [""]
        named = f" — {', '.join(rest)} or {last}" if rest else f" — {last}" if last else ""
        super().__init__(f"No model key set{named}.")
        self.keys = list(keys)
        """The settings any one of which would turn analysis on, as the providers name them."""


class AIKeyInvalidError(FrontOfficeError):
    """The model refused the key itself.

    Distinct from having no key, which the app hides rather than reports: here
    something was configured and is wrong, which only the person who typed it
    can fix.
    """

    code = "ai_key_invalid"

    def __init__(self, provider: str, setting: str) -> None:
        super().__init__(f"{provider} rejected the API key in {setting}.")
        self.provider = provider


class AIQuotaError(FrontOfficeError):
    """The model is reachable and the key is fine; there is no quota left."""

    code = "ai_quota"

    def __init__(self, provider: str, retry_after: float | None = None, detail: str = "") -> None:
        super().__init__(detail or f"{provider} API quota exhausted. Try again once it resets.")
        self.provider = provider
        self.retry_after = retry_after
        """Seconds until the provider says to try again, where it says at all."""


class AIResponseError(FrontOfficeError):
    """The model was reachable and the call still did not produce a report.

    The vendor's own message is often a Python repr of an RPC payload, which
    is unreadable and belongs in the log. This carries a sentence instead.
    """

    code = "ai_failed"

    def __init__(self, detail: str = "") -> None:
        super().__init__(detail or "The model returned no usable answer. Try again.")


class ChatExpiredError(FrontOfficeError):
    """A conversation this process no longer holds: the server restarted, or dropped it as the oldest."""

    code = "chat_expired"

    def __init__(self) -> None:
        super().__init__("Conversation expired.")


class PortInUseError(FrontOfficeError):
    """Every port the server would try is taken by something else on this machine.

    Raised before the server serves and read only by the terminal: the one error left on the bare `"error"` code,
    which otherwise names only a failure that never reached the server.
    """

    def __init__(self, first: int, last: int) -> None:
        super().__init__(f"Ports {first}–{last} are all in use. Set PORT to a free one.")
        self.first = first
        self.last = last


class NotFoundError(FrontOfficeError):
    """Nothing answers to the name asked for: a route, or a platform that has no login."""

    code = "not_found"

    def __init__(self, what: str) -> None:
        super().__init__(f"Nothing answers to {what}.")


class InvalidRequestError(FrontOfficeError):
    """A request refused before anything ran, one reason per field it got wrong."""

    code = "invalid_request"

    def __init__(self, reasons: Sequence[str]) -> None:
        super().__init__("; ".join(reasons) or "The request was malformed.")


class UnknownSettingError(FrontOfficeError):
    """A key no setting reads. Writing it would be a silent no-op."""

    code = "unknown_setting"

    def __init__(self, keys: Sequence[str]) -> None:
        super().__init__(f"No setting reads {', '.join(sorted(keys))}.")
        self.keys = list(keys)


class SettingsUnwritableError(FrontOfficeError):
    """The configuration file could not be written, so nothing was saved."""

    code = "settings_unwritable"

    def __init__(self, path: str, detail: str) -> None:
        super().__init__(f"Could not write {path}: {detail}")


class CacheUnwritableError(FrontOfficeError):
    """What the cache holds could not be dropped, so the next read would serve it again."""

    code = "cache_unwritable"

    def __init__(self, path: str, detail: str) -> None:
        super().__init__(f"Could not drop cached reads from {path}: {detail}")


class TradingClosedError(FrontOfficeError):
    """A trade asked of a league that takes none now: past its deadline, or with no season left to play."""

    code = "trading_closed"

    def __init__(self) -> None:
        super().__init__("This league takes no trades now: its deadline has passed, or its regular season is over.")
