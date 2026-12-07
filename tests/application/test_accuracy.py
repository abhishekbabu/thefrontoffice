"""Tests for keeping each week's forecast and grading the calls kept: `application/accuracy.py`."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta

from support.simulation import outcome
from support.stores import (
    FakeForecastStore,
    FakeMarketCallStore,
    FakeMoveStore,
    FakeReplayStore,
    FakeVerdictStore,
)

from thefrontoffice.application.accuracy import KEPT, AccuracyEngine, ForecastLog, forecast_scope
from thefrontoffice.application.decisions import DecisionLog, log_scope
from thefrontoffice.application.market_calls import MarketLog
from thefrontoffice.application.replays import Replays
from thefrontoffice.application.trade_log import KeptVerdicts, ReviewTradesEngine
from thefrontoffice.domain.errors import FrontOfficeError, NotFoundError
from thefrontoffice.domain.models import (
    MARKET_WAIT,
    CategoryLine,
    Forecast,
    KeptForecast,
    LoggedMove,
    LoggedTrade,
    MarginRange,
    MarketRead,
    MatchupInput,
    MovedPlayer,
    PlayedMatchup,
    PlayerDetail,
    ProjectedGame,
    Slate,
    Summary,
    TradedSide,
    TradeLog,
    WeekResult,
)

KEY = "nba-yahoo"
AT = datetime(2026, 11, 2, 18, tzinfo=UTC)


def _forecast(win: float, provisional: bool = False, **categories: float) -> Forecast:
    return Forecast(
        win=win,
        margin=MarginRange(low=-1, median=0, high=1),
        simulations=100,
        categories=categories,
        provisional=provisional,
    )


# ── keeping the forecast ───────────────────────────────────────────────


def test_a_weeks_first_forecast_is_kept_and_later_ones_are_not() -> None:
    log = ForecastLog(FakeForecastStore(), clock=lambda: AT)

    log.observe(KEY, "L1", 5, _forecast(0.4, BLK=0.3), begun=False)
    log.observe(KEY, "L1", 5, _forecast(0.9, BLK=0.8), begun=False)

    assert log.kept(KEY, "L1") == [KeptForecast(week=5, win=0.4, categories={"BLK": 0.3}, at=AT, begun=False)]


def test_a_forecast_first_read_mid_week_is_kept_noted_as_begun() -> None:
    log = ForecastLog(FakeForecastStore(), clock=lambda: AT)

    log.observe(KEY, "L1", 5, _forecast(0.4), begun=True)

    assert [f.begun for f in log.kept(KEY, "L1")] == [True]


def test_a_forecast_over_a_schedule_not_yet_final_is_not_kept() -> None:
    log = ForecastLog(FakeForecastStore())

    log.observe(KEY, "L1", 5, _forecast(0.4, provisional=True), begun=False)

    assert log.kept(KEY, "L1") == []


def test_only_the_latest_weeks_are_kept() -> None:
    log = ForecastLog(FakeForecastStore())

    for week in range(KEPT + 3):
        log.observe(KEY, "L1", week, _forecast(0.5), begun=False)

    assert [f.week for f in log.kept(KEY, "L1")][:1] == [3]


class _Failing(FakeForecastStore):
    def save(self, scope: str, forecasts: list[KeptForecast]) -> None:
        raise FrontOfficeError("disk full")


def test_a_forecast_that_cannot_be_kept_is_dropped_and_the_week_read_either_way() -> None:
    log = ForecastLog(_Failing())

    log.observe(KEY, "L1", 5, _forecast(0.4), begun=False)

    assert log.kept(KEY, "L1") == []


# ── settling and grading ───────────────────────────────────────────────


class _Weeks:
    """A league whose weeks 5 and 6 are settled — won 6-3, lost 3-6 — and week 7 still being played."""

    def __init__(self) -> None:
        self.opened: list[int] = []

    def week_of(self, league_id: str, week: int) -> Summary:
        self.opened.append(week)
        if week == 8:
            raise NotFoundError("no such week")
        if week == 7:
            return Summary()
        won = week == 5
        lines = [CategoryLine(name="BLK", mine="1", theirs="0", lead="mine" if won else "theirs")]
        return Summary(result=WeekResult(outcome="won" if won else "lost", won=6, lost=3), categories=lines)

    def games_of(self, league_id: str, week: int) -> Slate:
        return Slate()


def _kept(store: FakeForecastStore, *weeks: int) -> ForecastLog:
    log = ForecastLog(store, clock=lambda: AT)
    for week in weeks:
        log.observe(KEY, "L1", week, _forecast(0.25, BLK=0.35), begun=False)
    return log


def _streamer(week: int) -> LoggedMove:
    return LoggedMove(
        key=f"add:{week}",
        kind="waiver",
        title=f"Add S{week}",
        reason="",
        pickup="streamer",
        swings=["BLK"],
        into=[MovedPlayer(player_id=f"s{week}")],
        suggested_at=AT - timedelta(days=1),
        made_at=AT + timedelta(days=week),
        week=week,
    )


def _moves(*moves: LoggedMove) -> DecisionLog:
    store = FakeMoveStore()
    store.save(log_scope(KEY, "L1"), list(moves))
    return DecisionLog(store)


def test_settled_weeks_are_read_once_and_kept_with_their_result() -> None:
    store, weeks = FakeForecastStore(), _Weeks()
    log = _kept(store, 5, 6, 7, 8)
    engine = AccuracyEngine(key=KEY, forecasts=log, weeks=weeks, log=None, trades=None)

    found = engine.accuracy("L1")
    engine.accuracy("L1")

    assert [f.result for f in store.forecasts(forecast_scope(KEY, "L1"))] == [1.0, 0.0, None, None]
    # Weeks 7 and 8 are opened again; 5 and 6 were settled the first time.
    assert weeks.opened == [5, 6, 7, 8, 7, 8]
    assert found.weeks is not None and found.weeks.matchups == 2
    assert found.categories is not None and found.categories.matchups == 2
    assert found.since == AT


def test_streamers_are_graded_against_their_weeks_categories_newest_first() -> None:
    log = _kept(FakeForecastStore(), 5, 6)
    engine = AccuracyEngine(key=KEY, forecasts=log, weeks=_Weeks(), log=_moves(_streamer(5), _streamer(6)), trades=None)

    found = engine.accuracy("L1")

    assert [(call.week, call.hit) for call in found.calls] == [(6, False), (5, True)]
    assert [(g.kind, g.made, g.graded, g.hits) for g in found.grades] == [("streamer", 2, 2, 1)]
    assert found.since == AT - timedelta(days=1)


class _Trades:
    def __init__(self, error: FrontOfficeError | None = None) -> None:
        self.error = error

    def trades_made(self, league_id: str) -> TradeLog:
        if self.error:
            raise self.error
        side = TradedSide(players=["A"], player_ids=["a"], scored=10.0, games=2)
        return TradeLog(trades=[LoggedTrade(when=AT, team_id="b", team="B", gave=side, got=side)])


def _reviewed(error: FrontOfficeError | None = None) -> ReviewTradesEngine:
    return ReviewTradesEngine(_Trades(error), verdicts=KeptVerdicts(FakeVerdictStore(), KEY))


def test_trades_made_are_graded_beside_the_moves() -> None:
    found = AccuracyEngine(key=KEY, forecasts=None, weeks=None, log=None, trades=_reviewed()).accuracy("L1")

    assert [(g.kind, g.made) for g in found.grades] == [("trade", 1)]
    assert found.calls[0].since == 0.0


def test_a_trade_log_that_fails_grades_no_trades_rather_than_failing_the_page() -> None:
    found = AccuracyEngine(
        key=KEY, forecasts=None, weeks=None, log=None, trades=_reviewed(FrontOfficeError("down"))
    ).accuracy("L1")

    assert (found.grades, found.calls) == ([], [])


def test_a_league_whose_weeks_are_not_forecast_has_no_calibration() -> None:
    found = AccuracyEngine(key=KEY, forecasts=None, weeks=_Weeks(), log=None, trades=None).accuracy("L1")

    assert (found.weeks, found.categories, found.since) == (None, None, None)


def test_kept_weeks_that_cannot_be_opened_stay_unsettled() -> None:
    log = _kept(FakeForecastStore(), 5)

    found = AccuracyEngine(key=KEY, forecasts=log, weeks=None, log=None, trades=None).accuracy("L1")

    assert found.weeks is not None and found.weeks.matchups == 0


class _Projected:
    def __init__(self, error: FrontOfficeError | None = None) -> None:
        self.error = error

    def projected_games(self, league_id: str) -> tuple[str, list[ProjectedGame]]:
        if self.error:
            raise self.error
        return "Sleeper", [ProjectedGame(player_id="rb", player="RB", position="RB", week=1, projected=10, scored=14)]


def test_the_projections_kept_are_read_into_their_error_by_position() -> None:
    found = AccuracyEngine(
        key=KEY, forecasts=None, weeks=None, log=None, trades=None, projections=_Projected()
    ).accuracy("L1")

    assert found.projections is not None
    assert [(m.label, m.miss) for m in found.projections.positions] == [("RB", 4.0)]


def test_projections_that_fail_to_read_leave_the_error_out_rather_than_failing_the_page() -> None:
    engine = AccuracyEngine(
        key=KEY, forecasts=None, weeks=None, log=None, trades=None, projections=_Projected(FrontOfficeError("down"))
    )

    assert engine.accuracy("L1").projections is None


class _Player:
    """A league whose every player's drawer reads 20 a game lately, called hold."""

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        return PlayerDetail(
            player_id=player_id,
            name=player_id.upper(),
            position="PG",
            team="BOS",
            market=MarketRead(call="hold", recent=20.0, season=20.0, measure="pts"),
        )


def test_market_calls_are_graded_on_his_drawers_figure_once_the_wait_has_passed() -> None:
    store = FakeMarketCallStore()
    MarketLog(store, clock=lambda: AT).observe(
        KEY, "L1", [("k", "Kyrie", MarketRead(call="sell_high", recent=30.0, season=22.0, measure="pts"))]
    )
    markets = MarketLog(store, clock=lambda: AT + MARKET_WAIT)

    found = AccuracyEngine(
        key=KEY, forecasts=None, weeks=None, log=None, trades=None, markets=markets, players=_Player().player
    ).accuracy("L1")

    assert [(c.kind, c.hit, c.since) for c in found.calls] == [("market", True, -10.0)]
    assert found.since == AT


class _Replays:
    def __init__(self, error: FrontOfficeError | None = None) -> None:
        self.error = error

    def matchup_input(self, league_id: str, candidates: Sequence[str] = ()) -> MatchupInput | None:
        return None

    def played_weeks(self, league_id: str) -> list[int]:
        return [2]

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        if self.error:
            raise self.error
        matchup = MatchupInput(mine=(outcome("a", 20, 30, 40),), theirs=(outcome("b", 0, 5, 10),), seed=1)
        return [PlayedMatchup(week=week, matchup=matchup, mine=31.0, theirs=6.0)]


def test_the_replay_sits_apart_from_the_live_chances_and_a_failed_one_is_left_out() -> None:
    def engine(error: FrontOfficeError | None = None) -> AccuracyEngine:
        replays = Replays(FakeReplayStore(), _Replays(error), KEY)
        return AccuracyEngine(key=KEY, forecasts=None, weeks=None, log=None, trades=None, replays=replays)

    found = engine().accuracy("L1")

    assert found.weeks is None
    assert found.replayed is not None and found.replayed.matchups == 1
    assert engine(FrontOfficeError("down")).accuracy("L1").replayed is None


class _Hindcast(_Replays):
    """Weeks 2 to 4 rebuilt; yours won each, well ahead."""

    def played_weeks(self, league_id: str) -> list[int]:
        return [2, 3, 4]

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        matchup = MatchupInput(mine=(outcome("a", 20, 30, 40),), theirs=(outcome("b", 0, 5, 10),), seed=week)
        return [PlayedMatchup(week=week, matchup=matchup, mine=31.0, theirs=6.0, yours=True)]


def test_weeks_before_keeping_began_and_one_first_read_mid_week_are_filled_by_their_replay() -> None:
    store = FakeForecastStore()
    store.save(
        forecast_scope(KEY, "L1"),
        [
            KeptForecast(week=3, win=0.2, at=AT, result=1.0, begun=True),
            KeptForecast(week=4, win=0.3, at=AT, result=1.0, begun=False),
            KeptForecast(week=5, win=0.4, at=AT, result=0.0, begun=True),
        ],
    )
    replays = Replays(FakeReplayStore(), _Hindcast(), KEY, clock=lambda: AT + timedelta(days=30))

    found = AccuracyEngine(
        key=KEY, forecasts=ForecastLog(store), weeks=None, log=None, trades=None, replays=replays
    ).accuracy("L1")

    assert [(f.week, f.replayed) for f in found.history] == [(5, False), (4, False), (3, True), (2, True)]
    assert found.weeks is not None and found.weeks.matchups == 4
    # When the record began is the first call kept, not when a week was replayed.
    assert found.since == AT


def _settled_weeks(store: FakeForecastStore, league: str, weeks: int) -> None:
    store.save(
        forecast_scope(KEY, league),
        [KeptForecast(week=w, win=0.6, at=AT, result=1.0) for w in range(1, weeks + 1)],
    )


def test_a_league_too_thin_to_read_alone_is_shown_every_leagues_weeks_pooled() -> None:
    store = FakeForecastStore()
    _settled_weeks(store, "L1", 2)
    _settled_weeks(store, "L2", 12)

    thin = AccuracyEngine(key=KEY, forecasts=ForecastLog(store), weeks=None, log=None, trades=None).accuracy("L1")
    full = AccuracyEngine(key=KEY, forecasts=ForecastLog(store), weeks=None, log=None, trades=None).accuracy("L2")

    assert thin.pooled is not None and (thin.pooled.matchups, thin.pooled_leagues) == (14, 2)
    assert (full.pooled, full.pooled_leagues) == (None, 0)


def test_a_league_with_no_tie_to_forecast_and_nothing_kept_has_no_week_calibration() -> None:
    def engine(found: MatchupInput | None) -> AccuracyEngine:
        return AccuracyEngine(
            key=KEY,
            forecasts=ForecastLog(FakeForecastStore()),
            weeks=None,
            log=None,
            trades=None,
            matchups=lambda league_id: found,
        )

    tie = MatchupInput(mine=(outcome("a", 1, 2),), theirs=(outcome("b", 1, 2),))

    assert engine(None).accuracy("L1").weeks is None
    assert engine(tie).accuracy("L1").weeks is not None


def test_a_league_whose_tie_cannot_be_read_is_still_read_as_forecast() -> None:
    def failing(league_id: str) -> MatchupInput | None:
        raise FrontOfficeError("down")

    engine = AccuracyEngine(
        key=KEY, forecasts=ForecastLog(FakeForecastStore()), weeks=None, log=None, trades=None, matchups=failing
    )

    assert engine.accuracy("L1").weeks is not None
