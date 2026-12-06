"""Browser capture.

A platform whose API refuses this app can still be read the way its own pages
read it: a script on one of those pages fetches what the app needs with the
person's session and hands the responses over. The session never leaves the
browser; only the bodies do.
"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CaptureStep(BaseModel):
    """One response the app wants a browser to fetch."""

    path: str = Field(description="Below the plan's `base`, exactly as fetched and as handed back.")
    league: str = Field(default="", description="The league it belongs to; empty for one about the account.")


class CapturePlan(BaseModel):
    """What a browser should fetch next, given what the app already holds.

    Planned again after each hand-over: what one response holds (a league's
    current week, its teams) decides what the next round asks for. A browser
    stops when a plan asks for nothing it has not already fetched.
    """

    base: str = Field(description="The URL every step's path is fetched below, with the browser's session.")
    probe: str = Field(description="Fetched first: anything but 200 means the browser is not signed in.")
    steps: list[CaptureStep] = Field(default_factory=list)


class CapturedResponse(BaseModel):
    """One response a browser fetched: its body and nothing of the session that fetched it."""

    model_config = ConfigDict(extra="forbid")

    path: str = Field(max_length=1024)
    status: int
    body: str


class Capture(BaseModel):
    """What one round of a browser sync hands over."""

    model_config = ConfigDict(extra="forbid")

    profile: CapturedResponse
    """The probe's response, which says the session was signed in when the rest was fetched."""

    responses: list[CapturedResponse] = Field(max_length=2000)


class CaptureReceipt(BaseModel):
    """What one hand-over stored, and what it refused."""

    stored: int
    leagues: list[str] = Field(default_factory=list, description="Each league that had something stored, by key.")
    errors: list[str] = Field(default_factory=list, description="Each response refused, with why.")


class SessionStatus(BaseModel):
    """How the server's last read of a platform with the person's session cookie went."""

    fetched_at: datetime | None = None
    """When it last read anything with the cookie now set; None before it has, or once it is refused."""

    expired: bool = Field(default=False, description="Whether the platform refused the cookie now set.")


class RenewedSession(BaseModel):
    """A platform's session credential, replaced with the one the person's browser holds now. Never the value itself."""

    cookies: int = Field(description="How many of the browser's cookies the platform's requests now carry.")
    changed: bool = Field(description="Whether they differ from the ones set before.")


class SyncMethod(BaseModel):
    """One way the app can read a platform, and how to set it up, in the platform's own words.

    Settings shows the one chosen, so a second platform read from the browser
    needs no page of its own: everything said about it comes from here.
    """

    mode: str = Field(description="The value of its settings group's switch it is under: 'session'.")
    title: str = Field(description="What it is called: 'Session cookie'.")
    problem: str = Field(default="", description="What is wrong with it now, said first; empty while nothing is.")
    note: str = Field(default="", description="Said before its control and steps; empty where nothing is.")
    renew: str = Field(
        default="", description="The label of a control taking a fresh session from the browser; empty where none can."
    )
    bookmark: str = Field(
        default="", description="The label of a bookmark to drag to the bookmarks bar; empty where it is none."
    )
    lead: str = Field(default="", description="Said just before `steps`: 'Or copy it by hand:'.")
    steps: list[str] = Field(
        default_factory=list, description="How to set it up, in order; a `backticked` span is text to find or type."
    )
    unfinished: bool = Field(default=False, description="Whether it is the way in use and not yet working.")


class CaptureStatus(BaseModel):
    """How fresh the capture is, for the page that offers the sync."""

    active: bool = Field(description="Whether the app reads this platform from the capture rather than its API.")
    synced_at: datetime | None = None
    """When a hand-over last stored anything; None before the first."""

    leagues: list[str] = Field(default_factory=list, description="The leagues captured this season, by name.")
    session: SessionStatus | None = None
    """How reading with the person's session cookie is going, where the app reads that way; None otherwise."""

    renews: bool = Field(
        default=False, description="Whether the session cookie can be refreshed from the person's browser here."
    )
    mode: str = Field(default="", description="The way the platform is read now: one of `methods`' `mode`.")
    methods: list[SyncMethod] = Field(
        default_factory=list, description="Each way the platform can be read, and how to set it up."
    )
