"""How current one league's pages are: when the platform last said what they show, and how it is read."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

type Access = Literal["live", "ok", "expired", "capture"]
"""How the platform is read: asked as each page needs it (`live`); with the person's session cookie, accepted
when last sent (`ok`) or refused (`expired`); or from what a browser sync carried (`capture`)."""


class StaleRead(BaseModel):
    """One kind of read a league's pages stand on, held past the time it stays fresh."""

    what: str = Field(description="What it is, in a word or two: rosters, scoreboard, players.")
    count: int = Field(description="How many of the league's reads of this kind are stale.")
    since: datetime = Field(description="When the oldest of them was read, aware UTC.")


class Freshness(BaseModel):
    """How current one league's reads are, for the banner every page carries."""

    session: Access = Field(description="How the platform is read, and whether it last answered.")
    as_of: datetime | None = None
    """When the platform last said what the pages show, aware UTC: the last sync where a capture is read, the
    last read with the session cookie, now where every page asks; None where it has not said anything yet."""

    synced_at: datetime | None = None
    """When a sync last stored anything; None before the first, or where nothing is synced."""

    stale: int = Field(
        default=0,
        description="How many of the league's reads stand on a copy held past the time it stays fresh.",
    )
    stale_reads: list[StaleRead] = Field(
        default_factory=list, description="What those stale reads are, by kind, the oldest first."
    )
    sync_due: bool = Field(
        default=False,
        description=(
            "Whether the person has to sync: read from their browser, there has been none, or the last is older "
            "than syncs are set to be apart. Never where the server brings the platform up to date itself."
        ),
    )
    renews: bool = Field(
        default=False, description="Whether the session cookie can be refreshed from the person's browser here."
    )
    syncs: bool = Field(
        default=False,
        description=(
            "Whether the server can fetch what is stale now, on request (`POST /api/platforms/{platform}/sync`), "
            "rather than only drop what it keeps."
        ),
    )
