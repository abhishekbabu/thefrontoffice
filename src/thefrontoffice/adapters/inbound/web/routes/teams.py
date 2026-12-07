"""Everyone else in the league: their rosters, their needs, and their weeks ahead."""

from typing import Annotated

from fastapi import APIRouter, Query

from thefrontoffice.adapters.inbound.web.routes.deps import LEAGUE, Capability, CurrentWiring, Provider
from thefrontoffice.application import managers
from thefrontoffice.application.market_calls import as_form
from thefrontoffice.domain.models import ManagerProfiles, Outlook, PlayerCard, PlayerOrder, TeamNeeds, TeamRef
from thefrontoffice.domain.ports import MoveLogProvider, OutlookProvider, TeamNeedsProvider

router = APIRouter(prefix=LEAGUE)


@router.get("/teams", response_model=list[TeamRef])
def teams(key: str, league_id: str, provider: Provider) -> list[TeamRef]:
    """Everyone in the league, so their rosters can be opened."""
    return provider.teams(league_id)


@router.get("/teams/needs", response_model=list[TeamNeeds])
def team_needs(
    key: str, league_id: str, provider: Annotated[TeamNeedsProvider, Capability(TeamNeedsProvider)]
) -> list[TeamNeeds]:
    """Each team's needs, yours first: what it is short of, has to spare, and has coming back with no room."""
    return provider.team_needs(league_id)


@router.get("/teams/managers", response_model=ManagerProfiles)
def team_managers(
    key: str, league_id: str, provider: Annotated[MoveLogProvider, Capability(MoveLogProvider)]
) -> ManagerProfiles:
    """How each manager plays, from the season's moves, and what blind bids have won, where waivers take them."""
    return managers.profile(provider.move_log(league_id))


@router.get("/teams/{team_id}/roster", response_model=list[PlayerCard])
def team_roster(
    key: str,
    league_id: str,
    team_id: str,
    order: Annotated[PlayerOrder, Query()],
    wiring: CurrentWiring,
    provider: Provider,
) -> list[PlayerCard]:
    """Somebody else's squad, in the same columns as your own, ordered as yours is; calls said as form while the
    league takes no trades."""
    cards = provider.roster_of(league_id, team_id)
    return order.ordered(cards if wiring.trading(provider, league_id) else as_form(cards))


@router.get("/teams/{team_id}/outlook", response_model=Outlook)
def team_outlook(
    key: str, league_id: str, team_id: str, provider: Annotated[OutlookProvider, Capability(OutlookProvider)]
) -> Outlook:
    """Somebody else's next few weeks as their roster stands, as `/outlook` reads your own."""
    return provider.weeks_ahead(league_id, team_id)
