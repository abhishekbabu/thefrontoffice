"""The season: the league beyond this week, and your weeks ahead."""

from typing import Annotated

from fastapi import APIRouter

from thefrontoffice.adapters.inbound import presenting
from thefrontoffice.adapters.inbound.web.routes.deps import LEAGUE, Capability, CurrentWiring, Entry, Provider
from thefrontoffice.application.decisions import with_outcomes
from thefrontoffice.application.planning import plan_moves
from thefrontoffice.domain.models import (
    Accuracy,
    Build,
    BuildBuys,
    BuildPlan,
    CategoryProfile,
    LeagueSchedule,
    LoggedMove,
    MovePlan,
    Outlook,
    PlayoffRace,
    SeasonLuck,
)
from thefrontoffice.domain.ports import (
    MovePlanProvider,
    OutcomeProvider,
    OutlookProvider,
    RaceProvider,
    SeasonResultsProvider,
)

router = APIRouter(prefix=LEAGUE)


@router.get("/season", response_model=LeagueSchedule)
def season(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> LeagueSchedule:
    """The league beyond this week: the season, the table, the real games.

    Separate from `/week` because it answers a different question and
    costs requests the week does not need — nobody checking their lineup
    should wait on the whole season's fixtures.
    """
    return presenting.season(wiring.week(entry, provider).season(league_id))


@router.get("/race", response_model=PlayoffRace | None)
def race(
    key: str,
    league_id: str,
    wiring: CurrentWiring,
    provider: Annotated[RaceProvider, Capability(RaceProvider)],
) -> PlayoffRace | None:
    """Every team's playoff race this week: what this week's results clinch or end, with the season's chances. Null
    once the regular season is over. Its own route: it plays the season out, which no other page waits on."""
    return wiring.race(provider).race(league_id)


@router.get("/outlook", response_model=Outlook)
def outlook(key: str, league_id: str, provider: Annotated[OutlookProvider, Capability(OutlookProvider)]) -> Outlook:
    """Your next few weeks as your roster stands, and a pickup for any that comes up short.

    Offered only where a competition can project them, as trades are, so
    one that cannot refuses rather than answering with no weeks.
    """
    return provider.weeks_ahead(league_id)


@router.get("/planner", response_model=MovePlan)
def planner(key: str, league_id: str, provider: Annotated[MovePlanProvider, Capability(MovePlanProvider)]) -> MovePlan:
    """The moves worth making over the periods ahead, when to make each, and when to keep a free one for later."""
    return plan_moves(provider.plan_inputs(league_id))


@router.get("/moves", response_model=list[LoggedMove])
def moves(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> list[LoggedMove]:
    """The moves the app suggested that you made, newest first: why each was suggested then, and how it has gone.

    How it has gone is there only where the competition can say what its players scored since.
    """
    made = wiring.log.made(entry.key, league_id) if wiring.log is not None else []
    return with_outcomes(made, provider, league_id) if isinstance(provider, OutcomeProvider) else made


@router.get("/season/profile", response_model=CategoryProfile)
def category_profile(
    key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider
) -> CategoryProfile:
    """Every settled week against every category, with each category's record; empty in a points league."""
    return wiring.build(entry, provider).profile(league_id)


@router.get("/build", response_model=BuildPlan)
def build(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> BuildPlan:
    """The categories punted, the builds the roster fits best, and what the chosen one changes; empty in a points
    league.

    Its own request: fitting reads the weeks left as the trades do, seconds the season page should not wait on.
    """
    return wiring.build(entry, provider).plan(league_id)


@router.put("/build", response_model=BuildPlan)
def choose_build(key: str, league_id: str, chosen: Build, wiring: CurrentWiring) -> BuildPlan:
    """Keep a build for the league, which the wire ranked by your needs and the trades are then priced under."""
    # Found here rather than by `Entry`: a dependency runs before the body is read, and a malformed one is a 422.
    entry = wiring.registry.by_key(key)
    return wiring.build(entry, entry.open()).choose(league_id, chosen)


@router.get("/build/buy", response_model=BuildBuys)
def build_buy(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> BuildBuys:
    """The trade the chosen build points to: the player it would sell, shopped under it. Its own request, a trade
    search being seconds; kept for the day."""
    return wiring.build(entry, provider).buys(league_id)


@router.get("/accuracy", response_model=Accuracy)
def accuracy(key: str, league_id: str, wiring: CurrentWiring, entry: Entry, provider: Provider) -> Accuracy:
    """How good the calls have been: each week's chance against its result, and each streamer and trade made
    against what followed. Only what was kept: a week forecast before keeping began is not in it."""
    return wiring.accuracy(entry, provider).accuracy(league_id)


@router.get("/luck", response_model=SeasonLuck)
def luck(
    key: str,
    league_id: str,
    wiring: CurrentWiring,
    provider: Annotated[SeasonResultsProvider, Capability(SeasonResultsProvider)],
) -> SeasonLuck:
    """The season played: your record against your all-play one, every team's luck, and your lineups against the
    best ones. Its own route: it reads every week played, which no other page waits on."""
    return wiring.luck(provider).luck(league_id)
