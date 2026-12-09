"""The interfaces the core depends on.

Ports live with the code that *uses* them, not with the code that implements
them. That is what keeps the dependency arrows pointing inward: the domain names
what it needs, and the adapters satisfy it. Nothing in this package imports an
adapter.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol, TypedDict, TypeVar, runtime_checkable

from pydantic import BaseModel

from thefrontoffice.domain.models import (
    Build,
    Capture,
    CapturePlan,
    CaptureReceipt,
    CaptureStatus,
    ClaimWindow,
    CompetitionContext,
    Freshness,
    ItemState,
    KeptForecast,
    KeptMarketCall,
    KeptVerdict,
    LeagueSchedule,
    LoggedMove,
    MatchupInput,
    MoveBudget,
    MoveLog,
    OddsCheck,
    OddsFit,
    OddsModel,
    Offer,
    Outcomes,
    Outlook,
    PerceivedMarket,
    PinnedLeague,
    PlanInputs,
    PlannedMove,
    PlayedMatchup,
    PlayerCard,
    PlayerDetail,
    PlayerPage,
    PlayerQuery,
    PlayerRef,
    PlayoffRun,
    ProjectedGame,
    Race,
    RangeSearch,
    Remembered,
    RenewedSession,
    ReplayedWeek,
    RosterMove,
    ScheduleGrid,
    SeasonInput,
    SeasonResults,
    Slate,
    Stat,
    Summary,
    TeamNeeds,
    TeamRef,
    TradeLog,
    TradeMarket,
    TradeProposal,
    TradeWindow,
    UsageTrends,
)

TModel = TypeVar("TModel", bound=BaseModel)


@dataclass(frozen=True)
class LeagueRef:
    """A league the user is in, in whatever platform the competition uses."""

    league_id: str
    name: str
    detail: str = ""
    """Anything worth showing beside the name — record, scoring format, team count."""

    url: str = ""
    """This league on its own platform. Reading it here is the whole app; the
    moves themselves are made there, so every view offers the way across.
    Empty where a platform has no addressable page for it."""

    public: bool = False
    """Open to anybody who joins, and played among strangers: routine beside a league played with people you know."""


class HistoryTurn(TypedDict):
    """One turn of a seeded conversation.

    Defined here rather than in the LLM adapter because the engines construct
    these when they seed a follow-up chat, and the port has to name the same
    shape the adapter accepts.
    """

    role: str
    parts: list[str]


class AnswerStore(Protocol):
    """Where every model answer is kept between requests, one per scope."""

    def latest(self, scope: str, schema: type[TModel]) -> Remembered[TModel] | None:
        """The last answer kept for `scope`, read as `schema`; None where there is none recent enough."""
        ...

    def save(self, scope: str, remembered: Remembered[TModel]) -> None: ...


class ItemStateStore(Protocol):
    """Where the manager's decisions about to-do items are kept, per league."""

    def states(self, scope: str) -> dict[str, ItemState]:
        """Every kept decision for `scope`, keyed by item key."""
        ...

    def save(self, scope: str, states: dict[str, ItemState]) -> None: ...


class MoveStore(Protocol):
    """Where the moves the app suggested are kept per league, pending and made alike."""

    def moves(self, scope: str) -> list[LoggedMove]:
        """Every move kept for `scope`, in the order saved; none where nothing is."""
        ...

    def save(self, scope: str, moves: list[LoggedMove]) -> None: ...


class PlayerListStore(Protocol):
    """Where a list of players the manager keeps is kept, per scope: those marked untouchable, those watched."""

    def player_ids(self, scope: str) -> list[str]:
        """Every player listed under `scope`, in the order listed; none where nobody is."""
        ...

    def save(self, scope: str, player_ids: list[str]) -> None: ...


class UntouchableStore(PlayerListStore, Protocol):
    """Where the players the manager marked untouchable are kept, per league."""


class VerdictStore(Protocol):
    """Where the calls on offers evaluated are kept, per league, for the trades they become."""

    def verdicts(self, scope: str) -> list[KeptVerdict]:
        """Every call kept under `scope`, oldest first; none where none is."""
        ...

    def save(self, scope: str, verdicts: list[KeptVerdict]) -> None: ...


class ForecastStore(Protocol):
    """Where each week's chance as first forecast is kept per league, with the week's result once settled."""

    def forecasts(self, scope: str) -> list[KeptForecast]:
        """Every week kept under `scope`, oldest first; none where none is."""
        ...

    def save(self, scope: str, forecasts: list[KeptForecast]) -> None: ...

    def scopes(self) -> list[str]:
        """Every scope anything was saved under, across competitions: what a pooled read goes through."""
        ...


class ReplayStore(Protocol):
    """Where each league's finished weeks, replayed after the fact, are kept: a week is replayed once."""

    def weeks(self, scope: str) -> list[ReplayedWeek]:
        """Every week kept under `scope`; none where none is."""
        ...

    def save(self, scope: str, weeks: list[ReplayedWeek]) -> None: ...


class MarketCallStore(Protocol):
    """Where each league's calls on players' prices are kept, as first made, with his figure weeks later."""

    def calls(self, scope: str) -> list[KeptMarketCall]:
        """Every call kept under `scope`, oldest first; none where none is."""
        ...

    def save(self, scope: str, calls: list[KeptMarketCall]) -> None: ...


class LeaguePinStore(Protocol):
    """Where the leagues the manager pinned are kept: one list across every competition."""

    def pinned(self) -> list[PinnedLeague]:
        """Every league pinned, in the order pinned; none where none is."""
        ...

    def save(self, leagues: list[PinnedLeague]) -> None: ...


class BuildStore(Protocol):
    """The build chosen for each league, by scope."""

    def build(self, scope: str) -> Build | None:
        """The build kept under `scope`; None where none is."""
        ...

    def save(self, scope: str, build: Build) -> None: ...


class RosterPlanStore(Protocol):
    """Where the moves each league's manager planned for a later day are kept."""

    def moves(self, scope: str) -> list[PlannedMove]:
        """Every move kept under `scope`, in the order planned; none where nothing is."""
        ...

    def save(self, scope: str, moves: list[PlannedMove]) -> None: ...


class BuildSource(Protocol):
    """The build each league's manager chose, which a provider weighs a category league's values under."""

    def of(self, league_id: str) -> Build:
        """The league's build; none punted where none was chosen."""
        ...


class UntouchableSource(Protocol):
    """The players one competition's manager marked untouchable, by league: what every drop, trade and
    transfer chooser leaves alone, and what the model is told not to suggest letting go."""

    def of(self, league_id: str) -> frozenset[str]:
        """The ids marked untouchable in `league_id`; none where nobody is."""
        ...


@dataclass(frozen=True)
class ChatReply:
    """One answer in a conversation: never empty — a model that said nothing
    is an `AIResponseError` from the adapter, not a reply to check for."""

    text: str


class ChatSession(Protocol):
    """An open conversation, for follow-up questions about a finished report."""

    def send_message(self, message: str) -> ChatReply:
        """The model's answer to `message`.

        Raises:
            AIResponseError: the model answered with nothing.
        """
        ...


class AnalysisModel(Protocol):
    """The language model the engines talk to.

    Named as a capability rather than a vendor so the core never imports
    one. Swapping models, or standing one up in a test, means satisfying this
    and nothing else. A strong model analyses and a fast one parses: which is
    which is the adapter's, and the method says which job it is.
    """

    @property
    def is_available(self) -> bool:
        """Whether a call can be made at all — read before offering anything that needs one."""
        ...

    def generate_structured(self, prompt: str, schema: type[TModel]) -> TModel:
        """An analysis of `prompt`, by the strong model, validated against `schema`."""
        ...

    def structure_text(self, text: str, schema: type[TModel], instruction: str) -> TModel:
        """`text` put into `schema` by the fast model, as `instruction` says."""
        ...

    def start_chat(self, initial_history: list[HistoryTurn] | None = None, enable_search: bool = False) -> ChatSession:
        """Open a conversation, optionally seeded with prior turns."""
        ...


class ContextProvider(Protocol):
    """A competition as the scouting engine sees it: the week's context.

    Split out because that is all reading a week needs, and an engine that
    asks for the whole provider makes every test of it fake one. What the
    competition is called, and what it is keyed by, is its registry entry's.
    """

    def build_context(self, league_id: str) -> CompetitionContext:
        """Gather this league's state and render the scouting prompt.

        Raises:
            FrontOfficeError: the league or the user's team within it is missing.
        """
        ...


class LeagueProvider(Protocol):
    """A competition's league beyond the week: its season, and the players nobody holds.

    Both the week engine and a conversation about what is on screen read
    these, so each port that needs them extends this one rather than
    declaring them again.
    """

    def schedule(self, league_id: str) -> LeagueSchedule:
        """The league beyond this week: the season, the table, the real games.

        Separate from `summary` because it is a different question asked at a
        different time — how the season is going, rather than what to do about
        Sunday — and it costs requests that the week does not need.

        Every section is optional. A platform that has no transaction feed
        returns none rather than an empty promise.

        Raises:
            FrontOfficeError: the league or the user's team within it is missing.
        """
        ...

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        """One window onto the players nobody in this league has, best first.

        The other half of a roster: what you hold is only half the question,
        and the half that changes is what is still out there. Columns are the
        competition's own, exactly as `roster` returns them, so one table renders
        both.

        A page rather than a list because a football pool is four thousand
        players — which also means the ordering has to happen here, where the
        whole list is, rather than in a client holding fifty rows of it.

        Raises:
            FrontOfficeError: the league or the user's team within it is missing.
        """
        ...


class SubjectProvider(ContextProvider, LeagueProvider, Protocol):
    """A competition as a conversation about what is on screen sees it: its pages, and its players.

    What the ask engine reads to brief a conversation on a to-do item, a
    player or a page, and no more, for the same reason `ContextProvider` exists.
    """

    def roster(self, league_id: str) -> list[PlayerCard]:
        """The user's roster, one card per player, for a team view.

        Cheaper than build_context — a roster listing should not pull a waiver
        pool — and richer than a lineup, which shows only what a week turns on.
        """
        ...

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        """Everything worth knowing about one player.

        Raises:
            PlayerNotFoundError: nothing in this league has that identifier.
        """
        ...


class WeekProvider(LeagueProvider, Protocol):
    """A competition as the week engine reads it: its week, its season, and its wire.

    Split out for the reason `ContextProvider` is: that is all putting the
    week together needs, and an engine that asks for the whole provider makes
    every test of it fake one.
    """

    def summary(self, league_id: str) -> Summary:
        """Where this team stands, without producing an analysis.

        The same figures a finished report carries in its header, available
        before one is asked for — a page that shows nothing until a model has
        been called is empty for the whole time it takes to call one, and every
        number here is already known.

        Cheaper than build_context: no candidate pool, no market, no model.

        Raises:
            FrontOfficeError: the league or the user's team within it is missing.
        """
        ...


@runtime_checkable
class CompetitionProvider(SubjectProvider, WeekProvider, Protocol):
    """One competition on one platform.

    A competition rather than a sport, because that is what a fantasy game is
    played over: the NBA, the NFL, the Premier League. Everything beyond this
    — trades, the wire, a simulated week — is a port of its own, and what a
    competition can do is read off which of them its provider implements.
    """

    def list_leagues(self) -> list[LeagueRef]:
        """Every league this user plays in for the current season.

        Raises:
            FrontOfficeError: the platform is unreachable or unconfigured.
        """
        ...

    def teams(self, league_id: str) -> list[TeamRef]:
        """Everyone in the league, so their rosters can be opened.

        Raises:
            FrontOfficeError: the league is missing.
        """
        ...

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        """Somebody else's squad, in the same columns as your own.

        Raises:
            TeamNotFoundError: no team in this league has that identifier.
        """
        ...

    def roster_move(self) -> RosterMove:
        """How this competition brings a player in: 'waiver' for an add or claim, 'transfer' against the market.

        What a move planned or flagged outside the provider is filed as, so the to-do list files it as the
        provider's own items are.
        """
        ...


@runtime_checkable
class TradeProvider(Protocol):
    """A competition that can also evaluate trades.

    Separate from CompetitionProvider because trade support arrives per
    competition: a provider can scout without yet being able to price a trade.
    """

    def build_trade_context(self, league_id: str, proposal: TradeProposal) -> CompetitionContext:
        """Resolve both sides of the trade and render the evaluation prompt.

        Raises:
            PlayerNotFoundError: a named player could not be resolved. Silently
                dropping one would evaluate a different trade than was asked.
        """
        ...


@runtime_checkable
class WireProvider(Protocol):
    """A competition that can have its available players judged.

    Separate from CompetitionProvider for the reason TradeProvider is: the
    capability arrives per competition.
    """

    def build_wire_context(self, league_id: str, player_ids: list[str]) -> CompetitionContext:
        """Render the prompt asking for one call per listed available player.

        Each player's `targets` line depends on him and the league alone, never
        on which other players are listed beside him: a call is kept against
        the line it was asked with, and checked against the line a later
        request — for a different page of players — renders.

        Raises:
            PlayerNotFoundError: an id is not an available player here.
        """
        ...


@runtime_checkable
class ForecastProvider(Protocol):
    """A competition whose matchup can be simulated.

    It supplies the inputs — each player's range, whether he plays, what is
    already on the board, which lineup moves to price — and the generic
    engine does the rest, so a new competition is a provider, not a new engine.
    """

    def matchup_input(self, league_id: str, candidates: Sequence[str] = ()) -> MatchupInput | None:
        """This week's matchup, ready to simulate; None where there is no opponent.

        With `candidates` — players on nobody's roster — the moves are instead
        every legal start of each of them, so the wire can be priced like the bench.
        """
        ...

    def played_weeks(self, league_id: str) -> list[int]:
        """The weeks already played that `played_matchups` can rebuild, oldest first."""
        ...

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        """Every matchup of a week already played, as it stood before kickoff, with the result.

        Args:
            settings: searched settings to range players under in place of the provider's own —
                only ever given to a `RangeTuningProvider`, by the search over them.
        """
        ...


@runtime_checkable
class RangeTuningProvider(ForecastProvider, Protocol):
    """A competition whose players' ranges are drawn with settings that can be tuned on weeks already played."""

    def range_search(self) -> RangeSearch:
        """The settings worth searching, as the app runs with them and the values to try."""
        ...

    def ranged_games(
        self, league_id: str, weeks: Sequence[int], candidates: Sequence[Mapping[str, float]]
    ) -> list[list[tuple[Outcomes, float]]]:
        """Every player-game of `weeks`, ranged under each candidate's settings, with what he scored.

        One list per candidate, in order: each overrides the searched settings it names.
        """
        ...


@runtime_checkable
class OutlookProvider(Protocol):
    """A competition whose coming weeks can be projected, so a short one is seen in time.

    Separate from CompetitionProvider for the reason TradeProvider is: the
    capability arrives per competition.
    """

    def weeks_ahead(self, league_id: str, team_id: str = "") -> Outlook:
        """The next few weeks of one roster, yours where `team_id` is empty, soonest first;
        none once the season has no weeks left.

        Raises:
            TeamNotFoundError: no team in the league has that id.
        """
        ...


@runtime_checkable
class OutcomeProvider(Protocol):
    """A competition that can say what its players have scored over the rounds since a move was made."""

    def scored_since(self, league_id: str, player_ids: Sequence[str], week: int) -> dict[str, Stat]:
        """What each player has scored from `week` on, in the league's own scoring: '38.4 pts in 3 games'.

        A player with nothing played since is absent rather than at nought.
        """
        ...


@runtime_checkable
class WeekBrowsingProvider(Protocol):
    """A competition whose other weeks can be opened: one played, as it finished; one to come, as it projects.

    Separate from WeekProvider for the reason OutlookProvider is: the capability
    arrives per competition, and one without it shows only the week being played.
    """

    def week_of(self, league_id: str, week: int) -> Summary:
        """Any week of the season, in the same shape as the week being played.

        Carries no to-do list: what to do is only ever about the week being
        played, which `WeekProvider.summary` answers.

        Raises:
            NotFoundError: the season has no such week.
        """
        ...

    def games_of(self, league_id: str, week: int) -> Slate:
        """The real games a week of the season is made of, the week being played included, and its byes.

        Raises:
            NotFoundError: the season has no such week.
        """
        ...


@runtime_checkable
class ProjectionHistoryProvider(Protocol):
    """A competition that keeps its projections from before each game, and can set your players' games beside them.

    What the accuracy page reads its projection error from; one without it leaves that out.
    """

    def projected_games(self, league_id: str) -> tuple[str, list[ProjectedGame]]:
        """Whose projections they are ('Sleeper'), and each game your players have played this season beside what
        it projected for him, where it projected anything."""
        ...


@runtime_checkable
class DayForecastProvider(Protocol):
    """A competition whose week, set day by day, can be simulated as it stood entering one of its days.

    What a day of the week reads its chances from: a weekly matchup is won on the week's totals, so a day's chances
    are the week's, conditioned on everything before that day.
    """

    def day_matchup(self, league_id: str, day: date) -> MatchupInput | None:
        """The week being played as it stood entering `day`, ready to simulate: the totals through the day before,
        and every game from `day` to the week's end. None for a day outside it, or where it cannot be rebuilt.

        Raises:
            UnsupportedError: the league scores something the simulation cannot build.
            PlatformError: a read it needs would not load.
        """
        ...


@runtime_checkable
class DayBrowsingProvider(Protocol):
    """A competition whose lineups are set day by day, so a week can be opened one day at a time.

    Separate from WeekBrowsingProvider: a weekly lineup has no day to open.
    """

    def day_of(self, league_id: str, week: int, day: date | None = None) -> Summary:
        """One day of a week, both sides as slotted on it: each player's line from it, or what is projected of
        him where it is still to come, and the day's totals. With no `day`, today where the week holds it,
        else its first.

        Raises:
            NotFoundError: the season has no such week, or the week no such day.
        """
        ...


@runtime_checkable
class ScheduleGridProvider(Protocol):
    """A competition that can draw its schedule grid: every club's games over the league's lineup periods."""

    def schedule_grid(self, league_id: str, week: int | None = None) -> ScheduleGrid:
        """The grid from `week` (the one being played without one): that week's days where lineups are set
        daily, else the weeks or gameweeks from it ahead.

        Raises:
            NotFoundError: the season has no such week.
            PlatformError: the schedule would not load.
        """
        ...


@runtime_checkable
class ClaimWindowProvider(Protocol):
    """A competition with waivers: a player on them is claimed, not added, and is yours only once the claim clears."""

    def claim_windows(self, league_id: str, player_ids: Sequence[str]) -> list[ClaimWindow]:
        """The window of each of `player_ids` a claim must wait on; none for a player added at once.

        Raises:
            FrontOfficeError: the league is missing.
        """
        ...


@runtime_checkable
class MovePlanProvider(Protocol):
    """A competition whose moves can be planned over several periods at once: transfers over gameweeks, adds over weeks.

    It hands over the moves worth considering with what each adds per period, the free moves and how they
    come back, and its boosts; the generic search (`application/planning.py`) schedules them.
    """

    def plan_inputs(self, league_id: str) -> PlanInputs:
        """The periods ahead, the moves on offer and the allowance; no periods once the season has none left.

        Raises:
            FrontOfficeError: the league or the user's team within it is missing.
        """
        ...


@runtime_checkable
class MoveBudgetProvider(Protocol):
    """A competition whose league rations moves — adds a week, a waiver budget, free transfers — and says what is left.

    Separate from WeekProvider for the reason OutlookProvider is: the capability arrives per competition.
    """

    def move_budget(self, league_id: str) -> list[MoveBudget]:
        """Each ration on the manager's moves this period, as it stands; none where the league rations none.

        Raises:
            FrontOfficeError: the league or the user's team within it is missing.
        """
        ...


@runtime_checkable
class PlayerSearchProvider(Protocol):
    """A competition whose players can be found by name, rostered or not: who a comparison adds."""

    def search_players(self, league_id: str, text: str, limit: int = 10) -> list[PlayerRef]:
        """Players whose name holds `text`, best known first; none where nobody matches."""
        ...


@runtime_checkable
class LeagueRefreshProvider(Protocol):
    """A competition whose kept platform reads of one league can be dropped, so the next page asks again.

    The reads are kept for as long as each platform's answer usually holds,
    which is too long right after the manager makes a move or a week turns over.
    """

    def refresh(self, league_id: str) -> int:
        """Drop what is kept of `league_id` that a move or a new week changes; how many reads went.

        Raises:
            CacheUnwritableError: they could not be dropped.
        """
        ...


@runtime_checkable
class MarkBindingProvider(Protocol):
    """A competition whose untouchable marks stop binding a drop some weeks: a redraft league's playoffs, when no
    season is left to keep a player for. Without it every mark binds every week."""

    def binding(self, league_id: str, marks: frozenset[str]) -> frozenset[str]:
        """Which of `marks` bind a drop in `league_id` this week; the marks stay kept either way."""
        ...


@runtime_checkable
class FreshnessProvider(Protocol):
    """A competition that can say how current one league's reads are: the banner every page carries."""

    def freshness(self, league_id: str) -> Freshness:
        """When the platform last said what `league_id`'s pages show, how it is read, and how much is stale.

        Cheap and contacting nothing: read from what is kept, on every page.
        """
        ...


@runtime_checkable
class PlayerTabProvider(Protocol):
    """A competition whose player drawer reads some tabs only when they are opened (`PlayerDetail.deferred`)."""

    def player_tab(self, league_id: str, player_id: str, tab: str) -> PlayerDetail:
        """One deferred tab of a player's drawer: who he is, and only that tab's sections.

        Raises:
            PlayerNotFoundError: nothing in this league has that identifier.
            NotFoundError: the drawer defers no tab of that name.
        """
        ...


@runtime_checkable
class SeasonProvider(Protocol):
    """A competition whose regular season can be simulated to its end.

    Records, the fixtures left, and how each team is expected to score in
    each of them; the generic engine plays it out and counts playoff places.
    """

    def season_input(self, league_id: str) -> SeasonInput | None:
        """The rest of the regular season; None where it is over or has no playoffs to reach."""
        ...


@runtime_checkable
class RaceProvider(Protocol):
    """A competition whose regular season ends in playoff places a table can clinch: the playoff race.

    The table, the head-to-heads left and the places; whether a team has clinched
    one or is out of it is settled from them generically (`application/race.py`).
    """

    def race(self, league_id: str) -> Race | None:
        """The race as this week stands; None where the regular season is over or has no playoffs to reach.

        Raises:
            PlatformError: the table or the weeks left would not load.
        """
        ...


@runtime_checkable
class SeasonResultsProvider(Protocol):
    """A competition whose weeks already played can be read for every team's score, and yours for its lineups.

    What luck and lineup efficiency are computed from (`application/luck.py`): the
    all-play record needs every team's week, not only yours.
    """

    def season_results(self, league_id: str) -> SeasonResults:
        """Every regular-season week settled so far, each team's score in it, and your lineups where they can be
        read against the best each could have been.

        Raises:
            PlatformError: the weeks would not load.
        """
        ...


@runtime_checkable
class PlayoffScheduleProvider(Protocol):
    """A competition with fantasy playoff periods, whose players' schedules over them can be read.

    What a stash, a defense or a deadline trade is for: games and their softness in the weeks that decide
    the title, not this one. A competition without playoffs, or without a schedule to read, lacks it.
    """

    def playoff_runs(self, league_id: str, player_ids: Sequence[str]) -> dict[str, PlayoffRun]:
        """Each player's run over the playoff periods left, by id; none for one with no period left or no club."""
        ...


@runtime_checkable
class TradeMarketProvider(Protocol):
    """A competition whose trades can be found and priced in playoff chance.

    Apart from SeasonProvider because finding trades is a capability of its
    own: a competition can simulate its season without knowing which trades
    make sense, which is a question of its lineups and positions.
    """

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        """The season with the trades worth trying, your weeks measured without the categories `build` punts; None
        past the deadline or where there is no season to play."""
        ...

    def trade_window(self, league_id: str) -> TradeWindow:
        """Whether the league takes trades now, and why not: read from its settings and calendar alone, without
        pricing anything, so a page can ask before it offers a trade."""
        ...


@runtime_checkable
class PerceivedMarketProvider(Protocol):
    """A competition whose platform publishes how its managers see players — draft position, its own ranking, the
    season's — and the trades they completed: what the curve pricing names is fit on, across every league.

    Apart from TradeMarketProvider because the fit reads every league, and a league's names are read without
    searching its trades.
    """

    def perceived_market(self, league_id: str) -> PerceivedMarket | None:
        """Each player's perceived rank today, the league's completed trades each with the ranks of its own day, and
        its auction draft's prices where it held one; None where the platform's figures would not load."""
        ...


@runtime_checkable
class OfferWatchProvider(Protocol):
    """A competition whose platform lists the trade offers waiting on your team only while they wait: looked at in the
    background (`application.watching.OfferWatch`), so an offer is seen before it goes and what became of it — a
    counter, a lapse — is read whether or not the app was opened meanwhile."""

    def watch_offers(self, league_id: str) -> int:
        """Record the offers waiting on your team in the league now, settling any gone since; how many still wait.

        Raises:
            PlatformError: the league's offers or moves would not load.
        """
        ...


@runtime_checkable
class OfferProvider(Protocol):
    """A competition whose trades can be priced as offered: an offer received is weighed as a trade found would be.

    Apart from TradeMarketProvider because pricing one trade asks nothing of the search: no worth to match, no
    gain to clear — the other manager already chose the players.
    """

    def offer_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        """The season, with `offer` priced as its only option, your weeks measured as `trade_market` measures them; None past the deadline or with no season to play.

        Raises:
            TeamNotFoundError: no team in the league has the offer's team id.
            PlayerNotFoundError: a player it names is not on the side it names him on.
        """
        ...


@runtime_checkable
class TradeLogProvider(Protocol):
    """A competition whose trades made can be read back from the league, with how each side has scored since."""

    def trades_made(self, league_id: str) -> TradeLog:
        """Every trade your team made this season, newest first, each side's scoring since; no verdicts, which the
        engine adds."""
        ...


@runtime_checkable
class MoveLogProvider(Protocol):
    """A competition whose season of league moves can be read whole: what each manager's profile is counted from."""

    def move_log(self, league_id: str) -> MoveLog:
        """Every completed move in the league this season, dated where the platform dates it, with every team."""
        ...


@runtime_checkable
class CounterProvider(Protocol):
    """A competition whose offers received can be countered: the same trade with an add-on asked, or a two-for-two.

    Apart from OfferProvider because a counter is searched for — every add-on and swap on the offer's two
    rosters — where an offer is only priced.
    """

    def counter_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        """The season, with the counters to `offer` both sides gain on as its options, none giving an untouchable,
        your weeks measured as `trade_market` measures them;
        None past the deadline or with no season to play.

        Raises:
            TeamNotFoundError: no team in the league has the offer's team id.
            PlayerNotFoundError: a player it names is not on the side it names him on.
        """
        ...


@runtime_checkable
class ShopProvider(Protocol):
    """A competition whose player can be shopped: every trade giving him that your weeks come out ahead on.

    Apart from TradeMarketProvider because it searches one player's trades with every team, or one team, and
    prices each as an offer is — with what it does to each category — where the market searches every trade.
    """

    def shop_market(
        self, league_id: str, player_id: str, team_id: str | None = None, build: Build | None = None
    ) -> TradeMarket | None:
        """The season, with the trades giving `player_id` as its options, best for you first, your weeks measured as
        `trade_market` measures them, each saying how it
        moves the other side's margins; with `team_id`, only that team's. None past the deadline or with no season
        to play.

        Raises:
            TeamNotFoundError: `team_id` names no other team in the league.
            PlayerNotFoundError: `player_id` is not on your roster.
        """
        ...


@runtime_checkable
class CategoryOddsProvider(Protocol):
    """A category league whose weeks left can be projected category by category: what a build's fit is read from.

    Where a competition lacks it, or a league has no weeks left to project, a build's fit is read from the season
    so far instead (`CategoryProfile.chances`).
    """

    def category_odds(self, league_id: str) -> dict[str, float]:
        """Your chance of taking each category in a regular-season week left, by the league's name, in its order;
        empty in a points league, and with no regular-season week left to project."""
        ...


@runtime_checkable
class TeamNeedsProvider(Protocol):
    """A competition whose teams can be read for what each is short of: the pitch a trade is made on."""

    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        """Every team's needs against the rest of the league, yours first."""
        ...


@runtime_checkable
class UsageTrendProvider(Protocol):
    """A competition whose players' shares of the game can be read game by game: minutes, snaps, touches."""

    def usage_trends(self, league_id: str) -> UsageTrends:
        """Your players' trends, and the biggest rising roles on the wire and on the league's other rosters."""
        ...


@runtime_checkable
class OddsTuning(Protocol):
    """The spreads a category league's odds are priced with, fitted to a season already played and checked on
    seasons played — read from box scores alone, so it needs no league of the account's own."""

    def seasons(self) -> tuple[str, str]:
        """The season finished last, to fit on, and the one being played, to check the fit on as well."""
        ...

    def fit_odds(self, season: str) -> OddsFit:
        """How far rostered-calibre players' weeks of `season` strayed from what their games projected.

        Raises:
            NotFoundError: the season has no week to fit on.
        """
        ...

    def check_odds(self, season: str, model: OddsModel) -> OddsCheck:
        """How the spreads `model` names called the categories and weeks of leagues dealt from `season`.

        Raises:
            NotFoundError: the season has no week to check on.
        """
        ...


class AccountLogin(Protocol):
    """A platform account this machine authorizes interactively, in a browser."""

    def has_token(self) -> bool:
        """Whether a token is kept from an earlier login — not whether it still permits anything."""
        ...

    def login(self, force: bool = False) -> None:
        """Run the handshake; with `force`, even where a token is already kept."""
        ...

    def verify(self) -> None:
        """Confirm the grant permits a read, raising where it does not."""
        ...


class SessionRenewal(Protocol):
    """A platform read with the person's session cookie, which can take a fresh one from their browser."""

    def renew(self) -> RenewedSession:
        """Read the session the browser holds now and save it as the platform's credential, returning no value.

        Raises:
            PlatformUnavailableError: the browser could not be read.
            SessionExpiredError: the browser is not signed in to the platform.
        """
        ...


class BrowserCapture(Protocol):
    """A platform read from what a script on its own pages fetched with the person's session.

    The app plans what it needs, the browser fetches it and hands the bodies
    over, and the app stores them where its reader looks. Nothing of the
    session crosses: no cookie and no token, only response bodies.
    """

    def plan(self, leagues: Sequence[str]) -> CapturePlan:
        """What to fetch next: the account's league lists, and everything `leagues` needs that can be planned yet."""
        ...

    def ingest(self, capture: Capture) -> CaptureReceipt:
        """Store each response the app asked for, before answering — the hand-over is the only copy.

        Raises:
            InvalidRequestError: the browser was not signed in when it fetched them.
        """
        ...

    def status(self) -> CaptureStatus:
        """When the capture last stored anything, and which leagues it holds."""
        ...


class PlatformSync(Protocol):
    """A platform the server brings up to date by itself: what its pages would find stale, fetched ahead of them.

    Only where the server can read the platform unattended; a platform read from
    the person's browser cannot be, and its pages say a sync is needed instead.
    """

    @property
    def every(self) -> timedelta:
        """How long after one sync the next is due."""
        ...

    def sync(self, leagues: Sequence[str] = ()) -> int:
        """Fetch again every read of `leagues`, every league where empty, held past the time it stays fresh; how
        many were stored.

        Raises:
            SessionExpiredError: the platform refused the session, so nothing more can be fetched.
        """
        ...
