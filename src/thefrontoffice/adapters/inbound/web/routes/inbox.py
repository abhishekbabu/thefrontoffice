"""What needs the manager now, across every league."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from thefrontoffice.adapters.inbound import presenting
from thefrontoffice.adapters.inbound.remedies import ErrorBody
from thefrontoffice.adapters.inbound.web.routes.deps import CurrentWiring
from thefrontoffice.domain.models import InboxItem, LeaguePin, LeagueStatus, PinnedLeagues

router = APIRouter()


class InboxFailure(BaseModel):
    """A league, or a whole competition, the inbox could not read, reported as any failure is."""

    key: str
    league_id: str = Field(default="", description="Empty where the competition's leagues could not be listed.")
    league: str = ""
    error: ErrorBody


class Inbox(BaseModel):
    """Every league's items due this week, soonest lock first, where you stand in each, and what could not be read."""

    items: list[InboxItem]
    leagues: list[LeagueStatus]
    failures: list[InboxFailure]


@router.get("/api/inbox", response_model=Inbox)
def inbox(wiring: CurrentWiring) -> Inbox:
    """Each ready league's to-do items due this week and not hidden, in one order.

    A league that fails is listed as its own failure beside the rest, rather than failing the whole inbox:
    one platform being down says nothing about what the others need.
    """
    view = wiring.inbox().inbox()
    renewable = wiring.renewals.keys()
    return Inbox(
        items=[item.model_copy(update={"action": presenting.priced(item.action)}) for item in view.items],
        leagues=[
            status.model_copy(update={"stream": presenting.priced(status.stream)}) if status.stream else status
            for status in view.leagues
        ],
        failures=[
            InboxFailure(
                key=failure.key,
                league_id=failure.league_id,
                league=failure.league,
                error=ErrorBody.of(failure.error, renewable=renewable),
            )
            for failure in view.failures
        ],
    )


@router.get("/api/pins", response_model=PinnedLeagues)
def pins(wiring: CurrentWiring) -> PinnedLeagues:
    """Every pinned league, in the order pinned: read without reading any league."""
    return wiring.pins().pinned()


@router.post("/api/pins", response_model=PinnedLeagues)
def pin(change: LeaguePin, wiring: CurrentWiring) -> PinnedLeagues:
    """Pin one league to head the landing page, or take its pin off; every pinned league after it."""
    return wiring.pins().pin(change)
