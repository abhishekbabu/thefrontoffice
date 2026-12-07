"""Tests for a basketball week as the simulation reads it: `competitions/nba/forecast.py`."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import date

import pytest
from support.nba import make_player

from thefrontoffice.adapters.outbound.competitions.nba.forecast import (
    Week,
    active_slots,
    board,
    categories,
    chase,
    entering,
    games_left,
    moved,
    points,
    points_of,
    starts,
    undone,
    values_of,
    wire,
)
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    CATEGORIES,
    FIELD_GOALS,
    POINTS,
    TURNOVERS,
    line,
)
from thefrontoffice.adapters.outbound.competitions.nba.week import Today
from thefrontoffice.adapters.outbound.competitions.nba.worth import Valuer, category_value
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    MatchupSide,
    Pairing,
    StatCategory,
    YahooPlayer,
)
from thefrontoffice.domain.errors import UnsupportedError
from thefrontoffice.domain.models import Action, ScoreRange

NIGHTS = ("2026-02-12", "2026-02-13", "2026-02-14")


def _night(day: str, home: str = "DEN", away: str = "LAL") -> ScheduledGame:
    return ScheduledGame(week=1, date=day, home=home, away=away, status="pre_game")


def _game(**stats: float) -> NBAGameLog:
    return NBAGameLog(player_id="p", date="2026-02-01", opponent="BOS", stats=stats)


def _week(
    logs: Mapping[str, list[NBAGameLog]] | None = None,
    *,
    left: tuple[ScheduledGame, ...] = tuple(_night(day) for day in NIGHTS),
    returns: Mapping[str, date] | None = None,
    weekly: bool = False,
) -> Week:
    found = logs or {}
    return Week(games=lambda p: found.get(p.name, []), left=left, returns=returns or {}, weekly=weekly, seed=1)


def _counts(
    roster: list[YahooPlayer], week: Week, slots: int, worth: Mapping[str, float] | None = None
) -> dict[str, int]:
    return starts(roster, week, slots, worth or {})


# ── who plays which games ───────────────────────────────────────────────


def test_every_player_whose_club_plays_starts_each_of_its_games_while_there_are_slots() -> None:
    roster = [make_player("A", team="DEN", selected_position="C"), make_player("B", team="BOS", selected_position="PG")]

    assert _counts(roster, _week(), slots=2) == {"a": 3}


def test_on_a_crowded_night_only_the_best_the_slots_hold_start() -> None:
    roster = [
        make_player("Star", team="DEN", selected_position="C"),
        make_player("Role", team="LAL", selected_position="BN"),
    ]

    counts = _counts(roster, _week(), slots=1, worth={"star": 40.0, "role": 15.0})

    assert counts == {"star": 3}


def test_on_a_night_the_leagues_slots_seat_only_who_fits_them() -> None:
    """One C slot and one PG: the better centre starts, and the guard beside him, never a second centre."""
    roster = [
        make_player("Big", position="C", team="DEN", selected_position="C"),
        make_player("Other Big", position="C", team="LAL", selected_position="BN"),
        make_player("Guard", position="PG", team="LAL", selected_position="PG"),
    ]
    week = replace(_week(), lineup=("C", "PG"))

    counts = _counts(roster, week, slots=3, worth={"big": 30.0, "other-big": 25.0, "guard": 10.0})

    assert counts == {"big": 3, "guard": 3}
    assert _counts(roster, _week(), slots=3) == {"big": 3, "other-big": 3, "guard": 3}


def test_nobody_on_an_injured_slot_plays() -> None:
    roster = [make_player("A", team="DEN", selected_position="IL", status="O")]

    assert _counts(roster, _week(), slots=10) == {}


def test_a_player_ruled_out_plays_from_the_day_he_is_expected_back() -> None:
    hurt = make_player("A", team="DEN", selected_position="C", status="O")
    unknown = make_player("B", team="LAL", selected_position="PF", status="INJ")

    counts = _counts([hurt, unknown], _week(returns={"a": date(2026, 2, 13)}), slots=10)

    assert counts == {"a": 2}


def test_a_day_to_day_player_plays() -> None:
    assert _counts([make_player("A", team="DEN", selected_position="C", status="GTD")], _week(), slots=1) == {"a": 3}


def test_where_lineups_are_set_for_the_week_todays_starters_play_every_game_and_the_bench_none() -> None:
    roster = [
        make_player("Starter", team="DEN", selected_position="C"),
        make_player("Other", team="LAL", selected_position="PF"),
        make_player("Bench", team="LAL", selected_position="BN"),
    ]

    counts = _counts(roster, _week(weekly=True), slots=1)

    assert counts == {"starter": 3, "other": 3}


def test_where_no_roster_fills_a_slot_today_everyone_who_plays_counts() -> None:
    roster = [make_player("A", team="DEN"), make_player("B", team="LAL")]

    assert _counts(roster, _week(), slots=0) == {"a": 3, "b": 3}


def test_a_game_with_no_readable_date_is_no_night() -> None:
    assert _counts([make_player("A", team="DEN", selected_position="C")], _week(left=(_night("TBD"),)), slots=1) == {}


def test_a_side_starts_as_many_as_the_fuller_lineup_holds() -> None:
    mine = [make_player("A", selected_position="PG"), make_player("B", selected_position="BN")]
    theirs = [make_player("C", selected_position="PG"), make_player("D", selected_position="C")]
    theirs.append(make_player("E", selected_position="IL"))

    assert active_slots(mine, theirs) == 2


# ── what is on the board ────────────────────────────────────────────────


def test_the_board_reads_counts_and_a_percentages_makes_over_attempts() -> None:
    side = MatchupSide("t.1", "Mine", "5", {"9004003": "109/218", "5": ".500", "12": "279", "19": "-"})

    totals = board(side, [FIELD_GOALS, POINTS, TURNOVERS], ("fgm", "fga", "pts", "to"))

    assert totals == (109.0, 218.0, 279.0, 0.0)


# ── a category week ─────────────────────────────────────────────────────

NINE = [StatCategory(c.yahoo_stat, c.label, fewer_wins=c is TURNOVERS) for c in CATEGORIES]


def _pairing(
    mine: dict[str, str] | None = None, theirs: dict[str, str] | None = None, *, scored: tuple[str, str] = ("", "")
) -> Pairing:
    return Pairing(
        start=date(2026, 2, 9),
        end=date(2026, 2, 15),
        mine=MatchupSide("t.1", "Mine", scored[0], mine or {}),
        opponent=MatchupSide("t.2", "Theirs", scored[1], theirs or {}),
    )


def test_a_category_week_lists_each_scored_category_with_its_direction_and_how_it_compares() -> None:
    matchup = categories(_pairing(), [], [], _week(), NINE).categories

    assert matchup is not None
    named = {c.name: c for c in matchup.categories}
    assert list(named) == [c.label for c in CATEGORIES]
    assert (named["FG%"].made, named["FG%"].attempts, named["FG%"].places) == ("fgm", "fga", 3)
    assert (named["TO"].fewer_wins, named["PTS"].places) == (True, None)


def test_each_player_brings_his_recent_box_scores_and_the_games_he_would_start() -> None:
    star = make_player("Star", team="DEN", key="s", selected_position="C")
    unmatched = make_player("Nobody", team="DEN", key="n", selected_position="PG")
    logs = {"Star": [_game(pts=30, fgm=11, fga=20), _game(pts=20, fgm=8, fga=18)]}

    matchup = categories(_pairing({"12": "40"}), [star, unmatched], [], _week(logs), NINE).categories

    assert matchup is not None
    (line,) = matchup.mine
    by_stat = dict(zip(matchup.stats, line.samples[0], strict=True))
    assert (line.player_id, line.games, len(line.samples)) == ("s", 3, 2)
    assert (by_stat["pts"], by_stat["fgm"], by_stat["fga"], by_stat["reb"]) == (30.0, 11.0, 20.0, 0.0)
    assert dict(zip(matchup.stats, matchup.board_mine, strict=True))["pts"] == 40.0
    assert matchup.theirs == ()


def _valuer(logs: Mapping[str, list[NBAGameLog]]) -> Valuer:
    """A Value column's valuer, scaled over a pool of each player's average game, as the column's is."""
    pool = [
        line({k: sum(g.stats.get(k, 0.0) for g in games) for g in games for k in g.stats}, len(games))
        for games in logs.values()
    ]
    return category_value(NINE, pool)


def test_each_game_carries_its_value_across_the_categories_for_his_range() -> None:
    star = make_player("Star", team="DEN", key="s", selected_position="C")
    rival = make_player("Rival", team="LAL", key="r", selected_position="C")
    logs = {
        "Star": [_game(pts=30, fgm=11, fga=20, reb=10), _game(pts=20, fgm=8, fga=18, reb=4)],
        "Rival": [_game(pts=12, fgm=5, fga=12, reb=6)],
    }

    valued = _valuer(logs)

    matchup = categories(_pairing(), [star], [rival], _week(logs), NINE, valued).categories

    assert matchup is not None
    (mine,), (theirs,) = matchup.mine, matchup.theirs
    # On the Value column's own scale: each game is what that column's valuer makes of it.
    assert mine.values == tuple(valued(line(g.stats)) for g in logs["Star"])
    assert len(theirs.values) == 1 and mine.values[0] > mine.values[1]


def test_without_the_value_columns_scale_nobody_is_valued() -> None:
    star = make_player("Star", team="DEN", key="s", selected_position="C")

    matchup = categories(_pairing(), [star], [], _week({"Star": [_game(pts=30), _game(pts=10)]}), NINE).categories

    assert matchup is not None and matchup.mine[0].values == ()


def test_a_game_the_scale_cannot_value_leaves_a_player_unvalued() -> None:
    star = make_player("Star", team="DEN", key="s", selected_position="C")

    matchup = categories(_pairing(), [star], [], _week({"Star": [_game(pts=30)]}), NINE, _valuer({})).categories

    assert matchup is not None and matchup.mine[0].values == ()


WIRE_LOGS = {
    "Free": [_game(pts=20, reb=8), _game(pts=10, reb=2)],
    "Hurt": [_game(pts=25, reb=5)],
    "Idle": [_game(pts=9)],
}
FREE = make_player("Free", team="LAL", key="f")
HURT = make_player("Hurt", team="DEN", key="h", status="O")
IDLE = make_player("Idle", team="BOS", key="i")


def test_where_no_nights_can_be_counted_a_free_agent_starts_every_game_his_club_has_left_that_he_can_play() -> None:
    week = _week(WIRE_LOGS, returns={"h": date(2026, 2, 14)})

    starts = games_left(week)

    assert [starts(p) for p in (FREE, HURT, IDLE)] == [3, 1, 0]


def test_a_free_agent_is_ranged_over_the_nights_he_would_start_in_the_leagues_measure() -> None:
    week = _week(WIRE_LOGS)
    nights = {"f": 2, "h": 1, "i": 0}

    found = wire([FREE, HURT, IDLE], week, lambda p: nights[p.player_key], points_of({"12": 1.0}), error=0.1)

    assert [(o.player_id, o.games, o.samples) for o in found] == [("f", 2, (20.0, 10.0)), ("h", 1, (25.0,))]
    assert (found[0].projection, found[0].projection_error) == (30.0, 0.1)


def test_a_category_free_agent_is_read_in_value_and_one_with_no_game_to_read_is_left_out() -> None:
    week = _week(WIRE_LOGS)

    found = wire([FREE, IDLE], week, lambda p: 2, values_of(_valuer(WIRE_LOGS)))

    assert [(o.player_id, len(o.samples), o.projection_error) for o in found] == [("f", 2, 0.0), ("i", 1, 0.0)]
    assert wire([FREE], week, lambda p: 2, values_of(_valuer({}))) == ()


def test_a_league_scoring_a_category_no_box_score_here_builds_is_not_forecast() -> None:
    doubles = [*NINE, StatCategory("27", "DD")]

    with pytest.raises(UnsupportedError, match="DD"):
        categories(_pairing(), [], [], _week(), doubles)


# ── a points week ───────────────────────────────────────────────────────

WEIGHTS = {"12": 1.0, "15": 1.2, "19": -1.0}


def test_a_points_week_is_whats_on_the_board_plus_each_starters_games_in_fantasy_points() -> None:
    star = make_player("Star", team="DEN", key="s", selected_position="C")
    logs = {"Star": [_game(pts=20, reb=10, to=2), _game(pts=10, reb=5, to=0)]}

    matchup = points(_pairing(scored=("744.3", "683.4")), [star], [], _week(logs), WEIGHTS)

    board_mine, player = matchup.mine
    assert (board_mine.floor, board_mine.games, board_mine.samples) == (744.3, 0, ())
    assert (player.player_id, player.games, player.samples) == ("s", 3, (30.0, 16.0))
    assert player.projection == pytest.approx(69.0)
    assert [o.floor for o in matchup.theirs] == [683.4]
    assert matchup.seed == 1


def test_a_points_league_weighting_a_stat_no_box_score_here_counts_is_not_forecast() -> None:
    star = make_player("Star", team="DEN", selected_position="C")

    with pytest.raises(UnsupportedError):
        points(_pairing(), [star], [], _week({"Star": [_game(pts=20)]}), {"9004003": 1.0})


def _start(into: str, out: str, key: str = "start") -> Action:
    return Action(kind="lineup", urgency="now", title="", reason="", player_id=into, replaces=out, key=key)


def _ranged(ceiling: float, unit: str) -> ScoreRange:
    return ScoreRange(floor=0.0, median=ceiling / 2, ceiling=ceiling, unit=unit)


def test_a_start_behind_in_a_close_category_is_called_on_his_range_in_it() -> None:
    ranges = {
        "s": {"3PTM": _ranged(5, "3PTM"), "REB": _ranged(4, "REB")},
        "b": {"3PTM": _ranged(2, "3PTM"), "REB": _ranged(11, "REB")},
    }
    chances, undone = {"3PTM": 0.3, "REB": 0.6}, {"3PTM": 0.22, "REB": 0.66}

    call = chase(_start("s", "b"), chances, undone, ranges)

    assert call is not None and (call.category, call.stance) == ("3PTM", "chase")
    assert (call.start.ceiling, call.sit.ceiling) == (5, 2)
    assert chase(_start("s", "x"), chances, undone, ranges) is None
    assert chase(_start("s", "b"), {"3PTM": 0.6}, {"3PTM": 0.5}, ranges) is None


def test_a_start_undone_takes_the_bench_players_game_off_and_puts_the_starters_back_where_he_plays() -> None:
    bench = make_player("Bench", team="DEN", key="b")
    playing = make_player("Playing", team="LAL", key="p")
    out = make_player("Out", team="LAL", key="o", status="O")
    resting = make_player("Resting", team="BOS", key="r")
    today = Today(date(2026, 2, 12), [_night("2026-02-12")])
    logs = {"Bench": [_game(pts=20)], "Playing": [_game(pts=10)]}
    items = [
        _start("b", "p", "start:p"),
        _start("b", "o", "start:o"),
        _start("b", "r", "start:r"),
        _start("b", "nobody", "start:x"),
        _start("b", "p", ""),
    ]

    moves = undone(items, [bench, playing, out, resting], today, _week(logs).games, ("pts",))

    assert [(m.key, [(line.player_id, line.games, line.samples) for line in m.lines]) for m in moves] == [
        ("start:p", [("b", -1, ((20.0,),)), ("p", 1, ((10.0,),))]),
        ("start:o", [("b", -1, ((20.0,),))]),
        ("start:r", [("b", -1, ((20.0,),))]),
    ]


def test_a_change_moves_each_players_games_from_his_own_samples_leaving_out_one_moving_none() -> None:
    pickup, drop, idle = (make_player(n, key=n.lower()) for n in ("Pickup", "Drop", "Idle"))
    logs = {"Pickup": [_game(pts=20)], "Drop": [_game(pts=10)]}

    [move] = moved({"stream:pickup:drop": [(pickup, 2), (drop, -1), (idle, 0)]}, _week(logs).games, ("pts",))

    assert move.key == "stream:pickup:drop"
    assert [(line.player_id, line.games, line.samples) for line in move.lines] == [
        ("pickup", 2, ((20.0,),)),
        ("drop", -1, ((10.0,),)),
    ]


def test_a_points_week_is_left_as_it_is_entering_a_day() -> None:
    star = make_player("Star", team="DEN", key="s", selected_position="C")
    matchup = points(_pairing(), [star], [], _week({"Star": [_game(pts=20)]}), WEIGHTS)

    assert entering(matchup, [([star], [])], []) == matchup
