"""A wiring of fakes, for the entry points: a registry over fake providers, a fake model, kept state in memory.

What `bootstrap.wiring()` builds from this machine's configuration, built
instead from stand-ins — so an inbound adapter's test hands its routes or
commands exactly what they read, and patches nothing.
"""

import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import timedelta
from pathlib import Path

from support.ai import FakeAI
from support.settings import NOWHERE, isolated_settings
from support.stores import (
    FakeAnswers,
    FakeBuildStore,
    FakeItemStates,
    FakeLeaguePinStore,
    FakePlanStore,
    FakePlayerListStore,
    FakeVerdictStore,
)
from thefrontoffice.application.accuracy import ForecastLog
from thefrontoffice.application.decisions import DecisionLog
from thefrontoffice.application.items import ItemDecisions
from thefrontoffice.application.market_calls import MarketLog
from thefrontoffice.config.env_file import EnvFile
from thefrontoffice.config.settings import AppSettings
from thefrontoffice.domain.errors import FrontOfficeError, PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import (
    Capture,
    CapturePlan,
    CaptureReceipt,
    CaptureStatus,
    CaptureStep,
    CompetitionContext,
    LeagueSchedule,
    PlayerCard,
    PlayerDetail,
    PlayerPage,
    PlayerQuery,
    RenewedSession,
    RosterMove,
    Summary,
    TeamRef,
)
from thefrontoffice.domain.ports import (
    AnalysisModel,
    AnswerStore,
    CompetitionProvider,
    LeagueRef,
    PlatformSync,
    SessionRenewal,
)
from thefrontoffice.wiring import CompetitionEntry, Registry, Wiring

ABSENT = Path(__file__).with_name("absent.env")
"""A `.env` no test writes: configuration read from it is all defaults."""

LEAGUE = LeagueRef(league_id="L1", name="My League", detail="12-team")


class FakeCompetition:
    """Every `CompetitionProvider` method, answering with as little as it can.

    A test subclasses it and overrides what its route or command reads; what a
    competition can do beyond the base port is whatever methods the subclass
    adds, exactly as the registry reads a real provider.
    """

    leagues: tuple[LeagueRef, ...] = (LEAGUE,)

    def list_leagues(self) -> list[LeagueRef]:
        return list(self.leagues)

    def build_context(self, league_id: str) -> CompetitionContext:
        return CompetitionContext(prompt="prompt")

    def roster(self, league_id: str) -> list[PlayerCard]:
        return []

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        raise PlayerNotFoundError([player_id])

    def summary(self, league_id: str) -> Summary:
        return Summary()

    def schedule(self, league_id: str) -> LeagueSchedule:
        return LeagueSchedule()

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        return PlayerPage()

    def teams(self, league_id: str) -> list[TeamRef]:
        return []

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        raise TeamNotFoundError(team_id=team_id)

    def roster_move(self) -> RosterMove:
        return "waiver"


def entry(
    provider: CompetitionProvider,
    *,
    competition: str = "nfl",
    platform: str = "sleeper",
    label: str = "NFL (Sleeper)",
    name: str = "NFL",
    sport: str = "football",
    configured: bool = True,
    needs: tuple[str, ...] = ("sleeper_username",),
    check_ready: Callable[[], None] = lambda: None,
    built: list[int] | None = None,
    renewal: SessionRenewal | None = None,
) -> CompetitionEntry:
    """A registry entry whose provider is `provider`; each build appended to `built`, where given.

    Configured, every setting it `needs` holds "1" — a value every field accepts, and nothing reads.
    """

    def build(_: CompetitionEntry) -> CompetitionProvider:
        if built is not None:
            built.append(1)
        return provider

    values: dict[str, object] = dict.fromkeys(needs, "1") if configured else {}
    return CompetitionEntry(
        sport=sport,
        competition=competition,
        platform=platform,
        label=label,
        name=name,
        provider=lambda: type(provider),
        build=build,
        settings=isolated_settings(NOWHERE, **values),
        needs=needs,
        check_ready=check_ready,
        renewal=renewal,
    )


class FakeLogin:
    """Stands in for a platform login: records each attempt, and fails with `error` where given.

    With `hold`, an attempt waits until the event is set — a handshake still
    waiting on its browser tab.
    """

    def __init__(
        self, error: Exception | None = None, hold: threading.Event | None = None, *, token: bool = False
    ) -> None:
        """
        Args:
            token: whether a token is kept from an earlier login.
        """
        self.error = error
        self.hold = hold
        self.token = token
        self.logins: list[bool] = []
        self.verified = threading.Event()

    def has_token(self) -> bool:
        return self.token

    def login(self, force: bool = False) -> None:
        self.logins.append(force)
        if self.hold is not None:
            self.hold.wait(timeout=5)

    def verify(self) -> None:
        if self.error is not None:
            raise self.error
        self.verified.set()


class FakeRenewal:
    """A browser's session cookie: `current` is the one set, which a renewal replaces with `fresh`, or `error` refuses."""

    def __init__(self, *, current: str = "", fresh: str = "", error: FrontOfficeError | None = None) -> None:
        self.current = current
        self.fresh = fresh
        self.error = error
        self.calls = 0

    def renew(self) -> RenewedSession:
        self.calls += 1
        if self.error is not None:
            raise self.error
        changed = self.fresh != self.current
        self.current = self.fresh
        return RenewedSession(cookies=2, changed=changed)


class FakeCapture:
    """Stands in for a platform's browser sync: plans one step per league asked for, and records each hand-over."""

    def __init__(self) -> None:
        self.ingested: list[Capture] = []

    def plan(self, leagues: Sequence[str]) -> CapturePlan:
        steps = [
            CaptureStep(path="leagues"),
            *(CaptureStep(path=f"league/{key}/settings", league=key) for key in leagues),
        ]
        return CapturePlan(base="https://example.test/", probe="profile", steps=steps)

    def ingest(self, capture: Capture) -> CaptureReceipt:
        self.ingested.append(capture)
        return CaptureReceipt(stored=len(capture.responses))

    def status(self) -> CaptureStatus:
        return CaptureStatus(active=True)


class FakeSync:
    """Stands in for a platform the server syncs by itself (`PlatformSync`): stores `stored` reads a run, or fails each with `error`."""

    def __init__(self, every: timedelta = timedelta(minutes=30), stored: int = 4, error: Exception | None = None):
        self._every = every
        self.stored = stored
        self.error = error
        self.runs = 0
        self.leagues: list[tuple[str, ...]] = []
        """The leagues each run was asked for, in order; empty for every one."""

    @property
    def every(self) -> timedelta:
        return self._every

    def sync(self, leagues: Sequence[str] = ()) -> int:
        self.runs += 1
        self.leagues.append(tuple(leagues))
        if self.error:
            raise self.error
        return self.stored


def wiring(
    *entries: CompetitionEntry,
    ai: AnalysisModel | None = None,
    answers: AnswerStore | None = None,
    states: FakeItemStates | None = None,
    untouchables: FakePlayerListStore | None = None,
    plans: FakePlanStore | None = None,
    builds: FakeBuildStore | None = None,
    watchlists: FakePlayerListStore | None = None,
    pins: FakeLeaguePinStore | None = None,
    login: FakeLogin | None = None,
    capture: FakeCapture | None = None,
    registry: Sequence[CompetitionEntry] = (),
    env: EnvFile | None = None,
    renewal: SessionRenewal | None = None,
    log: DecisionLog | None = None,
    forecasts: ForecastLog | None = None,
    markets: MarketLog | None = None,
    syncs: Mapping[str, Callable[[], PlatformSync | None]] | None = None,
) -> Wiring:
    """A wiring over `entries` (or a whole `registry`'s), with fakes for everything else."""
    model = ai or FakeAI()
    account = login or FakeLogin()
    sync = capture or FakeCapture()
    return Wiring(
        registry=Registry(tuple(registry) or entries),
        model=lambda: model,
        answers=answers or FakeAnswers(),
        decisions=ItemDecisions(states or FakeItemStates()),
        untouchables=untouchables or FakePlayerListStore(),
        watchlists=watchlists or FakePlayerListStore(),
        league_pins=pins or FakeLeaguePinStore(),
        verdicts=FakeVerdictStore(),
        plans=plans or FakePlanStore(),
        builds=builds or FakeBuildStore(),
        logins={"yahoo": lambda: account},
        captures={"yahoo": lambda: sync},
        renewals={"yahoo": renewal} if renewal else {},
        syncs=syncs or {},
        env=env or EnvFile(ABSENT, settings=AppSettings(_env_file=None)),
        log=log,
        forecasts=forecasts,
        markets=markets,
    )
