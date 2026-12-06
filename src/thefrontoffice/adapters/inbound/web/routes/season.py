"""The season: the league beyond this week, and your weeks ahead."""

from typing import Annotated

from fastapi import APIRouter

from thefrontoffice.adapters.inbound import presenting
from thefrontoffice.adapters.inbound.web.routes.deps import LEAGUE, Capability, CurrentWiring, Entry, Provider
from thefrontoffice.application.decisions import with_outcomes
from thefrontoffice.domain.models import LeagueSchedule, LoggedMove, Outlook
from thefrontoffice.domain.ports import OutcomeProvider, OutlookProvider

router = APIRouter(prefix=LEAGUE)


@router.get("/season", response_model=LeagueSchedule)
def season(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> LeagueSchedule:
    """The league beyond this week: the season, the table, the real games.

    Separate from `/week` because it answers a different question and
    costs requests the week does not need — nobody checking their lineup
    should wait on the whole season's fixtures.
    """
    return presenting.season(wiring.week(entry, provider).season(league_id))


@router.get("/outlook", response_model=Outlook)
def outlook(key: str, league_id: str, provider: Annotated[OutlookProvider, Capability(OutlookProvider)]) -> Outlook:
    """Your next few weeks as your roster stands, and a pickup for any that comes up short.

    Offered only where a competition can project them, as trades are, so
    one that cannot refuses rather than answering with no weeks.
    """
    return provider.weeks_ahead(league_id)


@router.get("/moves", response_model=list[LoggedMove])
def moves(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> list[LoggedMove]:
    """The moves the app suggested that you made, newest first: why each was suggested then, and how it has gone.

    How it has gone is there only where the competition can say what its players scored since.
    """
    made = wiring.log.made(entry.key, league_id) if wiring.log is not None else []
    return with_outcomes(made, provider, league_id) if isinstance(provider, OutcomeProvider) else made
