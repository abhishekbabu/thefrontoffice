"""The composition root: the one module that names concrete implementations.

Registers the competitions and wires engines to a model, and hands every entry
point the result as one `Wiring` (the types live in `wiring`; this module only
assembles them). Everything else works against ports.

Every builder takes the settings it reads, so a test hands it its own rather
than patching the process's; an entry point that names none gets the
process's, which a save in Settings refreshes in place.

Each entry names the settings it cannot run without, and whether it is
configured and what the "not configured" message asks for are both read off
them. That gate decides whether a platform is built at all: a user who does
not play a competition never has its provider built, nor a readiness check
look for a login they have no reason to have.
"""

import functools
import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from thefrontoffice.application.accuracy import ForecastLog
from thefrontoffice.application.builds import Builds
from thefrontoffice.application.decisions import DecisionLog
from thefrontoffice.application.items import ItemDecisions
from thefrontoffice.application.market_calls import MarketLog
from thefrontoffice.application.pricing import PriceCurves
from thefrontoffice.application.untouchables import UntouchableMarks
from thefrontoffice.application.watching import OfferWatch
from thefrontoffice.config.env_file import EnvFile
from thefrontoffice.config.settings import PROJECT_ROOT, AppSettings
from thefrontoffice.config.settings import settings as process_settings
from thefrontoffice.domain.errors import NotConfiguredError
from thefrontoffice.domain.ports import OddsTuning, PlatformSync, SessionRenewal
from thefrontoffice.wiring import CompetitionEntry, Registry, Wiring, is_set, priced_leagues, watched_leagues

if TYPE_CHECKING:
    from thefrontoffice.adapters.outbound.cache import DiskCache
    from thefrontoffice.adapters.outbound.competitions.nba.yahoo import YahooNBAProvider
    from thefrontoffice.adapters.outbound.competitions.nfl.sleeper import SleeperNFLProvider
    from thefrontoffice.adapters.outbound.competitions.premier_league.fpl import FPLProvider
    from thefrontoffice.adapters.outbound.llm.routing import Cooldowns, RoutedModel
    from thefrontoffice.adapters.outbound.platforms.espn.client import ESPNClient
    from thefrontoffice.adapters.outbound.platforms.fpl.client import FPLClient
    from thefrontoffice.adapters.outbound.platforms.retry import RetryPolicy
    from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperClient
    from thefrontoffice.adapters.outbound.platforms.yahoo.auth import YahooAuth
    from thefrontoffice.adapters.outbound.platforms.yahoo.budget import Breaker, Budget, Refresher
    from thefrontoffice.adapters.outbound.platforms.yahoo.capture import YahooCapture
    from thefrontoffice.adapters.outbound.platforms.yahoo.client import Parsed
    from thefrontoffice.adapters.outbound.platforms.yahoo.paths import ScoreboardPace
    from thefrontoffice.adapters.outbound.platforms.yahoo.session import Renewals, SessionResponses, SessionState
    from thefrontoffice.adapters.outbound.storage.answers import DiskAnswerStore
    from thefrontoffice.adapters.outbound.storage.builds import DiskBuildStore
    from thefrontoffice.adapters.outbound.storage.days import DiskDayLog
    from thefrontoffice.adapters.outbound.storage.forecasts import DiskReplayStore
    from thefrontoffice.adapters.outbound.storage.offers import DiskOfferLog
    from thefrontoffice.adapters.outbound.storage.pins import DiskLeaguePinStore
    from thefrontoffice.adapters.outbound.storage.plans import DiskPlanStore
    from thefrontoffice.adapters.outbound.storage.player_lists import DiskPlayerListStore
    from thefrontoffice.adapters.outbound.storage.projections import DiskGameProjectionLog, DiskProjectionLog
    from thefrontoffice.adapters.outbound.storage.ranks import DiskRankLog
    from thefrontoffice.adapters.outbound.storage.reserves import DiskReserveLog
    from thefrontoffice.adapters.outbound.storage.starters import DiskStarterLog
    from thefrontoffice.adapters.outbound.storage.verdicts import DiskVerdictStore

logger = logging.getLogger(__name__)


# ── platform transport ──────────────────────────────────────────────
# Every client gets its cache and its retry policy here, read from the settings
# as they stand when it is built, so a credential saved from the UI is seen by
# the next one.


_disk_caches: dict[Path, DiskCache] = {}
_disk_caches_lock = threading.Lock()


def _disk_cache(directory: str) -> DiskCache:
    """The one cache this process holds for `directory`.

    Shared rather than built with each client: a client is built per request, and a cache
    holds what it has read in memory, so a fresh one made every request decompress and parse
    each entry again — about 600 of them, a second of the landing page's wait.
    """
    from thefrontoffice.adapters.outbound.cache import DiskCache

    path = Path(directory).resolve()
    with _disk_caches_lock:
        if path not in _disk_caches:
            _disk_caches[path] = DiskCache(path)
        return _disk_caches[path]


def cache_of_its_own(directory: Path) -> tuple[DiskCache, Path]:
    """A cache over `directory` that no client shares, and the database file it keeps there.

    For a script that copies entries into a cache to commit (`scripts/record_fpl_teams.py`):
    it must be able to drop its cache and fold the database out of WAL, which the
    process's shared one, held open by every client, would not allow.
    """
    from thefrontoffice.adapters.outbound.cache import DATABASE, DiskCache

    return DiskCache(directory), directory / DATABASE


def legacy_cache_filename(key: str) -> str:
    """The file the old JSON-file-per-key cache kept `key` in, for `scripts/record_cache_rows.py`."""
    from thefrontoffice.adapters.outbound.cache import _legacy_filename

    return _legacy_filename(key)


def parse_platform_time(text: str) -> datetime:
    """A platform's timestamp as the platform clients read it (`parse_utc`), for `scripts/record_cache_rows.py`."""
    from thefrontoffice.adapters.outbound.platforms.timestamps import parse_utc

    return parse_utc(text)


def _retry() -> RetryPolicy:
    from thefrontoffice.adapters.outbound.platforms.retry import RetryPolicy

    return RetryPolicy()


def _sleeper_client(settings: AppSettings) -> SleeperClient:
    from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperClient

    return SleeperClient(cache=_disk_cache(settings.sleeper_cache_dir), retry=_retry())


def _espn_client(settings: AppSettings) -> ESPNClient:
    from thefrontoffice.adapters.outbound.platforms.espn.client import ESPNClient

    return ESPNClient(cache=_disk_cache(settings.espn_cache_dir), retry=_retry())


def _fpl_client(settings: AppSettings) -> FPLClient:
    from thefrontoffice.adapters.outbound.platforms.fpl.client import FPLClient

    return FPLClient(cache=_disk_cache(settings.fpl_cache_dir), retry=_retry())


def _yahoo_auth(settings: AppSettings, cache: DiskCache) -> YahooAuth:
    from yahoofantasy import Context

    from thefrontoffice.adapters.outbound.platforms.yahoo import oauth
    from thefrontoffice.adapters.outbound.platforms.yahoo.auth import YahooAuth

    return YahooAuth(
        token_file=Path(settings.yahoo_token_file),
        client_id=settings.yahoo_client_id,
        client_secret=settings.yahoo_client_secret,
        redirect_uri=settings.yahoo_redirect_uri,
        authorize=oauth.authorize,
        connect=Context,
        cache=cache,
        retry=_retry(),
    )


def odds_tuning(settings: AppSettings = process_settings) -> OddsTuning:
    """The fit behind a basketball category league's odds, read from Sleeper alone: no league or login needed."""
    from thefrontoffice.adapters.outbound.competitions.nba.tuning import NBAOddsTuning

    client = _sleeper_client(settings)
    return NBAOddsTuning(games=client, projections=client)


def yahoo_auth(settings: AppSettings = process_settings) -> YahooAuth:
    """This machine's Yahoo login: for the entry points that log in and check the grant."""
    return _yahoo_auth(settings, _disk_cache(settings.yahoo_cache_dir))


def _yahoo_session(settings: AppSettings, cache: DiskCache) -> SessionState | None:
    """How reading with the session cookie is going, where Yahoo is read that way and a cookie is set."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.session import SessionState

    cookie = settings.yahoo_session_cookie
    return SessionState(cache, cookie) if settings.yahoo_source == "session" and cookie else None


def ardia_installed() -> bool:
    """Whether the person's Ardia browser can be read here: without it no renewal is offered or tried."""
    from thefrontoffice.adapters.outbound.platforms.ardia.client import installed

    return installed()


def yahoo_renewal(settings: AppSettings = process_settings, env: Path = PROJECT_ROOT / ".env") -> SessionRenewal:
    """Yahoo's session cookie renewed because the person asked, from their Ardia browser, saved to `env`,
    reloading `settings` — and any refusal remembered is forgotten, so the next read tries it."""
    from thefrontoffice.adapters.outbound.platforms.yahoo import paths
    from thefrontoffice.adapters.outbound.platforms.yahoo.session import RequestedRenewal

    return RequestedRenewal(
        _yahoo_browser_renewal(settings, env),
        cache=_disk_cache(settings.yahoo_cache_dir),
        unpause=lambda: _yahoo_breaker(paths.FRONTEND, settings.yahoo_session_cookie or "").reset(),
    )


def _yahoo_browser_renewal(settings: AppSettings, env: Path) -> SessionRenewal:
    """Yahoo's session cookie, renewed from the person's Ardia browser and saved to `env`, reloading `settings`."""
    from datetime import UTC, datetime

    from thefrontoffice.adapters.outbound.platforms.ardia.client import ArdiaClient
    from thefrontoffice.adapters.outbound.platforms.yahoo.renewal import YahooSessionRenewal

    return YahooSessionRenewal(
        ArdiaClient(),
        env=env_file(settings, env),
        current=lambda: settings.yahoo_session_cookie,
        clock=lambda: datetime.now(UTC),
    )


def _yahoo_renewals(renewal: SessionRenewal, settings: AppSettings) -> Renewals:
    """One per registry, so each refused cookie is renewed at most once in the process however many readers ask."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.session import Renewals

    return Renewals(renewal, current=lambda: settings.yahoo_session_cookie)


def _yahoo_ready(settings: AppSettings, renewals: Renewals | None) -> None:
    """A sync recent enough to read in browser mode; a cookie Yahoo has not refused in session mode — or, refused,
    one the browser holds instead; a cached token otherwise, which is a file this can just look for."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooSessionExpiredError

    match settings.yahoo_source:
        case "browser":
            _yahoo_capture(settings).ensure_captured()
        case "session":
            session = _yahoo_session(settings, _disk_cache(settings.yahoo_cache_dir))
            if session is None:
                return
            try:
                session.ensure_accepted()
            except YahooSessionExpiredError:
                if renewals is None or renewals.after_refusal(settings.yahoo_session_cookie or "") is None:
                    raise
        case _:
            yahoo_auth(settings).ensure_authorized()


# Yahoo is asked within one budget per host for the whole process, whichever
# request handler builds the reader: a pace shared by nothing is no pace.


@functools.cache
def _yahoo_budget(host: str) -> Budget:
    from thefrontoffice.adapters.outbound.platforms.yahoo.budget import Budget

    return Budget()


@functools.cache
def _yahoo_breaker(host: str, credential: str) -> Breaker:
    """One breaker per credential, so pasting a fresh cookie is not held up by the pause the old one earned."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.budget import Breaker

    return Breaker()


def _yahoo_budget_for(host: str, credential: str) -> Budget:
    return replace(_yahoo_budget(host), breaker=_yahoo_breaker(host, credential))


@functools.cache
def _yahoo_parsed() -> Parsed:
    """The Yahoo responses already read, one store for the process: every league's client reads through it, so a
    response a page asks for many times is parsed once."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.client import Parsed

    return Parsed()


@functools.cache
def _yahoo_refresher(cache_dir: str) -> Refresher:
    from thefrontoffice.adapters.outbound.platforms.yahoo.budget import Refresher

    return Refresher(lambda: _disk_cache(cache_dir))


NBA_GAME_HOURS = ("09:00", "01:00")
"""When an NBA game can be on, Pacific: the earliest weekend tip-off to the last West Coast final whistle."""


def _nba_pace(games_on: Callable[[date], bool]) -> ScoreboardPace:
    """When an NBA league's scoreboard can be moving: inside game hours, on a day the schedule has games."""
    from thefrontoffice.adapters.outbound.competitions.nba.rules import PACIFIC
    from thefrontoffice.adapters.outbound.platforms.yahoo.paths import ScoreboardPace

    opens, closes = (time.fromisoformat(hour) for hour in NBA_GAME_HOURS)
    return ScoreboardPace(PACIFIC, opens, closes, games_on=games_on)


def _yahoo_capture(settings: AppSettings, *, renews: bool = False) -> YahooCapture:
    """Yahoo as the sync bookmark captured it, into the cache the live reader keeps its responses in; `renews`
    where its session cookie can be taken from the person's browser."""
    from thefrontoffice.adapters.outbound.competitions.nba.yahoo import YAHOO_GAME
    from thefrontoffice.adapters.outbound.platforms.yahoo.capture import YahooCapture

    cache = _disk_cache(settings.yahoo_cache_dir)
    return YahooCapture(
        cache,
        games=(YAHOO_GAME,),
        active=settings.yahoo_source == "browser",
        session=_yahoo_session(settings, cache),
        sync_every=timedelta(minutes=settings.yahoo_sync_minutes) if settings.yahoo_sync_minutes else None,
        source=settings.yahoo_source,
        renews=renews,
    )


YAHOO_CREDENTIALS = ("yahoo_client_id", "yahoo_client_secret")


def _yahoo_needs(settings: AppSettings) -> tuple[str, ...]:
    """Yahoo's OAuth app credentials, which the browser sync has no use for, or the session cookie."""
    match settings.yahoo_source:
        case "browser":
            return ()
        case "session":
            return ("yahoo_session_cookie",)
        case _:
            return YAHOO_CREDENTIALS


def env_file(settings: AppSettings = process_settings, path: Path = PROJECT_ROOT / ".env") -> EnvFile:
    """The `.env` at `path`, which `settings` were loaded from and a save reloads them from."""
    return EnvFile(path, settings=settings)


def _answer_store(settings: AppSettings) -> DiskAnswerStore:
    from thefrontoffice.adapters.outbound.storage.answers import DiskAnswerStore

    return DiskAnswerStore(_disk_cache(settings.answer_cache_dir))


def _item_decisions(settings: AppSettings) -> ItemDecisions:
    """The manager's decisions about to-do items, kept on this machine."""
    from thefrontoffice.adapters.outbound.storage.items import DiskItemStateStore

    return ItemDecisions(DiskItemStateStore(_disk_cache(settings.item_state_dir)))


def _decision_log(settings: AppSettings) -> DecisionLog:
    """The moves the app suggested that the manager made, kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.moves import DiskMoveStore

    return DecisionLog(DiskMoveStore(_disk_cache(settings.item_state_dir)))


def _forecast_log(settings: AppSettings) -> ForecastLog:
    """Each league's chance of each week as first forecast, kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.forecasts import DiskForecastStore

    return ForecastLog(DiskForecastStore(_disk_cache(settings.item_state_dir)))


def _replay_store(settings: AppSettings) -> DiskReplayStore:
    """Each league's finished weeks replayed after the fact, kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.forecasts import DiskReplayStore

    return DiskReplayStore(_disk_cache(settings.item_state_dir))


def _market_log(settings: AppSettings) -> MarketLog:
    """Each league's calls on players' prices, as first made, kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.market_calls import DiskMarketCallStore

    return MarketLog(DiskMarketCallStore(_disk_cache(settings.item_state_dir)))


def _league_pins(settings: AppSettings) -> DiskLeaguePinStore:
    """The leagues the manager pinned, on disk beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.pins import DiskLeaguePinStore

    return DiskLeaguePinStore(_disk_cache(settings.item_state_dir))


def _build_store(settings: AppSettings) -> DiskBuildStore:
    """The build each league's manager chose, kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.builds import DiskBuildStore

    return DiskBuildStore(_disk_cache(settings.item_state_dir))


def _player_lists(settings: AppSettings) -> DiskPlayerListStore:
    """The players each league's manager keeps a list of — untouchable, watched — kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.player_lists import DiskPlayerListStore

    return DiskPlayerListStore(_disk_cache(settings.item_state_dir))


def _verdict_store(settings: AppSettings) -> DiskVerdictStore:
    """The calls on offers evaluated, kept beside the to-do decisions for the season's trade log."""
    from thefrontoffice.adapters.outbound.storage.verdicts import DiskVerdictStore

    return DiskVerdictStore(_disk_cache(settings.item_state_dir))


def _plan_store(settings: AppSettings) -> DiskPlanStore:
    """The moves each league's manager planned for a later day, kept beside the to-do decisions."""
    from thefrontoffice.adapters.outbound.storage.plans import DiskPlanStore

    return DiskPlanStore(_disk_cache(settings.item_state_dir))


def _starter_log(settings: AppSettings) -> DiskStarterLog:
    # The app's own record, like the to-do decisions, rather than a platform's response.
    from thefrontoffice.adapters.outbound.storage.starters import DiskStarterLog

    return DiskStarterLog(_disk_cache(settings.item_state_dir))


def _projection_log(settings: AppSettings) -> DiskProjectionLog:
    # The app's own record of what was projected before each game, beside the starters.
    from thefrontoffice.adapters.outbound.storage.projections import DiskProjectionLog

    return DiskProjectionLog(_disk_cache(settings.item_state_dir))


def _reserve_log(settings: AppSettings) -> DiskReserveLog:
    # The app's own record of each week's reserve slots, beside the projections kept before each game.
    from thefrontoffice.adapters.outbound.storage.reserves import DiskReserveLog

    return DiskReserveLog(_disk_cache(settings.item_state_dir))


def _xp_log(settings: AppSettings) -> DiskProjectionLog:
    # The app's own record of each gameweek's xP as it stood at the deadline, beside NFL's projections.
    from thefrontoffice.adapters.outbound.storage.projections import FPL_PREFIX, DiskProjectionLog

    return DiskProjectionLog(_disk_cache(settings.item_state_dir), FPL_PREFIX)


def _game_projection_log(settings: AppSettings) -> DiskGameProjectionLog:
    # The app's own record of each basketball game's projected line before tip-off, beside the weeks'.
    from thefrontoffice.adapters.outbound.storage.projections import DiskGameProjectionLog

    return DiskGameProjectionLog(_disk_cache(settings.item_state_dir))


def _day_log(settings: AppSettings) -> DiskDayLog:
    # The app's own record of each basketball day, beside the starters and the projections.
    from thefrontoffice.adapters.outbound.storage.days import DiskDayLog

    return DiskDayLog(_disk_cache(settings.item_state_dir))


def _rank_log(settings: AppSettings) -> DiskRankLog:
    # Each day's public ranks of a league's players, which a trade made that day is priced on once it is past.
    from thefrontoffice.adapters.outbound.storage.ranks import DiskRankLog

    return DiskRankLog(_disk_cache(settings.item_state_dir))


def _offer_log(settings: AppSettings) -> DiskOfferLog:
    # The trade offers seen waiting, so one turned down is known once the platform no longer lists it.
    from thefrontoffice.adapters.outbound.storage.offers import DiskOfferLog

    return DiskOfferLog(_disk_cache(settings.item_state_dir))


WATCH = "offers"
"""What the background offer watch runs under beside each platform's own sync: no platform is named so."""


def _offer_watch(settings: AppSettings, competitions: Registry) -> PlatformSync | None:
    """The trade offers waiting on you looked at in the background, every `OFFER_WATCH_MINUTES`; None where it is 0."""
    if not settings.offer_watch_minutes:
        return None
    return OfferWatch(lambda: watched_leagues(competitions), every=timedelta(minutes=settings.offer_watch_minutes))


def _untouchable(entry: CompetitionEntry) -> UntouchableMarks:
    """What `entry`'s provider reads before choosing any drop, trade or transfer out."""
    return UntouchableMarks(_player_lists(entry.settings), entry.key, entry.squad)


# ── competitions ────────────────────────────────────────────────────


def _required[T](value: T | None, entry: CompetitionEntry) -> T:
    """A setting `entry` needs, which its gate has already checked; narrowed here for the builder that reads it.

    Raises:
        NotConfiguredError: it is unset after all — a builder called without the gate.
    """
    if value is None or not is_set(value):
        raise NotConfiguredError(entry.label, entry.requires)
    return value


def _nfl() -> type[SleeperNFLProvider]:
    from thefrontoffice.adapters.outbound.competitions.nfl.sleeper import SleeperNFLProvider

    return SleeperNFLProvider


def _fpl() -> type[FPLProvider]:
    from thefrontoffice.adapters.outbound.competitions.premier_league.fpl import FPLProvider

    return FPLProvider


def _build_nfl(entry: CompetitionEntry) -> SleeperNFLProvider:
    settings = entry.settings
    return _nfl()(
        _required(settings.sleeper_username, entry),
        client=_sleeper_client(settings),
        espn=_espn_client(settings),
        untouchable=_untouchable(entry),
        starters=_starter_log(settings),
        pregame=_projection_log(settings),
        reserves=_reserve_log(settings),
        ranks=_rank_log(settings),
    )


def _build_fpl(entry: CompetitionEntry) -> FPLProvider:
    return _fpl()(
        _required(entry.settings.fpl_entry_id, entry),
        client=_fpl_client(entry.settings),
        untouchable=_untouchable(entry),
        pregame=_xp_log(entry.settings),
    )


def _yahoo_session_responses(settings: AppSettings, cookie: str, renewals: Renewals | None) -> SessionResponses:
    """Yahoo read with the session cookie: paced within the process's budget, renewed from the browser once
    where it is refused and `renewals` can, kept in the cache the capture plans from."""
    from thefrontoffice.adapters.outbound.platforms.yahoo import paths
    from thefrontoffice.adapters.outbound.platforms.yahoo.budget import BudgetedContext
    from thefrontoffice.adapters.outbound.platforms.yahoo.session import (
        RenewingContext,
        SessionResponses,
        SessionState,
        YahooSession,
    )

    cache = _disk_cache(settings.yahoo_cache_dir)
    state = SessionState(cache, cookie)

    def connect(cookie: str) -> BudgetedContext:
        return BudgetedContext(YahooSession(cookie, state=state), _yahoo_budget_for(paths.FRONTEND, cookie))

    context = (
        connect(cookie)
        if renewals is None
        else RenewingContext(cookie, connect=connect, state=state, renewals=renewals)
    )
    return SessionResponses(
        context, state=state, cache=cache, retry=_retry(), refresher=_yahoo_refresher(settings.yahoo_cache_dir)
    )


def _yahoo_sync(settings: AppSettings, renewals: Renewals | None) -> PlatformSync | None:
    """Yahoo brought up to date by the server, where it reads Yahoo with a session cookie and syncing is on."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.sync import SessionSync

    cookie = settings.yahoo_session_cookie
    if settings.yahoo_source != "session" or not cookie or not settings.yahoo_sync_minutes:
        return None
    return SessionSync(
        _yahoo_capture(settings),
        _yahoo_session_responses(settings, cookie, renewals),
        every=timedelta(minutes=settings.yahoo_sync_minutes),
    )


def _nba() -> type[YahooNBAProvider]:
    from thefrontoffice.adapters.outbound.competitions.nba.yahoo import YahooNBAProvider

    return YahooNBAProvider


def _build_nba(entry: CompetitionEntry, renewals: Renewals | None = None) -> YahooNBAProvider:
    """Building contacts nothing: the provider finds its leagues when first asked,
    and an absent token is reported then rather than obtained, because the
    handshake opens a browser and this runs inside a request handler as often
    as not.
    """
    from thefrontoffice.adapters.outbound.competitions.nba.form import SleeperNBAForm
    from thefrontoffice.adapters.outbound.competitions.nba.week import SleeperNBASchedule
    from thefrontoffice.adapters.outbound.platforms.yahoo import paths
    from thefrontoffice.adapters.outbound.platforms.yahoo.auth import YahooLeagueSource
    from thefrontoffice.adapters.outbound.platforms.yahoo.budget import BudgetedContext
    from thefrontoffice.adapters.outbound.platforms.yahoo.client import LiveResponses, YahooClient, YahooResponses
    from thefrontoffice.application.forecasting import remembered

    settings = entry.settings
    leagues: YahooLeagueSource
    responses: Callable[[], YahooResponses]
    refresher = _yahoo_refresher(settings.yahoo_cache_dir)
    if settings.yahoo_source == "browser":
        capture = _yahoo_capture(settings)
        leagues, responses = capture, lambda: capture
    elif settings.yahoo_source == "session":
        session = _yahoo_session_responses(settings, _required(settings.yahoo_session_cookie, entry), renewals)
        leagues, responses = session, lambda: session
    else:
        cache, retry = _disk_cache(settings.yahoo_cache_dir), _retry()
        auth = _yahoo_auth(settings, cache)
        leagues, responses = (
            auth,
            lambda: LiveResponses(
                BudgetedContext(auth.context(), _yahoo_budget_for(paths.API, settings.yahoo_client_id or "")),
                cache=cache,
                retry=retry,
                refresher=refresher,
            ),
        )
    sleeper = _sleeper_client(settings)
    schedule = SleeperNBASchedule(sleeper)
    pace = _nba_pace(lambda day: bool(schedule.games_between(day, day)))
    return _nba()(
        auth=leagues,
        yahoo_for=lambda league: YahooClient(league, responses=responses(), parsed=_yahoo_parsed(), pace=pace),
        form=SleeperNBAForm(sleeper),
        games=schedule,
        sleeper=sleeper,
        espn=_espn_client(settings),
        fallback_weekly_adds=settings.yahoo_max_weekly_adds,
        forecast=remembered,
        untouchable=_untouchable(entry),
        builds=Builds(_build_store(settings), entry.key),
        days=_day_log(settings),
        ranks=_rank_log(settings),
        offers=_offer_log(settings),
        projected=_game_projection_log(settings),
        freshness=lambda league_key: _yahoo_capture(settings).freshness(league_key),
    )


def registry(
    settings: AppSettings = process_settings, env: Path = PROJECT_ROOT / ".env", *, ardia: bool = False
) -> Registry:
    """Every competition, configured and built from `settings` as they stand when asked.

    Args:
        env: the file `settings` were loaded from, where a renewed session cookie is saved.
        ardia: whether the person's Ardia browser can be read, which only an entry point decides
            (`ardia_installed`): renewing writes `env`, and a test must never reach a real browser.
    """
    renewal = yahoo_renewal(settings, env) if ardia else None
    renewals = _yahoo_renewals(_yahoo_browser_renewal(settings, env), settings) if ardia else None
    return Registry(
        (
            CompetitionEntry(
                sport="basketball",
                competition="nba",
                platform="yahoo",
                label="NBA (Yahoo)",
                name="NBA",
                provider=_nba,
                build=lambda entry: _build_nba(entry, renewals),
                settings=settings,
                needs=lambda: _yahoo_needs(settings),
                login=lambda: yahoo_auth(settings),
                capture=lambda: _yahoo_capture(settings, renews=renewal is not None),
                check_ready=lambda: _yahoo_ready(settings, renewals),
                sync=lambda: _yahoo_sync(settings, renewals),
                renewal=renewal,
            ),
            CompetitionEntry(
                sport="football",
                competition="nfl",
                platform="sleeper",
                label="NFL (Sleeper)",
                name="NFL",
                provider=_nfl,
                build=_build_nfl,
                settings=settings,
                needs=("sleeper_username",),
            ),
            CompetitionEntry(
                sport="soccer",
                competition="premier-league",
                platform="fpl",
                label="FPL (Fantasy Premier League)",
                name="Premier League",
                provider=_fpl,
                build=_build_fpl,
                settings=settings,
                needs=("fpl_entry_id",),
                week_word="gameweek",
                # Every mini-league is a table over the one squad: a mark holds in each.
                squad=lambda _: str(settings.fpl_entry_id),
            ),
        )
    )


# ── models and engines ──────────────────────────────────────────────────


def default_model(settings: AppSettings = process_settings) -> RoutedModel:
    """Every model provider as one model, failing over between them in the order they are preferred.

    The single place a vendor is chosen. Imported lazily so that merely
    importing the composition root does not pull in an SDK. Gemini first: it
    alone enforces a response schema itself and grounds a trade in search.

    Built per call, so a key saved in Settings counts at once; the cooldowns
    are the process's, so a provider out of quota stays rested across requests.
    """
    from thefrontoffice.adapters.outbound.llm.gemini import client as gemini
    from thefrontoffice.adapters.outbound.llm.openai_compatible import providers
    from thefrontoffice.adapters.outbound.llm.openai_compatible.client import OpenAICompatibleClient
    from thefrontoffice.adapters.outbound.llm.routing import RoutedModel

    vendors = [
        gemini.GeminiClient(client=gemini.connect(settings.gemini_api_key)),
        OpenAICompatibleClient(providers.groq(settings)),
        OpenAICompatibleClient(providers.openrouter(settings)),
    ]
    return RoutedModel(vendors, _cooldowns())


def ai_providers(settings: AppSettings = process_settings) -> list[str]:
    """The providers with a key, in the order they are tried."""
    return [vendor.name for vendor in default_model(settings).configured()]


@functools.cache
def _cooldowns() -> Cooldowns:
    from thefrontoffice.adapters.outbound.llm.routing import Cooldowns

    return Cooldowns()


def wiring(
    settings: AppSettings = process_settings, env: Path = PROJECT_ROOT / ".env", *, ardia: bool = False
) -> Wiring:
    """The app as `settings` configure it: the registry, the model, and what is kept on disk.

    Args:
        env: the file `settings` were loaded from, which the Settings page edits.
        ardia: whether a refused session cookie may be renewed from the person's Ardia browser.
    """
    competitions = registry(settings, env, ardia=ardia)
    return Wiring(
        registry=competitions,
        model=lambda: default_model(settings),
        answers=_answer_store(settings),
        decisions=_item_decisions(settings),
        untouchables=_player_lists(settings),
        watchlists=_player_lists(settings),
        league_pins=_league_pins(settings),
        verdicts=_verdict_store(settings),
        plans=_plan_store(settings),
        builds=_build_store(settings),
        logins=competitions.logins(),
        captures=competitions.captures(),
        renewals=competitions.renewals(),
        syncs={**competitions.syncs(), WATCH: lambda: _offer_watch(settings, competitions)},
        env=env_file(settings, env),
        log=_decision_log(settings),
        forecasts=_forecast_log(settings),
        replays=_replay_store(settings),
        markets=_market_log(settings),
        curves=PriceCurves(lambda: priced_leagues(competitions)),
    )
