"""Tests for the week as margins: `application/contest.py`."""

from datetime import date

from thefrontoffice.application.contest import chase_or_concede, contest, figure
from thefrontoffice.domain.models import (
    Action,
    CategoryLine,
    CategoryMatchup,
    Forecast,
    ItemMark,
    MarginRange,
    MatchupInput,
    ScoredCategory,
    Side,
    Spot,
    Summary,
)

SCORED = (ScoredCategory("PTS", "pts"), ScoredCategory("FG%", "fgm", "fga", places=3), ScoredCategory("BLK", "blk"))
CATEGORIES = MatchupInput(
    mine=(), theirs=(), categories=CategoryMatchup(("pts", "fgm", "fga", "blk"), SCORED, (), (), (), ())
)
POINTS = MatchupInput(mine=(), theirs=())
MARGIN = MarginRange(low=-2, median=1, high=3)


def _stream(key: str, *swings: str, hidden: bool = False) -> Action:
    return Action(
        kind="waiver",
        urgency="soon",
        title=f"Add {key}",
        reason="",
        key=key,
        swings=list(swings),
        mark=ItemMark(hidden="dismissed" if hidden else None),
    )


def _forecast(chances: dict[str, float] | None = None) -> Forecast:
    return Forecast(
        win=0.6,
        margin=MARGIN,
        simulations=100,
        categories=chances or {},
        projected={"PTS": (512.4, 498.0), "FG%": (0.4781, 0.462)},
    )


def test_a_categories_week_is_one_margin_per_category_in_the_leagues_order() -> None:
    summary = Summary(categories=[CategoryLine(name="PTS", mine="300", theirs="310")])

    found = contest(summary, _forecast({"BLK": 0.99, "FG%": 0.1, "PTS": 0.5}), CATEGORIES)

    assert found.format == "categories" and found.win == 0.6
    assert [(line.name, line.standing, line.locked) for line in found.lines] == [
        ("PTS", "close", False),
        ("FG%", "lost", False),
        ("BLK", "safe", True),
    ]
    pts, fg, blk = found.lines
    assert (pts.mine, pts.theirs, pts.projected_mine, pts.projected_theirs) == ("300", "310", "512", "498")
    assert (fg.projected_mine, fg.projected_theirs) == (".478", ".462")
    assert (blk.mine, blk.projected_mine) == ("", "")


def test_a_category_the_forecast_did_not_play_is_left_out() -> None:
    assert [line.name for line in contest(Summary(), _forecast({"PTS": 0.5}), CATEGORIES).lines] == ["PTS"]


def test_a_move_turns_only_the_close_categories_it_swings_most_turning_first() -> None:
    summary = Summary(
        actions=[_stream("one", "PTS", "BLK"), _stream("two", "PTS", "FG%"), _stream("none", "BLK"), _stream("x")]
    )

    found = contest(summary, _forecast({"PTS": 0.5, "FG%": 0.4, "BLK": 0.99}), CATEGORIES)

    assert [(m.key, m.flips) for m in found.moves] == [("two", ["PTS", "FG%"]), ("one", ["PTS"])]


def test_a_move_carries_the_day_it_is_made_for() -> None:
    dated = _stream("dated", "PTS").model_copy(update={"day": date(2026, 2, 12)})

    found = contest(Summary(actions=[dated, _stream("any", "PTS")]), _forecast({"PTS": 0.5}), CATEGORIES)

    assert [(m.key, m.day) for m in found.moves] == [("dated", date(2026, 2, 12)), ("any", None)]


def test_a_move_the_manager_hid_turns_nothing() -> None:
    summary = Summary(actions=[_stream("gone", "PTS", hidden=True)])

    assert contest(summary, _forecast({"PTS": 0.5}), CATEGORIES).moves == []


def test_a_points_week_is_one_margin_and_the_moves_that_raise_the_chance() -> None:
    up = Action(kind="lineup", urgency="soon", title="Start X", reason="", key="x", win_change=0.02)
    more = Action(kind="lineup", urgency="soon", title="Start Y", reason="", win_change=0.05)
    down = Action(kind="lineup", urgency="soon", title="Start Z", reason="", key="z", win_change=-0.01)

    found = contest(Summary(actions=[up, more, down]), _forecast(), POINTS)

    assert (found.format, found.win, found.margin, found.lines) == ("points", 0.6, MARGIN, [])
    assert [(m.key, m.win_change, m.flips) for m in found.moves] == [("Start Y", 0.05, []), ("x", 0.02, [])]


def test_a_figure_is_printed_as_the_league_prints_it() -> None:
    assert (figure(41.6, None), figure(0.4781, 3), figure(1.0, 3)) == ("42", ".478", "1.000")


def test_each_side_carries_the_games_its_lineup_has_left_where_the_rows_say() -> None:
    def side(*games: int | None) -> Side:
        return Side(name="", lineup=[Spot(player="", detail="", value="", games_left=g) for g in games])

    found = contest(Summary(mine=side(3, None, 4), opponent=side(None)), _forecast(), POINTS)

    assert (found.games_mine, found.games_theirs) == (7, None)


def test_a_sides_starts_its_slots_can_seat_count_over_its_rows_games() -> None:
    rows = [Spot(player="", detail="", value="", games_left=4), Spot(player="", detail="", value="", games_left=3)]

    found = contest(
        Summary(mine=Side(name="", lineup=rows, starts_left=5), opponent=Side(name="", lineup=rows)),
        _forecast(),
        POINTS,
    )

    assert (found.games_mine, found.games_theirs) == (5, 7)


def test_a_categories_week_chases_the_close_ones_and_concedes_the_lost() -> None:
    item = chase_or_concede(_forecast({"PTS": 0.5, "FG%": 0.05, "BLK": 0.99}), CATEGORIES)

    assert item is not None and item.key == "contest:chase:PTS:concede:FG%"


def test_nothing_to_chase_or_nothing_to_concede_is_no_item_and_a_points_week_none() -> None:
    assert chase_or_concede(_forecast({"PTS": 0.5, "BLK": 0.99}), CATEGORIES) is None
    assert chase_or_concede(_forecast({"FG%": 0.05, "BLK": 0.99}), CATEGORIES) is None
    assert chase_or_concede(_forecast({"PTS": 0.5, "FG%": 0.05}), POINTS) is None
