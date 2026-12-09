"""What the web adapter reads off the registry, free of any web framework.

The routes call these, and so can a test with no server running. Nothing here
builds a provider: what an entry can do is read off its provider's class, and
whether it is ready off its settings and a cheap readiness check.
"""

from pydantic import BaseModel

from thefrontoffice.adapters.inbound.remedies import ErrorBody
from thefrontoffice.application.capabilities import CAPABILITIES, GRADED
from thefrontoffice.wiring import CompetitionEntry


class Competition(BaseModel):
    """One registry entry as the picker sees it: who it is, what it can do, and whether it can be opened."""

    key: str
    """Identifies this entry in every route and picker: 'nba-yahoo'."""

    sport: str
    """The game itself — basketball, football, soccer — so the client can group
    the competitions that are the same sport under one heading."""

    competition: str
    """Which competition: 'nba', 'nfl', 'premier-league'."""

    platform: str
    label: str
    name: str
    """The competition without its platform, for wherever only one platform carries it."""

    week_word: str
    """What it calls a round, lowercase — 'week', or 'gameweek' in FPL — for the stepper and every week label."""

    # One flag per `CAPABILITIES` row that names one, filled from that table.
    judges_wire: bool
    """Whether its free agents can be judged — offered only where it is."""

    plans_weeks: bool
    """Whether its coming weeks can be projected."""

    plans_moves: bool
    """Whether its moves can be planned over several periods at once (`/planner`)."""

    browses_weeks: bool
    """Whether weeks other than the one being played can be opened."""

    browses_days: bool
    """Whether a week can be opened a day at a time, its lineups being set day by day."""

    draws_grid: bool
    """Whether every club's games over the league's lineup periods can be drawn as a schedule grid."""

    finds_trades: bool
    """Whether the trades worth offering can be found."""

    evaluates_offers: bool
    """Whether an offer received can be priced as a trade."""

    counters_offers: bool
    """Whether counters to an offer received can be found: an add-on asked, or a two-for-two."""

    shops_players: bool
    """Whether one of your players can be shopped: the trades giving him, with every team, each called as an offer."""

    logs_trades: bool
    """Whether the trades you made can be read back, with how each side has scored since."""
    forecasts: bool
    """Whether its weeks are forecast: what the accuracy page grades its chances on."""

    grades_calls: bool
    """Whether anything the accuracy page grades is read — forecast weeks, projections kept, trades made
    (`GRADED`) — so the page is offered only where one of its sections can have something in it."""

    reads_luck: bool
    """Whether the season played can be read for luck, all-play records and lineup efficiency."""

    reads_race: bool
    """Whether each team's playoff place can be said as what this week's results do to it: clinched, out, or open."""

    reads_needs: bool
    """Whether each team can be read for what it is short of, has to spare, and has coming back."""

    profiles_managers: bool
    """Whether the season's moves can be read whole, for how each manager plays and what blind bids have won."""

    searches_players: bool
    """Whether any player can be found by name, rostered or not: who a comparison adds."""

    reads_trends: bool
    """Whether players' shares of the game can be read over their last games against their season: Players' Trends."""

    refreshes: bool
    """Whether a league's kept platform reads can be dropped, so its pages read the platform again."""

    dates_reads: bool
    """Whether a league can say how current its pages are (`/freshness`): the banner above every page."""

    syncs: bool
    """Whether its platform can be read from a browser sync (`/api/platforms/{platform}/capture`), which
    then knows only the players the sync carried."""

    one_squad: bool
    """Whether every league is played with the same squad (FPL), so a player marked untouchable in one is in each."""

    configured: bool
    """Whether the credentials this competition needs are set."""

    requires: str

    blocked: ErrorBody | None = None
    """What stands in the way, as any failure is reported, so the client offers the same remedy.
    None where it can be opened — being configured is necessary, not sufficient."""


def competition(entry: CompetitionEntry) -> Competition:
    """An entry as the picker sees it, including why it cannot be opened.

    Offering something that will only fail on the next click is worse than
    greying it out and saying what is missing.
    """
    blocker = entry.blocker()
    return Competition(
        key=entry.key,
        sport=entry.sport,
        competition=entry.competition,
        platform=entry.platform,
        label=entry.label,
        name=entry.name,
        week_word=entry.week_word,
        **{capability.flag: entry.can(port) for port, capability in CAPABILITIES.items() if capability.flag},
        grades_calls=any(entry.can(port) for port in GRADED),
        syncs=entry.capture is not None,
        one_squad=entry.squad is not None,
        configured=entry.is_configured(),
        requires=entry.requires,
        blocked=ErrorBody.of(blocker, renewable=(entry.platform,) if entry.renewal else ()) if blocker else None,
    )
