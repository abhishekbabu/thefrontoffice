"""How good the app's calls have been: each week's chance read against its result, and the streamers and trades
made read against what followed.

Every read of the week keeps the week's chance the first time it is forecast
(`ForecastLog.observe`), as the week stood then: a chance read again late in a
week, with most of it played, says little about the forecast. A schedule not
yet final is not kept: its chance is priced over games still to be added.
The week's result is read once it is settled, from the week as the league
shows it (`WeekBrowsingProvider.week_of`), and kept beside the chance, so a
settled week is read from the league only once.

A week no call was kept for before it began — before keeping started, or
first read mid-week — is filled by its replay where the competition can rebuild
it (`Replays`), marked as one (`KeptForecast.replayed`): a hindcast, not a call.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from thefrontoffice.application.answers import scope
from thefrontoffice.application.decisions import DecisionLog
from thefrontoffice.application.market_calls import MarketLog
from thefrontoffice.application.replays import Replays
from thefrontoffice.application.trade_log import ReviewTradesEngine
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import (
    THIN,
    Accuracy,
    Calibration,
    Forecast,
    GradedCall,
    KeptForecast,
    KeptMarketCall,
    MatchupInput,
    PlayerDetail,
    ProjectionErrors,
    ReplayedWeek,
    calibrate_categories,
    calibrate_replay,
    calibrate_weeks,
    grade_market,
    grade_streamers,
    grade_trades,
    grades,
    projection_errors,
    week_history,
)
from thefrontoffice.domain.ports import (
    ForecastStore,
    ProjectionHistoryProvider,
    WeekBrowsingProvider,
)

logger = logging.getLogger(__name__)

KEPT = 60
"""Weeks kept per league, newest: more than any season has."""


def forecast_scope(key: str, league_id: str) -> str:
    """Where one league's forecasts are kept, under the competition's registry key."""
    return scope("forecasts", key, league_id)


class ForecastLog:
    """Keeps each league's chance of each week, as first forecast, and the week's result once settled."""

    def __init__(self, store: ForecastStore, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._store = store
        self._clock = clock

    def observe(self, key: str, league_id: str, week: int, forecast: Forecast, begun: bool) -> None:
        """Keep `forecast` as `week`'s where none is kept for it yet and its schedule is final, noting whether
        any of the week had been played (`begun`): a replay of it then stands in for the call.

        A failure to keep it is logged and dropped: the week is read either way.
        """
        if forecast.provisional:
            return
        where = forecast_scope(key, league_id)
        try:
            kept = self._store.forecasts(where)
            if any(f.week == week for f in kept):
                return
            found = KeptForecast(
                week=week, win=forecast.win, categories=forecast.categories, at=self._clock(), begun=begun
            )
            self._store.save(where, [*kept, found][-KEPT:])
        except FrontOfficeError as e:
            logger.warning(f"Not keeping week {week}'s forecast: {e}")

    def kept(self, key: str, league_id: str) -> list[KeptForecast]:
        """Every week kept, oldest first."""
        return self._store.forecasts(forecast_scope(key, league_id))

    def pooled(self) -> tuple[int, list[KeptForecast]]:
        """Every league's settled weeks, and how many leagues settled any: as each league's own page settled them."""
        found = [[f for f in self._store.forecasts(where) if f.result is not None] for where in self._store.scopes()]
        return sum(1 for weeks in found if weeks), [f for weeks in found for f in weeks]

    def save(self, key: str, league_id: str, forecasts: list[KeptForecast]) -> None:
        self._store.save(forecast_scope(key, league_id), forecasts)


class AccuracyEngine:
    """One league's record: its weeks' chances against their results, and its calls against what followed.

    `forecasts` is None for a competition whose weeks are not forecast, `weeks` for one whose settled weeks
    cannot be opened (its forecasts then stay unsettled), `log` where no moves are kept, `trades` for one
    whose trades made cannot be read back, `projections` for one that keeps no projections from before games,
    `replays` for one whose finished weeks cannot be rebuilt, and `markets` where no market calls are kept —
    `players` reads a player's drawer, whose figure now a call is graded on.
    """

    def __init__(
        self,
        *,
        key: str,
        forecasts: ForecastLog | None,
        weeks: WeekBrowsingProvider | None,
        log: DecisionLog | None,
        trades: ReviewTradesEngine | None,
        projections: ProjectionHistoryProvider | None = None,
        matchups: Callable[[str], MatchupInput | None] | None = None,
        replays: Replays | None = None,
        markets: MarketLog | None = None,
        players: Callable[[str, str], PlayerDetail] | None = None,
    ) -> None:
        self.projections = projections
        self.matchups = matchups
        self.replays = replays
        self.markets = markets
        self.players = players
        self.key = key
        self.forecasts = forecasts
        self.weeks = weeks
        self.log = log
        self.trades = trades

    def accuracy(self, league_id: str) -> Accuracy:
        """Every record kept for the league, settled where it can be, and graded."""
        kept = self._settled(league_id)
        replays = self._replays(league_id)
        history = week_history(kept, [w.yours for w in replays or [] if w.yours is not None])
        moves = self.log.made(self.key, league_id) if self.log is not None else []
        priced = self._priced(league_id)
        calls = sorted(
            [*grade_streamers(moves, history), *self._trades(league_id), *grade_market(priced)],
            key=lambda call: call.at,
            reverse=True,
        )
        starts = [f.at for f in kept] + [m.suggested_at for m in moves] + [c.at for c in priced]
        weeks = self._weeks(league_id, history)
        leagues, pooled = self._pooled(weeks)
        return Accuracy(
            since=min(starts) if starts else None,
            weeks=weeks,
            pooled=pooled,
            pooled_leagues=leagues,
            categories=calibrate_categories(history),
            grades=grades(calls),
            calls=calls,
            projections=self._projections(league_id),
            replayed=calibrate_replay(replays) if replays else None,
            history=history[::-1] if weeks is not None else [],
        )

    def _weeks(self, league_id: str, kept: list[KeptForecast]) -> Calibration | None:
        """The league's chances against its results; None where its weeks are not forecast — a competition that
        forecasts none, or a league in one that has no tie to forecast (`matchups`) and has kept none."""
        if self.forecasts is None:
            return None
        if not kept and self.matchups is not None:
            try:
                if self.matchups(league_id) is None:
                    return None
            except FrontOfficeError as e:
                logger.warning(f"Reading the league as forecast: {e}")
        return calibrate_weeks(kept)

    def _pooled(self, weeks: Calibration | None) -> tuple[int, Calibration | None]:
        """Every league's settled weeks pooled, where this league's are too thin and the pool holds more."""
        if self.forecasts is None or weeks is None or weeks.matchups >= THIN:
            return 0, None
        leagues, pooled = self.forecasts.pooled()
        if len(pooled) <= weeks.matchups:
            return 0, None
        return leagues, calibrate_weeks(pooled)

    def _priced(self, league_id: str) -> list[KeptMarketCall]:
        if self.markets is None:
            return []
        players = self.players
        read = (lambda player_id: players(league_id, player_id).market) if players is not None else None
        return self.markets.graded(self.key, league_id, read)

    def _replays(self, league_id: str) -> list[ReplayedWeek] | None:
        if self.replays is None:
            return None
        try:
            return self.replays.weeks(league_id)
        except FrontOfficeError as e:
            logger.warning(f"Showing no replay: {e}")
            return None

    def _projections(self, league_id: str) -> ProjectionErrors | None:
        if self.projections is None:
            return None
        try:
            return projection_errors(*self.projections.projected_games(league_id))
        except FrontOfficeError as e:
            logger.warning(f"Showing no projection error: {e}")
            return None

    def _settled(self, league_id: str) -> list[KeptForecast]:
        """The kept forecasts, each week the league now shows settled given its result, and kept so."""
        if self.forecasts is None:
            return []
        kept = self.forecasts.kept(self.key, league_id)
        if self.weeks is None:
            return kept
        settled = [self._settle(league_id, f) if f.result is None else f for f in kept]
        if settled != kept:
            self.forecasts.save(self.key, league_id, settled)
        return settled

    def _settle(self, league_id: str, kept: KeptForecast) -> KeptForecast:
        if self.weeks is None:
            return kept
        try:
            week = self.weeks.week_of(league_id, kept.week)
        except FrontOfficeError as e:
            logger.warning(f"Leaving week {kept.week}'s forecast unsettled: {e}")
            return kept
        return kept.settled(week.result, week.categories) if week.result is not None else kept

    def _trades(self, league_id: str) -> list[GradedCall]:
        if self.trades is None:
            return []
        try:
            return grade_trades(self.trades.log(league_id))
        except FrontOfficeError as e:
            logger.warning(f"Grading no trades: {e}")
            return []
