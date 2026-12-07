"""Tests for grading the app's calls against what followed: `domain/models/accuracy.py`."""

from datetime import UTC, datetime, timedelta

import pytest

from thefrontoffice.domain.models import (
    CategoryLine,
    KeptForecast,
    KeptMarketCall,
    LoggedMove,
    LoggedTrade,
    MarketCall,
    MovedPlayer,
    Pickup,
    ProjectedGame,
    ReplayedWeek,
    TradedSide,
    TradeLog,
    WeekResult,
    calibrate_categories,
    calibrate_replay,
    calibrate_weeks,
    grade_market,
    grade_streamers,
    grade_trades,
    grades,
    miss_and_lean,
    projection_errors,
    week_history,
)

AT = datetime(2026, 11, 2, 18, tzinfo=UTC)


def _week(week: int, win: float, result: float | None, **categories: tuple[float, float | None]) -> KeptForecast:
    """A kept week: its chance, its result, and each category's chance and result."""
    return KeptForecast(
        week=week,
        win=win,
        at=AT,
        result=result,
        categories={name: chance for name, (chance, _) in categories.items()},
        category_results={name: won for name, (_, won) in categories.items() if won is not None},
    )


def _added(week: int | None, pickup: Pickup | None = "streamer", swings: list[str] | None = None) -> LoggedMove:
    return LoggedMove(
        key=f"add:{week}",
        kind="waiver",
        title="Add Ware, drop Clarke",
        reason="",
        pickup=pickup,
        swings=swings or [],
        into=[MovedPlayer(player_id="w", name="Ware")],
        suggested_at=AT,
        made_at=AT + timedelta(days=week or 0),
        week=week,
    )


# ── settling a week ─────────────────────────────────────────────────────


def test_a_settled_week_reads_its_result_and_each_category_it_gave_a_chance_on() -> None:
    kept = _week(5, 0.6, None, BLK=(0.4, None), AST=(0.7, None))
    lines = [
        CategoryLine(name="BLK", mine="30", theirs="22", lead="mine"),
        CategoryLine(name="AST", mine="100", theirs="100", lead="even"),
        CategoryLine(name="ST", mine="9", theirs="12", lead="theirs"),
    ]

    settled = kept.settled(WeekResult(outcome="won", won=5, lost=3, tied=1), lines)

    # ST had no chance kept, so it is not a result to read one against.
    assert (settled.result, settled.category_results) == (1.0, {"BLK": 1.0, "AST": 0.5})


def test_a_points_week_settles_on_its_outcome_alone() -> None:
    settled = _week(5, 0.6, None).settled(WeekResult.on_points(98.0, 104.5), [])

    assert (settled.result, settled.category_results) == (0.0, {})


# ── calibration ────────────────────────────────────────────────────────


def test_only_settled_weeks_are_calibrated_a_tenth_apart() -> None:
    kept = [_week(1, 0.25, 1.0), _week(2, 0.22, 0.0), _week(3, 0.75, 1.0), _week(4, 0.5, None)]

    found = calibrate_weeks(kept)

    assert found.matchups == 3
    assert [(b.low, b.matchups, b.won) for b in found.buckets] == [(0.2, 2, 0.5), (0.7, 1, 1.0)]


def test_categories_are_calibrated_each_as_its_own_call() -> None:
    kept = [_week(1, 0.6, 1.0, BLK=(0.35, 1.0), AST=(0.8, 1.0)), _week(2, 0.4, 0.0, BLK=(0.3, 0.0), AST=(0.85, None))]

    found = calibrate_categories(kept)

    assert found is not None
    assert found.matchups == 3
    assert [(b.low, b.matchups) for b in found.buckets] == [(0.3, 2), (0.8, 1)]
    assert found.buckets[0].predicted == pytest.approx(0.325)


def test_a_league_won_on_points_has_no_category_calibration() -> None:
    assert calibrate_categories([_week(1, 0.6, 1.0)]) is None


# ── streamers ──────────────────────────────────────────────────────────


def test_a_streamer_is_right_where_a_category_it_was_added_for_was_won() -> None:
    kept = [_week(5, 0.5, 0.0, BLK=(0.4, 1.0), ST=(0.5, 0.0)), _week(6, 0.5, 1.0, BLK=(0.4, 0.0), ST=(0.5, 0.0))]

    found = grade_streamers([_added(5, swings=["BLK", "ST"]), _added(6, swings=["BLK", "ST"])], kept)

    # Week 5 was lost, but the streamer was for blocks, and they were won.
    assert [(call.week, call.hit, call.categories) for call in found] == [(5, True, ["BLK"]), (6, False, [])]


def test_a_streamer_in_a_points_week_is_right_where_the_week_was_won() -> None:
    found = grade_streamers([_added(5), _added(6)], [_week(5, 0.4, 1.0), _week(6, 0.7, 0.0)])

    assert [call.hit for call in found] == [True, False]


def test_a_streamer_is_ungraded_until_its_week_is_settled_or_where_none_was_kept() -> None:
    found = grade_streamers([_added(5), _added(7), _added(None)], [_week(5, 0.4, None)])

    assert [(call.week, call.hit) for call in found] == [(5, None), (7, None), (None, None)]


def test_keepers_and_moves_not_yet_made_are_not_streamers_graded() -> None:
    pending = _added(5).model_copy(update={"made_at": None})

    assert grade_streamers([_added(5, pickup="keeper"), _added(5, pickup=None), pending], [_week(5, 0.5, 1.0)]) == []


# ── trades ─────────────────────────────────────────────────────────────


def _trade(gave: float | None, got: float | None) -> LoggedTrade:
    return LoggedTrade(
        when=AT,
        team_id="b",
        team="B",
        gave=TradedSide(players=["Kyrie"], player_ids=["k"], scored=gave, games=3),
        got=TradedSide(players=["Ware", "Clarke"], player_ids=["w", "c"], scored=got, games=3),
    )


def test_a_trade_is_right_where_you_are_ahead_since_counting_a_side_yet_to_play_as_nothing() -> None:
    log = TradeLog(
        trades=[_trade(40.0, 52.1), _trade(40.0, 31.0), _trade(None, 12.0), _trade(None, None)], measure="value"
    )

    found = grade_trades(log)

    assert [(call.since, call.hit) for call in found] == [
        (pytest.approx(12.1), True),
        (-9.0, False),
        (12.0, True),
        (None, None),
    ]
    assert found[0].title == "Kyrie → Ware, Clarke"
    assert {call.measure for call in found} == {"value"}


# ── grades ─────────────────────────────────────────────────────────────


def test_grades_count_each_kind_made_graded_and_right() -> None:
    streamers = grade_streamers(
        [_added(5), _added(6), _added(7)], [_week(5, 0.4, 1.0), _week(6, 0.4, 0.0), _week(7, 0.4, None)]
    )
    trades = grade_trades(TradeLog(trades=[_trade(40.0, 52.0)]))

    found = grades([*streamers, *trades])

    assert [(g.kind, g.made, g.graded, g.hits) for g in found] == [("streamer", 3, 2, 1), ("trade", 1, 1, 1)]


def test_no_call_made_grades_nothing() -> None:
    assert grades([]) == []


# ── projection error ───────────────────────────────────────────────────


def _game(pid: str, position: str, projected: float, scored: float) -> ProjectedGame:
    return ProjectedGame(
        player_id=pid, player=pid.upper(), position=position, week=1, projected=projected, scored=scored
    )


def test_projection_error_is_read_by_position_and_by_player_furthest_first() -> None:
    games = [
        _game("rb", "RB", 10.0, 16.0),
        _game("rb", "RB", 10.0, 12.0),
        _game("wr", "WR", 20.0, 19.0),
        _game("te", "TE", 8.0, 2.0),
        _game("bench", "TE", 0.0, 5.0),
    ]

    found = projection_errors("Sleeper", games)

    # A game projected nothing counts for nothing: it has no miss to read.
    assert (found.source, found.games) == ("Sleeper", 4)
    assert [(m.label, m.games, m.miss) for m in found.positions] == [("TE", 1, 6.0), ("RB", 2, 4.0), ("WR", 1, 1.0)]
    assert [(m.player_id, m.lean) for m in found.players] == [
        ("te", pytest.approx(-0.75)),
        ("rb", pytest.approx(0.4)),
        ("wr", pytest.approx(-0.05)),
    ]


def test_no_game_projected_reads_as_no_error_at_all() -> None:
    found = projection_errors("FPL xP", [_game("x", "MID", 0.0, 2.0)])

    assert (found.games, found.positions, found.players) == (0, [], [])


# ── market calls and replays ───────────────────────────────────────────


def _priced(call: MarketCall, then: float, later: float | None, measure: str = "pts") -> KeptMarketCall:
    return KeptMarketCall(player_id="k", player="Kyrie", call=call, then=then, measure=measure, at=AT, later=later)


def test_a_sell_is_right_where_his_figure_fell_and_a_buy_where_it_rose() -> None:
    found = grade_market(
        [
            _priced("sell_high", 30.0, 24.0),
            _priced("sell_high", 30.0, 33.0),
            _priced("buy_low", 12.0, 18.0, measure="value"),
            _priced("buy_low", 12.0, None),
            _priced("hold", 12.0, 18.0),
        ]
    )

    assert [(c.title, c.hit, c.since, c.measure) for c in found] == [
        ("Sell Kyrie", True, -6.0, "points"),
        ("Sell Kyrie", False, 3.0, "points"),
        ("Buy Kyrie", True, 6.0, "value"),
        ("Buy Kyrie", None, None, "points"),
    ]


def test_replayed_weeks_are_calibrated_as_one_run_of_matchups() -> None:
    weeks = [ReplayedWeek(week=2, calls=[(0.25, 1.0), (0.75, 1.0)]), ReplayedWeek(week=3, calls=[(0.22, 0.0)])]

    found = calibrate_replay(weeks)

    assert found.matchups == 3
    assert [(b.low, b.matchups) for b in found.buckets] == [(0.2, 2), (0.7, 1)]


def test_a_source_reading_low_misses_by_the_average_gap_and_leans_by_the_total() -> None:
    """Off by 2 and 6 is a miss of 4; 28 scored on 20 projected is a lean of +40%."""
    miss, lean = miss_and_lean([(12.0, 10.0), (16.0, 10.0)])
    assert miss == pytest.approx(4.0)
    assert lean == pytest.approx(0.4)


def test_a_source_that_projected_nothing_has_no_lean() -> None:
    assert miss_and_lean([(3.0, 0.0)]) == (3.0, 0.0)


def _call(week: int, begun: bool | None, replayed: bool = False) -> KeptForecast:
    return KeptForecast(week=week, win=0.5, at=AT, result=1.0, begun=begun, replayed=replayed)


@pytest.mark.parametrize(
    ("begun", "read"),
    [(False, "call"), (None, "call"), (True, "replay")],
    ids=["called before the week", "start not noted", "first read mid-week"],
)
def test_a_weeks_call_stands_unless_it_came_mid_week_and_a_replay_can_stand_in(begun: bool | None, read: str) -> None:
    [found] = week_history([_call(4, begun)], [_call(4, False, replayed=True)])

    assert found.replayed == (read == "replay")


def test_weeks_with_only_a_call_or_only_a_replay_are_each_read_oldest_first() -> None:
    found = week_history([_call(5, True), _call(3, False)], [_call(2, False, replayed=True)])

    assert [(f.week, f.replayed) for f in found] == [(2, True), (3, False), (5, False)]
