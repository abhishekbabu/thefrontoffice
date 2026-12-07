"""Tests for keeping each week's forecast and grading the calls kept: `application/accuracy.py`."""

from datetime import UTC, datetime, timedelta

from support.stores import FakeForecastStore, FakeMoveStore, FakeVerdictStore

from thefrontoffice.application.accuracy import KEPT, AccuracyEngine, ForecastLog, forecast_scope
from thefrontoffice.application.decisions import DecisionLog, log_scope
from thefrontoffice.application.trade_log import KeptVerdicts, ReviewTradesEngine
from thefrontoffice.domain.errors import FrontOfficeError, NotFoundError
from thefrontoffice.domain.models import (
    CategoryLine,
    Forecast,
    KeptForecast,
    LoggedMove,
    LoggedTrade,
    MarginRange,
    MovedPlayer,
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

    log.observe(KEY, "L1", 5, _forecast(0.4, BLK=0.3))
    log.observe(KEY, "L1", 5, _forecast(0.9, BLK=0.8))

    assert log.kept(KEY, "L1") == [KeptForecast(week=5, win=0.4, categories={"BLK": 0.3}, at=AT)]


def test_a_forecast_over_a_schedule_not_yet_final_is_not_kept() -> None:
    log = ForecastLog(FakeForecastStore())

    log.observe(KEY, "L1", 5, _forecast(0.4, provisional=True))

    assert log.kept(KEY, "L1") == []


def test_only_the_latest_weeks_are_kept() -> None:
    log = ForecastLog(FakeForecastStore())

    for week in range(KEPT + 3):
        log.observe(KEY, "L1", week, _forecast(0.5))

    assert [f.week for f in log.kept(KEY, "L1")][:1] == [3]


class _Failing(FakeForecastStore):
    def save(self, scope: str, forecasts: list[KeptForecast]) -> None:
        raise FrontOfficeError("disk full")


def test_a_forecast_that_cannot_be_kept_is_dropped_and_the_week_read_either_way() -> None:
    log = ForecastLog(_Failing())

    log.observe(KEY, "L1", 5, _forecast(0.4))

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
        log.observe(KEY, "L1", week, _forecast(0.25, BLK=0.35))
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
