"""The registry's types and the `Wiring` every entry point is handed.

Plain types, naming no concrete implementation: `bootstrap` builds them, an
entry point reads them, and a test builds them from fakes.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cache

from thefrontoffice.application.accuracy import AccuracyEngine, ForecastLog
from thefrontoffice.application.asking import AskEngine
from thefrontoffice.application.builds import BuildEngine, Builds
from thefrontoffice.application.capabilities import CAPABILITIES
from thefrontoffice.application.counters import CounterOfferEngine
from thefrontoffice.application.decisions import DecisionLog
from thefrontoffice.application.forecasting import ForecastEngine
from thefrontoffice.application.inbox import InboxEngine, InboxSource
from thefrontoffice.application.items import ItemDecisions
from thefrontoffice.application.luck import LuckEngine
from thefrontoffice.application.market_calls import CallsSaid, MarketLog
from thefrontoffice.application.offers import EvaluateOfferEngine
from thefrontoffice.application.pins import LeaguePins
from thefrontoffice.application.plans import RosterPlans
from thefrontoffice.application.pricing import PriceCurves, PricedLeagues
from thefrontoffice.application.race import RaceEngine
from thefrontoffice.application.replays import Replays
from thefrontoffice.application.scouting import ScoutEngine
from thefrontoffice.application.season import MarketEngine, SeasonEngine
from thefrontoffice.application.shopping import ShopEngine
from thefrontoffice.application.trade_log import KeptVerdicts, ReviewTradesEngine
from thefrontoffice.application.trading import TradeEngine
from thefrontoffice.application.untouchables import BindingMarks, UntouchableMarks
from thefrontoffice.application.watching import WatchedLeagues
from thefrontoffice.application.watchlist import WatchedPlayers
from thefrontoffice.application.week import WeekEngine
from thefrontoffice.application.wire import WireEngine
from thefrontoffice.config.env_file import EnvFile
from thefrontoffice.config.settings import AppSettings, env_var
from thefrontoffice.domain.errors import FrontOfficeError, NotConfiguredError, UnknownCompetitionError, UnsupportedError
from thefrontoffice.domain.models import PerceivedMarket, PriceCurve
from thefrontoffice.domain.ports import (
    AccountLogin,
    AnalysisModel,
    AnswerStore,
    BrowserCapture,
    BuildStore,
    CategoryOddsProvider,
    ClaimWindowProvider,
    CompetitionProvider,
    ContextProvider,
    CounterProvider,
    ForecastProvider,
    LeaguePinStore,
    MoveBudgetProvider,
    OfferProvider,
    OfferWatchProvider,
    PerceivedMarketProvider,
    PlatformSync,
    PlayerListStore,
    ProjectionHistoryProvider,
    RaceProvider,
    ReplayStore,
    RosterPlanStore,
    SeasonProvider,
    SeasonResultsProvider,
    SessionRenewal,
    ShopProvider,
    SubjectProvider,
    TeamNeedsProvider,
    TradeLogProvider,
    TradeMarketProvider,
    TradeProvider,
    UntouchableStore,
    VerdictStore,
    WeekBrowsingProvider,
    WireProvider,
)


@dataclass(frozen=True)
class CompetitionEntry:
    """One competition on one platform: everything that identifies it, and how to build it.

    Keyed by that pair rather than by the sport. Two things make the sport too
    coarse to identify an entry: one competition runs on several platforms —
    the NBA on Yahoo and on Sleeper, separate accounts and separate leagues —
    and one sport has several competitions, so college football beside the NFL
    would collide on `football-sleeper` and quietly lose one of them.

    The only place a competition's identity lives: its provider carries none,
    and what it can do is read off which ports its provider's class implements
    rather than declared beside them, so the two cannot disagree.
    """

    sport: str
    """The game itself: 'basketball', 'football', 'soccer'. For grouping the
    competitions that are the same sport; never an identity on its own."""

    competition: str
    """Which competition: 'nba', 'nfl', 'premier-league'."""

    platform: str
    """Where these fantasy leagues live: 'yahoo', 'sleeper', 'fpl'."""

    label: str
    """Human name for pickers and headers: 'NBA (Yahoo)'. Never a key."""

    name: str
    """The competition alone, for where the platform goes without saying: 'NBA', 'Premier League'."""

    provider: Callable[[], type[CompetitionProvider]]
    """The provider's class, imported only when asked, so listing competitions loads no SDK."""

    build: Callable[[CompetitionEntry], CompetitionProvider]
    """Its provider, built from the entry's settings; called by `open`, once `needs` are all set."""

    settings: AppSettings
    """What it is configured and built from, read when asked, so a value saved in Settings counts at once."""

    needs: tuple[str, ...] | Callable[[], tuple[str, ...]]
    """The settings fields it cannot run without, by field name — or how to read
    them off the settings as they stand, where another setting decides.

    Whether it is configured and what the 'not configured' message asks for
    are both read off these, so the two cannot name different settings.
    """

    week_word: str = "week"
    """What the competition calls a round, lowercase: 'gameweek' in FPL. The pages say it wherever they name one."""

    login: Callable[[], AccountLogin] | None = None
    """Its platform's browser login, where it has one: offered under the platform's name."""

    capture: Callable[[], BrowserCapture] | None = None
    """Its platform's browser sync, where it can be read that way: offered under the platform's name."""

    renewal: SessionRenewal | None = None
    """Its platform's session cookie, renewed from the person's browser, where it is read that way and the browser
    can be: offered under the platform's name, and tried once when the platform refuses the cookie."""

    sync: Callable[[], PlatformSync | None] | None = None
    """Its platform brought up to date by the server itself, where the platform can be read unattended: built as
    the settings stand when asked, None where they say not to. Offered under the platform's name."""

    squad: Callable[[str], str] | None = None
    """The squad a league is played with, where one squad plays every league (FPL): what its untouchables are kept
    under, so one mark holds in each. None keeps them per league."""

    check_ready: Callable[[], None] = lambda: None
    """Raise if the competition is configured but cannot be used yet.

    Separate from `is_configured` because credentials being present and a
    competition being usable are different questions — Yahoo needs an
    authorization on top of them, and offering one that will only fail is
    worse than greying it out. Must stay cheap and non-interactive: it runs on
    every page load.
    """

    def needed(self) -> tuple[str, ...]:
        """The settings fields it needs as the settings stand now."""
        return self.needs() if callable(self.needs) else self.needs

    def is_configured(self) -> bool:
        """Whether every setting it needs is set."""
        return all(is_set(getattr(self.settings, field)) for field in self.needed())

    @property
    def requires(self) -> str:
        """What to put in .env to enable it, as the variables a user types: 'YAHOO_CLIENT_ID and YAHOO_CLIENT_SECRET'."""
        return " and ".join(env_var(field) for field in self.needed())

    @property
    def key(self) -> str:
        """What identifies this entry everywhere outside the registry, kept answers included.

        A competition alone is ambiguous once two platforms carry it, so every
        route, picker and stored scope uses the pair.
        """
        return f"{self.competition}-{self.platform}"

    def can(self, port: type[object]) -> bool:
        """Whether its provider implements `port`: read off the class, so nothing is built to ask."""
        return issubclass(self.provider(), port)

    def blocker(self) -> FrontOfficeError | None:
        """What stands between this machine and using it, or None where it is ready.

        Configured is necessary, not sufficient: Yahoo also needs a login. An
        unconfigured entry is never probed, because its readiness check may look
        for a token it has no reason to have yet.
        """
        if not self.is_configured():
            return NotConfiguredError(self.label, self.requires)
        try:
            self.check_ready()
        except FrontOfficeError as e:
            return e
        return None

    def open(self) -> CompetitionProvider:
        """Its provider, built — or why it cannot be, before anything is contacted.

        Raises:
            NotConfiguredError: this machine has no credentials for it.
        """
        if not self.is_configured():
            raise NotConfiguredError(self.label, self.requires)
        return self.build(self)

    def refusal(self, port: type[object]) -> UnsupportedError:
        """Why it cannot do what `port` offers, worded once in `CAPABILITIES`."""
        return UnsupportedError(self.label, CAPABILITIES[port].refusal)

    def open_as[P](self, port: type[P]) -> P:
        """Its provider, as the port a route needs — refused, unbuilt, where it has no such capability.

        Raises:
            UnsupportedError: its provider does not implement `port`.
            NotConfiguredError: this machine has no credentials for it.
        """
        if not self.can(port):
            raise self.refusal(port)
        return self.as_port(self.open(), port)

    def as_port[P](self, provider: CompetitionProvider, port: type[P]) -> P:
        """`provider`, already built, as the port a caller needs.

        Raises:
            UnsupportedError: it does not implement `port`.
        """
        if not isinstance(provider, port):
            raise self.refusal(port)
        return provider


@dataclass(frozen=True)
class Registry:
    """Every competition the app knows, configured on this machine or not."""

    entries: tuple[CompetitionEntry, ...]

    def find(self, token: str) -> CompetitionEntry:
        """The entry a token names, by key or by competition alone.

        Typing "nba" stays meaningful while only one platform carries it, and
        becomes the first of them once two do — which is why anything that has
        to be unambiguous, like a route, uses the key.

        Raises:
            UnknownCompetitionError: nothing goes by that name.
        """
        name = token.lower().lstrip("/")
        found = next(
            (e for e in self.entries if e.key == name),
            next((e for e in self.entries if e.competition == name), None),
        )
        if found is None:
            raise UnknownCompetitionError(token)
        return found

    def by_key(self, key: str) -> CompetitionEntry:
        """The entry `key` names exactly: what a route addresses, where a bare competition would be ambiguous.

        Raises:
            UnknownCompetitionError: no entry has that key.
        """
        found = next((e for e in self.entries if e.key == key), None)
        if found is None:
            raise UnknownCompetitionError(key)
        return found

    def configured(self) -> list[CompetitionEntry]:
        """Only the competitions this machine has credentials for."""
        return [entry for entry in self.entries if entry.is_configured()]

    def logins(self) -> dict[str, Callable[[], AccountLogin]]:
        """Each platform that logs in through a browser, by the platform's name in its entries."""
        return {entry.platform: entry.login for entry in self.entries if entry.login is not None}

    def captures(self) -> dict[str, Callable[[], BrowserCapture]]:
        """Each platform that can be read from a browser sync, by the platform's name in its entries."""
        return {entry.platform: entry.capture for entry in self.entries if entry.capture is not None}

    def syncs(self) -> dict[str, Callable[[], PlatformSync | None]]:
        """Each platform the server can bring up to date by itself, by the platform's name in its entries."""
        return {entry.platform: entry.sync for entry in self.entries if entry.sync is not None}

    def renewals(self) -> dict[str, SessionRenewal]:
        """Each platform whose session cookie can be renewed from the person's browser, by its name in its entries."""
        return {entry.platform: entry.renewal for entry in self.entries if entry.renewal is not None}


def is_set(value: object) -> bool:
    """Whether a setting holds a value: a blank one is as good as unset."""
    return value is not None and value != ""


@dataclass(frozen=True)
class Wiring:
    """Everything an entry point is handed: the competitions, and the engines over them.

    Built once per process by `wiring()`; a test builds one from fakes. The
    model is built per call, so a key saved in Settings counts at once, and
    so is each login, so a client id saved there does too.
    """

    registry: Registry
    model: Callable[[], AnalysisModel]
    answers: AnswerStore
    decisions: ItemDecisions
    untouchables: UntouchableStore
    """The players each league's manager marked untouchable, which every provider is built reading."""

    watchlists: PlayerListStore
    """The free agents each league's manager is watching, which the to-do list reads for a role opening."""

    league_pins: LeaguePinStore
    """The leagues the manager pinned, which head the landing page."""

    verdicts: VerdictStore
    """The calls on offers evaluated, per league, which the trade log reads its trades against."""

    plans: RosterPlanStore
    """The moves each league's manager planned for a later day, which the to-do list brings back on it."""

    builds: BuildStore
    """The build each league's manager chose, which every ranking reading categories takes."""

    logins: Mapping[str, Callable[[], AccountLogin]]
    """Each platform that logs in through a browser, by the platform's name in its entries."""

    captures: Mapping[str, Callable[[], BrowserCapture]]
    """Each platform that can be read from a browser sync, by the platform's name in its entries."""

    env: EnvFile
    """The configuration, as the Settings page reads and edits it."""

    renewals: Mapping[str, SessionRenewal] = field(default_factory=dict)
    """Each platform whose session cookie can be renewed from the person's browser, by the platform's name."""

    syncs: Mapping[str, Callable[[], PlatformSync | None]] = field(default_factory=dict)
    """Each platform the server brings up to date by itself, by the platform's name; None where it is not to now."""

    log: DecisionLog | None = None
    """The moves the app suggested that the manager made, per league; None keeps none."""

    forecasts: ForecastLog | None = None
    """Each league's chance of each week as first forecast, with its result; None keeps none."""

    replays: ReplayStore | None = None
    """Each league's finished weeks replayed after the fact; None replays none."""

    markets: MarketLog | None = None
    """Each league's calls on players' prices, as first made; None keeps none."""

    curves: PriceCurves | None = None
    """How names are priced, fit across every league that prices them; None keeps the hand-set curve."""

    def curve(self) -> Callable[[], PriceCurve] | None:
        """The fitted curve, for an engine pricing trades on names; None where nothing fits one."""
        return self.curves.curve if self.curves is not None else None

    def ai_available(self) -> bool:
        """Whether any model can be called at all.

        Read before offering anything that needs it. Without a key the app has
        no analysis to give, and the honest response is to not offer it — a
        button that explains why it cannot work is worse than no button.
        """
        return self.model().is_available

    def untouchable(self, entry: CompetitionEntry) -> UntouchableMarks:
        """One competition's untouchables, per league, as the page marks them."""
        return UntouchableMarks(self.untouchables, entry.key, entry.squad)

    def binding(self, entry: CompetitionEntry, provider: object) -> BindingMarks:
        """One competition's untouchables that bind a drop this week, per league (`BindingMarks`)."""
        return BindingMarks(self.untouchable(entry), provider)

    def plan(self, entry: CompetitionEntry, provider: CompetitionProvider) -> RosterPlans:
        """One competition's planned moves, per league, refusing a drop of any untouchable that binds, each filed as
        the provider's own move, read against its rosters for being void and against the decision log for done."""
        log = self.log
        return RosterPlans(
            self.plans,
            entry.key,
            self.binding(entry, provider),
            move=provider.roster_move(),
            rosters=provider,
            made=(lambda league_id: log.made(entry.key, league_id)) if log is not None else None,
        )

    def watchlist(self, entry: CompetitionEntry, provider: SubjectProvider | None = None) -> WatchedPlayers:
        """One competition's watchlists, per league; reading each watched player from `provider` where given."""
        return WatchedPlayers(self.watchlists, entry.key, provider)

    def scout(self, entry: CompetitionEntry, provider: ContextProvider) -> ScoutEngine:
        """A scouting engine wired to the model and the judgments kept on disk."""
        forecast = ForecastEngine(provider) if isinstance(provider, ForecastProvider) else None
        return ScoutEngine(provider, key=entry.key, ai=self.model(), answers=self.answers, forecast=forecast)

    def ask(self, entry: CompetitionEntry, provider: SubjectProvider) -> AskEngine:
        """Questions about one thing on screen, wired like the scouting engine."""
        return AskEngine(provider, key=entry.key, ai=self.model(), answers=self.answers)

    def wire(self, entry: CompetitionEntry, provider: WireProvider) -> WireEngine:
        """Calls on available players, wired to the model."""
        return WireEngine(provider, key=entry.key, ai=self.model(), answers=self.answers)

    def trade(self, provider: TradeProvider) -> TradeEngine:
        """A trade engine wired to the model."""
        return TradeEngine(provider, ai=self.model())

    def build_choices(self, entry: CompetitionEntry) -> Builds:
        """One competition's builds, per league."""
        return Builds(self.builds, entry.key)

    def build(self, entry: CompetitionEntry, provider: CompetitionProvider) -> BuildEngine:
        """A league's category profile and build: fitted on the weeks left where the competition projects them."""
        return BuildEngine(
            provider,
            builds=self.build_choices(entry),
            marks=self.untouchable(entry),
            odds=provider if isinstance(provider, CategoryOddsProvider) else None,
            needs=provider if isinstance(provider, TeamNeedsProvider) else None,
            shop=self.shop(entry, provider).shop if isinstance(provider, ShopProvider) else None,
            window=provider.trade_window if isinstance(provider, TradeMarketProvider) else None,
            answers=self.answers,
        )

    def market(self, entry: CompetitionEntry, provider: TradeMarketProvider) -> MarketEngine:
        """The trades worth offering, priced in playoff chance under the league's build. Needs no model."""
        return MarketEngine(provider, builds=self.build_choices(entry), curve=self.curve())

    def offers(self, entry: CompetitionEntry, provider: OfferProvider) -> EvaluateOfferEngine:
        """An offer received, priced like the trades worth offering, read against the league's untouchables."""
        return EvaluateOfferEngine(
            provider,
            marks=self.untouchable(entry),
            verdicts=self.kept_verdicts(entry),
            builds=self.build_choices(entry),
            curve=self.curve(),
        )

    def counters(self, entry: CompetitionEntry, provider: CounterProvider) -> CounterOfferEngine:
        """The counters to an offer, each pitched on its partner's needs where the competition reads them."""
        needs = provider.team_needs if isinstance(provider, TeamNeedsProvider) else lambda league_id: []
        return CounterOfferEngine(provider, needs=needs, builds=self.build_choices(entry), curve=self.curve())

    def trading(self, provider: object, league_id: str) -> bool:
        """Whether a league takes trades now: always, for a competition that reads no trade window."""
        return not isinstance(provider, TradeMarketProvider) or provider.trade_window(league_id).open

    def calls(self, provider: object, league_id: str) -> CallsSaid:
        """How every answer carrying a call on a player's price says it in `league_id`, by its trade window."""
        return CallsSaid(lambda: self.trading(provider, league_id))

    def shop(self, entry: CompetitionEntry, provider: ShopProvider) -> ShopEngine:
        """One of your players shopped, each target pitched on its team's needs where the competition reads them."""
        needs = provider.team_needs if isinstance(provider, TeamNeedsProvider) else lambda league_id: []
        return ShopEngine(
            provider, marks=self.untouchable(entry), needs=needs, builds=self.build_choices(entry), curve=self.curve()
        )

    def kept_verdicts(self, entry: CompetitionEntry) -> KeptVerdicts:
        """One competition's calls on offers, per league, as the trade log reads them back."""
        return KeptVerdicts(self.verdicts, entry.key)

    def trade_log(self, entry: CompetitionEntry, provider: TradeLogProvider) -> ReviewTradesEngine:
        """The trades you made, each beside the call on it as an offer."""
        return ReviewTradesEngine(provider, verdicts=self.kept_verdicts(entry))

    def luck(self, provider: SeasonResultsProvider) -> LuckEngine:
        """Luck and lineup efficiency over the season played. Needs no model."""
        return LuckEngine(provider)

    def race(self, provider: RaceProvider) -> RaceEngine:
        """The playoff race this week, each condition's chance read off the season's simulation where it has one."""
        return RaceEngine(provider, season=SeasonEngine(provider) if isinstance(provider, SeasonProvider) else None)

    def week(self, entry: CompetitionEntry, provider: CompetitionProvider) -> WeekEngine:
        """A competition's week, season and wire, with whichever generic engines it can feed."""
        return WeekEngine(
            provider,
            key=entry.key,
            decisions=self.decisions,
            answers=self.answers,
            forecast=ForecastEngine(provider) if isinstance(provider, ForecastProvider) else None,
            season=SeasonEngine(provider) if isinstance(provider, SeasonProvider) else None,
            budget=provider if isinstance(provider, MoveBudgetProvider) else None,
            claims=provider if isinstance(provider, ClaimWindowProvider) else None,
            plans=self.plan(entry, provider),
            watching=WatchedPlayers(self.watchlists, entry.key, provider, move=provider.roster_move()),
            log=self.log,
            needs=provider if isinstance(provider, TeamNeedsProvider) else None,
            builds=self.build_choices(entry),
            forecasts=self.forecasts if isinstance(provider, ForecastProvider) else None,
            trading=provider if isinstance(provider, TradeMarketProvider) else None,
            race=RaceEngine(provider) if isinstance(provider, RaceProvider) else None,
        )

    def accuracy(self, entry: CompetitionEntry, provider: CompetitionProvider) -> AccuracyEngine:
        """How good the calls have been in one competition's leagues: whichever records it keeps, graded."""
        return AccuracyEngine(
            key=entry.key,
            forecasts=self.forecasts if isinstance(provider, ForecastProvider) else None,
            weeks=provider if isinstance(provider, WeekBrowsingProvider) else None,
            log=self.log,
            trades=self.trade_log(entry, provider) if isinstance(provider, TradeLogProvider) else None,
            projections=provider if isinstance(provider, ProjectionHistoryProvider) else None,
            matchups=provider.matchup_input if isinstance(provider, ForecastProvider) else None,
            replays=Replays(self.replays, provider, entry.key)
            if self.replays is not None and isinstance(provider, ForecastProvider)
            else None,
            markets=self.markets,
            players=provider.player,
        )

    def inbox(self) -> InboxEngine:
        """Every competition ready to open, its leagues read for what needs the manager now.

        One that is not is left out rather than reported: the landing page already says what it lacks.
        """
        return InboxEngine(
            [self._inbox_source(entry) for entry in self.registry.entries if entry.blocker() is None],
            pins=self.pins(),
        )

    def pins(self) -> LeaguePins:
        """The leagues the manager pinned, across every competition."""
        return LeaguePins(self.league_pins)

    def _inbox_source(self, entry: CompetitionEntry) -> InboxSource:
        provider = cache(entry.open)
        return InboxSource(
            key=entry.key,
            leagues=lambda: provider().list_leagues(),
            to_do=lambda league_id: self.week(entry, provider()).to_do(league_id),
            untouchable=lambda league_id: self.binding(entry, provider()).of(league_id),
        )


def priced_leagues(registry: Registry) -> list[PricedLeagues]:
    """Every competition ready to open whose platform prices names (`PerceivedMarketProvider`), as the curve's fit
    reads its leagues: each opened once per fit."""
    return [
        _priced(entry) for entry in registry.entries if entry.can(PerceivedMarketProvider) and entry.blocker() is None
    ]


def _priced(entry: CompetitionEntry) -> PricedLeagues:
    provider = cache(entry.open)

    def perceived(league_id: str) -> PerceivedMarket | None:
        opened = provider()
        return opened.perceived_market(league_id) if isinstance(opened, PerceivedMarketProvider) else None

    return PricedLeagues(key=entry.key, leagues=lambda: provider().list_leagues(), perceived=perceived)


def watched_leagues(registry: Registry) -> list[WatchedLeagues]:
    """Every competition ready to open whose platform lists offers only while they wait (`OfferWatchProvider`), as
    the background watch reads its leagues: each opened once per round."""
    return [_watched(entry) for entry in registry.entries if entry.can(OfferWatchProvider) and entry.blocker() is None]


def _watched(entry: CompetitionEntry) -> WatchedLeagues:
    provider = cache(entry.open)

    def watch(league_id: str) -> int:
        opened = provider()
        return opened.watch_offers(league_id) if isinstance(opened, OfferWatchProvider) else 0

    return WatchedLeagues(key=entry.key, leagues=lambda: provider().list_leagues(), watch=watch)
