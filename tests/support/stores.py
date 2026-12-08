"""In-memory stand-ins for what the app keeps on disk: model answers, item decisions, untouchables, starters and pre-game projections.

Each keeps what it is handed as the disk stores do — as JSON, read back
through the schema asked for — so a test cannot pass by reading back an
object the real store would have had to parse.
"""

from collections.abc import Mapping, Sequence
from datetime import date

from thefrontoffice.adapters.outbound.competitions.nba.day import Hurt
from thefrontoffice.adapters.outbound.competitions.nba.pregame import Kept
from thefrontoffice.adapters.outbound.competitions.perceived import Offered, Reported
from thefrontoffice.domain.models import (
    Build,
    ItemState,
    KeptForecast,
    KeptMarketCall,
    KeptVerdict,
    LoggedMove,
    PinnedLeague,
    PlannedMove,
    Remembered,
    ReplayedWeek,
)
from thefrontoffice.domain.ports import TModel

type Json = dict[str, object]


class FakeItemStates:
    """Stands in for the item-state store: each league's decisions, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, dict[str, Json]] = {}

    def states(self, scope: str) -> dict[str, ItemState]:
        return {key: ItemState.model_validate(value) for key, value in self._saved.get(scope, {}).items()}

    def save(self, scope: str, states: dict[str, ItemState]) -> None:
        self._saved[scope] = {key: state.model_dump(mode="json") for key, state in states.items()}


class FakeMoveStore:
    """Stands in for the move store: each league's logged moves, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[Json]] = {}

    def moves(self, scope: str) -> list[LoggedMove]:
        return [LoggedMove.model_validate(move) for move in self._saved.get(scope, [])]

    def save(self, scope: str, moves: list[LoggedMove]) -> None:
        self._saved[scope] = [move.model_dump(mode="json") for move in moves]


class FakeAnswers:
    """Stands in for the answer store: each scope's latest, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, Json] = {}

    def latest(self, scope: str, schema: type[TModel]) -> Remembered[TModel] | None:
        stored = self._saved.get(scope)
        return Remembered[schema].model_validate(stored) if stored is not None else None

    def save(self, scope: str, remembered: Remembered[TModel]) -> None:
        self._saved[scope] = remembered.model_dump(mode="json")


class FakePlayerListStore:
    """Stands in for the untouchable store: each league's marked ids, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[str]] = {}
        self.writes = 0
        """How many saves it took, so a read can be shown to write nothing."""

    def player_ids(self, scope: str) -> list[str]:
        return list(self._saved.get(scope, []))

    def save(self, scope: str, player_ids: list[str]) -> None:
        self.writes += 1
        self._saved[scope] = list(player_ids)


class FakeBuildStore:
    """Stands in for the build store: each league's build, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, Build] = {}

    def build(self, scope: str) -> Build | None:
        return self._saved.get(scope)

    def save(self, scope: str, build: Build) -> None:
        self._saved[scope] = build


class FakeBuilds:
    """Stands in for each league's build (`BuildSource`): the same build in every league, none punted by default."""

    def __init__(self, *punted: str) -> None:
        self.build = Build(punted=list(punted))

    def of(self, league_id: str) -> Build:
        return self.build


class FakeLeaguePinStore:
    """Stands in for the pinned-league store: one list, in memory."""

    def __init__(self) -> None:
        self._saved: list[Json] = []

    def pinned(self) -> list[PinnedLeague]:
        return [PinnedLeague.model_validate(league) for league in self._saved]

    def save(self, leagues: list[PinnedLeague]) -> None:
        self._saved = [league.model_dump(mode="json") for league in leagues]


class FakePlanStore:
    """Stands in for the planned-move store: each league's moves, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[PlannedMove]] = {}

    def moves(self, scope: str) -> list[PlannedMove]:
        return list(self._saved.get(scope, []))

    def save(self, scope: str, moves: list[PlannedMove]) -> None:
        self._saved[scope] = list(moves)


class FakeUntouchable:
    """Stands in for one competition's untouchables: the same ids in every league, and each league asked about."""

    def __init__(self, *player_ids: str) -> None:
        self.player_ids = frozenset(player_ids)
        self.asked: list[str] = []

    def of(self, league_id: str) -> frozenset[str]:
        self.asked.append(league_id)
        return self.player_ids


class FakeStarterLog:
    """Stands in for the depth chart's daily record (`nfl/starters.StarterLog`): each day's starters, in memory."""

    def __init__(self, days: dict[date, dict[str, str]] | None = None) -> None:
        self.days: dict[date, dict[str, str]] = dict(days or {})

    def day(self, day: date) -> dict[str, str] | None:
        found = self.days.get(day)
        return dict(found) if found is not None else None

    def keep(self, day: date, starters: dict[str, str]) -> None:
        self.days[day] = dict(starters)


class FakeProjectionLog:
    """Stands in for the pre-game projections' record (`nfl/pregame.ProjectionLog`): each week's, in memory."""

    def __init__(self, weeks: dict[tuple[str, int], dict[str, float]] | None = None) -> None:
        self.weeks: dict[tuple[str, int], dict[str, float]] = dict(weeks or {})

    def week(self, season: str, week: int) -> dict[str, float] | None:
        found = self.weeks.get((season, week))
        return dict(found) if found is not None else None

    def keep(self, season: str, week: int, projections: dict[str, float]) -> None:
        self.weeks[(season, week)] = dict(projections)


class FakeReserveLog:
    """Stands in for each week's reserve slots (`nfl/reserves.ReserveLog`): by league and week, in memory."""

    def __init__(self, weeks: dict[tuple[str, int], dict[str, bool]] | None = None) -> None:
        self.weeks: dict[tuple[str, int], dict[str, bool]] = dict(weeks or {})

    def week(self, league_id: str, week: int) -> dict[str, bool] | None:
        found = self.weeks.get((league_id, week))
        return dict(found) if found is not None else None

    def keep(self, league_id: str, week: int, reserved: dict[str, bool]) -> None:
        self.weeks[(league_id, week)] = dict(reserved)


class FakeGameProjectionLog:
    """Stands in for each game's pre-game projected line (`nba/pregame.GameProjectionLog`): by day, in memory."""

    def __init__(self, days: dict[date, dict[str, Kept]] | None = None) -> None:
        self.days: dict[date, dict[str, Kept]] = dict(days or {})
        self.writes = 0

    def day(self, day: date) -> dict[str, Kept]:
        return dict(self.days.get(day, {}))

    def keep(self, day: date, kept: dict[str, Kept]) -> None:
        self.writes += 1
        self.days[day] = dict(kept)


class FakeRankLog:
    """Stands in for each day's public ranks of a league's players (`competitions/perceived.RankLog`), in memory."""

    def __init__(
        self,
        kept: dict[tuple[str, date], dict[str, list[float]]] | None = None,
        reported: dict[tuple[str, date], dict[str, Reported]] | None = None,
    ) -> None:
        self.kept = dict(kept or {})
        self.reported = dict(reported or {})

    def signals(self, league_id: str, day: date) -> dict[str, list[float]]:
        return self.kept.get((league_id, day), {})

    def keep(self, league_id: str, day: date, signals: Mapping[str, Sequence[float]]) -> None:
        self.kept[(league_id, day)] = {key: list(found) for key, found in signals.items()}

    def reports(self, league_id: str, day: date) -> dict[str, Reported]:
        return dict(self.reported.get((league_id, day), {}))

    def keep_reports(self, league_id: str, day: date, reports: Mapping[str, Reported]) -> None:
        self.reported[(league_id, day)] = dict(reports)


class FakeOfferLog:
    """Stands in for the trade offers seen waiting in each league (`competitions/perceived.OfferLog`), in memory."""

    def __init__(self, kept: dict[str, list[Offered]] | None = None) -> None:
        self.kept = dict(kept or {})
        self.writes = 0

    def offers(self, league_id: str) -> list[Offered]:
        return list(self.kept.get(league_id, []))

    def keep(self, league_id: str, offers: Sequence[Offered]) -> None:
        self.writes += 1
        self.kept[league_id] = list(offers)


class FakeDayLog:
    """Stands in for each basketball day's record (`nba/day.DayLog`): statuses and minutes by day, in memory."""

    def __init__(
        self, statuses: dict[date, dict[str, str]] | None = None, minutes: dict[date, dict[str, float]] | None = None
    ) -> None:
        self.kept_statuses: dict[date, dict[str, str]] = dict(statuses or {})
        self.kept_minutes: dict[date, dict[str, float]] = dict(minutes or {})
        self.kept_pregame: dict[date, dict[str, str]] = {}
        self.kept_injuries: dict[str, list[Hurt]] = {}

    def statuses(self, day: date) -> dict[str, str]:
        return dict(self.kept_statuses.get(day, {}))

    def keep_statuses(self, day: date, statuses: dict[str, str]) -> None:
        self.kept_statuses[day] = dict(statuses)

    def pregame(self, day: date) -> dict[str, str]:
        return dict(self.kept_pregame.get(day, {}))

    def keep_pregame(self, day: date, statuses: dict[str, str]) -> None:
        self.kept_pregame[day] = dict(statuses)

    def minutes(self, day: date) -> dict[str, float]:
        return dict(self.kept_minutes.get(day, {}))

    def keep_minutes(self, day: date, minutes: dict[str, float]) -> None:
        self.kept_minutes[day] = dict(minutes)

    def injuries(self) -> dict[str, list[Hurt]]:
        return {key: list(rows) for key, rows in self.kept_injuries.items()}

    def keep_injuries(self, injuries: dict[str, list[Hurt]]) -> None:
        self.kept_injuries = {key: list(rows) for key, rows in injuries.items()}


class FakeVerdictStore:
    """Stands in for the store of calls on offers: each league's kept calls, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[KeptVerdict]] = {}

    def verdicts(self, scope: str) -> list[KeptVerdict]:
        return list(self._saved.get(scope, []))

    def save(self, scope: str, verdicts: list[KeptVerdict]) -> None:
        self._saved[scope] = list(verdicts)


class FakeForecastStore:
    """Stands in for the forecast store: each league's kept weeks, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[Json]] = {}

    def forecasts(self, scope: str) -> list[KeptForecast]:
        return [KeptForecast.model_validate(f) for f in self._saved.get(scope, [])]

    def save(self, scope: str, forecasts: list[KeptForecast]) -> None:
        self._saved[scope] = [f.model_dump(mode="json") for f in forecasts]

    def scopes(self) -> list[str]:
        return list(self._saved)


class FakeReplayStore:
    """Stands in for the replay store: each league's replayed weeks, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[Json]] = {}

    def weeks(self, scope: str) -> list[ReplayedWeek]:
        return [ReplayedWeek.model_validate(w) for w in self._saved.get(scope, [])]

    def save(self, scope: str, weeks: list[ReplayedWeek]) -> None:
        self._saved[scope] = [w.model_dump(mode="json") for w in weeks]


class FakeMarketCallStore:
    """Stands in for the market-call store: each league's calls, in memory."""

    def __init__(self) -> None:
        self._saved: dict[str, list[Json]] = {}

    def calls(self, scope: str) -> list[KeptMarketCall]:
        return [KeptMarketCall.model_validate(c) for c in self._saved.get(scope, [])]

    def save(self, scope: str, calls: list[KeptMarketCall]) -> None:
        self._saved[scope] = [c.model_dump(mode="json") for c in calls]
