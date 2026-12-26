"""Tests for a basketball player's worth this week: `nba/worth.py`."""

from dataclasses import replace
from datetime import date

import pytest
from support.nba import FakeSleeperNBA, make_player

from thefrontoffice.adapters.outbound.competitions.nba.form import (
    ROLE_GAMES,
    Availability,
    PlayerStats,
    RecentForm,
    Role,
    SleeperNBAForm,
    nine_cat,
)
from thefrontoffice.adapters.outbound.competitions.nba.projections import ProjectedTotals
from thefrontoffice.adapters.outbound.competitions.nba.rules import BLOCKS, CATEGORIES, FIELD_GOALS, POINTS, TURNOVERS
from thefrontoffice.adapters.outbound.competitions.nba.worth import (
    FRAGILE_SPELLS,
    HOT_MINUTES,
    MINUTES,
    RAMP_GAMES,
    ROLE,
    TARGET_FLOOR,
    UNNEEDED,
    Reading,
    Targeting,
    category_value,
    conceded,
    counted,
    edges,
    falling,
    game_value,
    kept_value,
    league_standing,
    moved,
    needs,
    per_game,
    points_value,
    pool_standing,
    read,
    rising,
    scales,
    shooting,
    streak,
    swings,
    team_rates,
    usage,
    weakest,
    winnable,
)
from thefrontoffice.adapters.outbound.competitions.worth import CALL_FORM, HOT_LABEL, SLUMP_LABEL, USAGE_SWING, settled
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog
from thefrontoffice.adapters.outbound.platforms.yahoo.types import StatCategory


def _stats(played: int = 10, minutes: tuple[float, ...] = (), **box: float) -> PlayerStats:
    games = [NBAGameLog(player_id="p", date=f"2026-01-{i + 1:02d}", opponent="BOS", stats=box) for i in range(played)]
    stats = PlayerStats(recent=RecentForm(games=played, line=nine_cat(games)))
    if minutes:
        stats["minutes"] = minutes
    return stats


def _scored(*categories: StatCategory) -> list[StatCategory]:
    return list(categories)


def test_a_game_blends_his_run_with_the_projection_a_game() -> None:
    projected = ProjectedTotals(games=2, totals={"pts": 40.0})

    line = per_game(_stats(pts=10), projected)

    assert line is not None
    assert line[POINTS.label] == pytest.approx(15.0)


def test_a_projection_alone_is_read_a_game() -> None:
    line = per_game(None, ProjectedTotals(games=4, totals={"pts": 80.0, "blk": 4.0}))

    assert line is not None
    assert (line[POINTS.label], line[BLOCKS.label]) == (pytest.approx(20.0), pytest.approx(1.0))


def test_nothing_to_read_is_no_line() -> None:
    assert per_game(None, None) is None
    assert per_game(None, ProjectedTotals(games=0, totals={})) is None


def test_a_points_league_values_a_game_in_its_fantasy_points() -> None:
    value = points_value({POINTS.yahoo_stat: 1.0, BLOCKS.yahoo_stat: 3.0})

    assert value({POINTS.label: 20.0, BLOCKS.label: 2.0}) == pytest.approx(26.0)


def test_a_scarce_category_weighs_more_than_a_plentiful_one() -> None:
    """A block is scarcer than a point, so one more of it is worth more of the spread."""
    pool = [{POINTS.label: 10.0, BLOCKS.label: 0.0}, {POINTS.label: 30.0, BLOCKS.label: 2.0}]
    value = category_value(
        _scored(StatCategory(POINTS.yahoo_stat, "PTS"), StatCategory(BLOCKS.yahoo_stat, "BLK")), pool
    )

    one_point = value({POINTS.label: 21.0, BLOCKS.label: 1.0})
    one_block = value({POINTS.label: 20.0, BLOCKS.label: 2.0})

    assert one_point is not None and one_block is not None
    assert one_block > one_point


def test_turnovers_count_against_him() -> None:
    pool = [{TURNOVERS.label: 1.0}, {TURNOVERS.label: 3.0}]
    value = category_value(_scored(StatCategory(TURNOVERS.yahoo_stat, "TO", fewer_wins=True)), pool)

    careless, careful = value({TURNOVERS.label: 4.0}), value({TURNOVERS.label: 1.0})

    assert careless is not None and careful is not None
    assert careless < careful < 0


FG = FIELD_GOALS.label
FGA = FIELD_GOALS.attempted


def test_a_percentage_counts_from_the_pools_rate_over_all_its_attempts() -> None:
    """10 attempts at .400 and 10 at .500: the pool shoots .450, so a .450 shooter adds nothing."""
    pool = [{FG: 0.40, FGA: 10.0}, {FG: 0.50, FGA: 10.0}]
    value = category_value(_scored(StatCategory(FIELD_GOALS.yahoo_stat, "FG%")), pool)

    assert value({FG: 0.45, FGA: 12.0}) == pytest.approx(0.0)
    assert (value({FG: 0.50, FGA: 12.0}) or 0) > 0


def test_a_percentage_weighs_by_attempts_so_volume_beats_a_few_makes() -> None:
    """3 for 4 a night moves a team's rate less than 9 for 16 does, though .750 is the better rate."""
    pool = [{FG: 0.40, FGA: 10.0}, {FG: 0.50, FGA: 10.0}, {FG: 0.46, FGA: 15.0}]
    value = category_value(_scored(StatCategory(FIELD_GOALS.yahoo_stat, "FG%")), pool)

    few, many = value({FG: 0.75, FGA: 4.0}), value({FG: 0.5625, FGA: 16.0})

    assert few is not None and many is not None
    assert many > few > 0


def test_a_rate_without_its_attempts_counts_nothing() -> None:
    pool = [{FG: 0.40, FGA: 10.0}, {FG: 0.50, FGA: 10.0}, {POINTS.label: 10.0}]
    value = category_value(
        _scored(StatCategory(FIELD_GOALS.yahoo_stat, "FG%"), StatCategory(POINTS.yahoo_stat, "PTS")), pool
    )

    assert value({FG: 0.60, POINTS.label: 0.0}) == pytest.approx(0.0)


def test_a_category_this_app_has_no_figure_for_counts_nothing() -> None:
    value = category_value(_scored(StatCategory("27", "DD")), [{POINTS.label: 10.0}, {POINTS.label: 20.0}])

    assert value({POINTS.label: 30.0}) is None


def test_steady_starters_minutes_nudge_him_up() -> None:
    assert usage(_stats(minutes=(34, 33, 35, 32, 36, 20))) == 1 + USAGE_SWING


def test_minutes_that_come_and_go_nudge_him_down() -> None:
    """Newest first: his latest game is not his most, so the swing is not a role growing."""
    assert usage(_stats(minutes=(22, 34, 18, 30, 25))) == 1 - USAGE_SWING


def test_only_his_last_few_games_of_minutes_count() -> None:
    steady, then_benched = (33.0,) * MINUTES.games, (10.0,) * 5

    assert usage(_stats(minutes=steady + then_benched)) == 1 + USAGE_SWING


def test_his_week_is_a_games_value_nudged_by_minutes_times_games_left() -> None:
    reading = Reading(player=make_player("A"), line={}, per_game=20.0, games=3, usage=1.1)

    assert reading.worth == pytest.approx(66.0)
    assert game_value(reading) == pytest.approx(22.0)


@pytest.mark.parametrize(("per", "games"), [(None, 3), (20.0, None)])
def test_a_week_with_either_part_unknown_is_unknown(per: float | None, games: int | None) -> None:
    reading = Reading(player=make_player("A"), line=None, per_game=per, games=games)

    assert reading.worth is None


def test_what_picking_him_up_is_worth_discounts_a_game_time_decisions_next_game() -> None:
    doubtful = Reading(player=make_player("A", status="GTD"), line={}, per_game=10.0, games=3)

    assert doubtful.available == pytest.approx(28.0)
    assert replace(doubtful, player=make_player("A")).available == pytest.approx(30.0)
    assert replace(doubtful, games=None).available is None


def test_a_reading_carries_his_line_value_and_minutes() -> None:
    weights = {POINTS.yahoo_stat: 1.0}

    reading = read(make_player("A"), _stats(pts=20, minutes=(30, 20)), None, points_value(weights), 2)

    assert (reading.per_game, reading.games, reading.minutes) == (pytest.approx(20.0), 2, pytest.approx(25.0))
    assert reading.worth == pytest.approx(40.0)


def test_a_player_with_nothing_to_read_has_no_value() -> None:
    reading = read(make_player("A"), None, None, points_value({POINTS.yahoo_stat: 1.0}), 2)

    assert (reading.line, reading.per_game, reading.minutes) == (None, None, None)


SCORED = _scored(
    StatCategory(FIELD_GOALS.yahoo_stat, "FG%"),
    StatCategory(BLOCKS.yahoo_stat, "BLK"),
    StatCategory(POINTS.yahoo_stat, "PTS"),
    StatCategory(TURNOVERS.yahoo_stat, "TO", fewer_wins=True),
)
POOL = [
    {FG: 0.50, FGA: 12.0, BLOCKS.label: 1.0, POINTS.label: 20.0, TURNOVERS.label: 1.0},
    {FG: 0.46, FGA: 12.0, BLOCKS.label: 0.5, POINTS.label: 15.0, TURNOVERS.label: 1.5},
    {FG: 0.42, FGA: 12.0, BLOCKS.label: 0.0, POINTS.label: 10.0, TURNOVERS.label: 2.0},
]


def test_a_player_is_weak_where_he_sits_furthest_under_the_pools_average_worst_first() -> None:
    """A wild shooter who turns it over: those drag him, not the points he scores; more turnovers is worse."""
    line = {FG: 0.38, FGA: 14.0, BLOCKS.label: 0.4, POINTS.label: 18.0, TURNOVERS.label: 3.0}

    assert [c.name for c in weakest(line, scales(SCORED, POOL))] == ["TO", "FG%"]


def test_a_poor_rate_on_few_attempts_is_no_weakness() -> None:
    line = {FG: 0.30, FGA: 1.0, BLOCKS.label: 0.5, POINTS.label: 15.0, TURNOVERS.label: 1.5}

    assert weakest(line, scales(SCORED, POOL)) == []


def test_an_average_line_is_weak_nowhere() -> None:
    assert weakest(POOL[1], scales(SCORED, POOL)) == []
    assert weakest(None, scales(SCORED, POOL)) == []


def test_a_category_with_no_spread_across_the_pool_scales_nothing() -> None:
    assert BLOCKS.label not in scales(SCORED, [{BLOCKS.label: 1.0}, {BLOCKS.label: 1.0}])


# ── this week's categories, weighed by how winnable each is ─────────


def test_a_category_near_even_counts_in_full_and_a_sure_one_only_to_the_floor() -> None:
    assert winnable(0.5) == pytest.approx(1.0)
    assert winnable(0.25) == pytest.approx(winnable(0.75))
    assert winnable(0.75) < 1.0
    assert winnable(0.99) == winnable(0.0) == TARGET_FLOOR


EVEN = {"FG%": 0.5, "BLK": 0.5, "PTS": 0.5, "TO": 0.5}
BLOCKER = {FG: 0.46, FGA: 12.0, BLOCKS.label: 2.0, POINTS.label: 8.0, TURNOVERS.label: 1.5}
SCORER = {FG: 0.46, FGA: 12.0, BLOCKS.label: 0.0, POINTS.label: 26.0, TURNOVERS.label: 1.5}


def test_at_even_odds_everywhere_a_game_this_week_is_his_value_a_game() -> None:
    even = Targeting.of(scales(SCORED, POOL), EVEN)

    assert even.value(BLOCKER) == pytest.approx(category_value(SCORED, POOL)(BLOCKER))


def test_a_game_this_week_weighs_each_category_by_how_winnable_it_is() -> None:
    """Blocks all but won and points even: the scorer outweighs the blocker this week, not over a season."""
    found = scales(SCORED, POOL)
    even = Targeting.of(found, EVEN)
    targeted = Targeting.of(found, {**EVEN, "BLK": 0.98})

    assert (even.value(BLOCKER) or 0) > (even.value(SCORER) or 0)
    assert (targeted.value(SCORER) or 0) > (targeted.value(BLOCKER) or 0)


def test_a_category_the_week_concedes_counts_only_the_floor_while_a_close_one_counts_as_winnable() -> None:
    assert conceded(0.1) == TARGET_FLOOR < winnable(0.1)
    assert conceded(0.5) == winnable(0.5)
    assert conceded(0.9) == winnable(0.9)


def test_a_sure_category_still_counts_for_something() -> None:
    found = scales(SCORED, POOL)
    sure = Targeting.of(found, dict.fromkeys(EVEN, 1.0))

    assert sure.value(POOL[0]) == pytest.approx(TARGET_FLOOR * (category_value(SCORED, POOL)(POOL[0]) or 0))


def test_the_targets_are_the_close_categories_a_pickup_lifts_over_the_drop_and_those_he_costs() -> None:
    """Points are all but won and FG% all but lost, so neither is named; blocks and turnovers are close."""
    targeting = Targeting.of(scales(SCORED, POOL), {"FG%": 0.05, "BLK": 0.5, "PTS": 0.98, "TO": 0.45})
    pickup = {FG: 0.50, FGA: 12.0, BLOCKS.label: 2.0, POINTS.label: 25.0, TURNOVERS.label: 0.5}
    drop = {FG: 0.40, FGA: 12.0, BLOCKS.label: 0.0, POINTS.label: 10.0, TURNOVERS.label: 2.5}

    assert targeting.raised(pickup, drop) == ["BLK", "TO"]
    assert targeting.lowered(drop, pickup) == ["BLK", "TO"]
    assert targeting.raised(None, drop) == []
    assert targeting.value(None) is None


def test_a_category_all_but_decided_counts_a_tenth_at_most() -> None:
    """2% to win rebounds: an add spent on them buys next to nothing this week."""
    assert winnable(0.02) <= 0.1


# ── what the roster is short of, for the rest of the season ─────────

SCORED_ALL = _scored(
    *(StatCategory(c.yahoo_stat, c.label) for c in CATEGORIES if c.yahoo_stat not in {TURNOVERS.yahoo_stat}),
    StatCategory(TURNOVERS.yahoo_stat, "TO", fewer_wins=True),
)


def _nine(pts: float, reb: float, ast: float, stl: float, blk: float, threes: float, fg: float, fga: float) -> dict:
    return {
        "PTS": pts,
        "REB": reb,
        "AST": ast,
        "STL": stl,
        "BLK": blk,
        "3PTM": threes,
        FG: fg,
        FGA: fga,
        "FT%": 0.78,
        "FTA": 2.5,
        "TO": 1.6,
    }


TURNER = _nine(8.49, 5.95, 2.38, 0.58, 2.11, 1.51, 0.40, 7.62)
GOBERT = _nine(7.98, 10.57, 1.75, 0.76, 1.17, 0.0, 0.51, 5.65)
NINE_POOL = [
    TURNER,
    GOBERT,
    _nine(15.36, 1.77, 1.98, 1.19, 0.16, 3.48, 0.45, 10.34),
    _nine(16.88, 5.35, 2.19, 0.69, 0.83, 2.48, 0.46, 12.15),
    _nine(22.4, 3.8, 5.0, 1.1, 0.3, 2.6, 0.47, 17.0),
    _nine(14.8, 3.8, 4.4, 1.2, 0.4, 1.9, 0.45, 12.0),
    _nine(13.4, 2.3, 3.8, 0.9, 0.2, 2.2, 0.42, 11.0),
]
"""GM 3's lines on Tue 24 Nov (FT% and turnovers evened out), Turner and Gobert first, then three guards and two
forwards: the pool's assists average about 3."""


def test_the_categories_a_roster_is_furthest_below_the_pool_in_count_in_full_and_the_rest_less() -> None:
    """A roster of the pool's weakest line: short of FG%, blocks and points, and as good as any at turnovers."""
    found = scales(SCORED, POOL)
    short = needs(found, pool_standing(found, [POOL[2], None]))

    assert short.weights == {"FG%": 1.0, "BLK": 1.0, "PTS": 1.0, "TO": UNNEEDED}
    assert set(short.raised(POOL[0], POOL[2], counting=1.0)) == {"FG%", "BLK", "PTS"}


def test_a_category_is_named_raised_only_from_an_average_figure_and_by_a_real_margin() -> None:
    """Myles Turner over Rudy Gobert, as GM 3 read them: Turner's 2.4 assists beat Gobert's 1.8 but are no more
    than the pool's, so a roster short of assists gains nothing it can feel; it does lose Gobert's rebounds."""
    found = scales(SCORED_ALL, NINE_POOL)
    short = Targeting(scales=found, weights={label: 1.0 if label in {"AST", "REB", "STL"} else 0.7 for label in found})

    assert short.raised(TURNER, GOBERT, counting=1.0) == []
    assert short.lowered(TURNER, GOBERT, counting=1.0)[0] == "REB"
    assert short.raised(GOBERT, None, counting=1.0) == ["REB"]  # over the pool's average, with nobody let go
    assert short.lowered(GOBERT, None, counting=1.0) == []


def test_a_roster_short_of_nothing_weighs_every_category_alike() -> None:
    found = scales(SCORED, POOL)

    assert set(needs(found, pool_standing(found, [POOL[0]])).weights.values()) == {UNNEEDED}
    assert set(needs(found, pool_standing(found, [])).weights.values()) == {UNNEEDED}


def _team(fg: str, blocks: str, points: str, turnovers: str, games: int = 0) -> dict[str, float]:
    """A team's season as the standings print it, by stat id, read a game at a time over `games` (as printed
    without)."""
    printed = {FIELD_GOALS.yahoo_stat: fg, BLOCKS.yahoo_stat: blocks, POINTS.yahoo_stat: points}
    return team_rates({**printed, TURNOVERS.yahoo_stat: turnovers}, games)


LEAGUE = [_team(".480", "150", "3400", "420"), _team(".470", "140", "3300", "430"), _team(".460", "130", "3200", "440")]


def test_a_roster_last_in_the_league_at_a_category_is_short_of_it_whatever_the_pool_says() -> None:
    """Last at FG% and blocks, first at points, and the fewest turnovers: short of FG% and blocks alone."""
    found = scales(SCORED, POOL)
    mine = _team(".440", "100", "3600", "380")

    standing = league_standing(found, mine, LEAGUE)
    short = needs(found, standing)

    assert standing["FG%"] < 0 and standing["BLK"] < 0
    assert standing["PTS"] > 0 and standing["TO"] > 0  # fewer turnovers stand better
    assert {label for label, weight in short.weights.items() if weight == 1.0} == {"FG%", "BLK"}


def test_a_team_is_ranked_a_game_at_a_time_so_more_games_played_buy_no_standing() -> None:
    """3,600 points over 220 games is 16.4 a game; the others' 3,400 over 200 is 17: last, not first."""
    found = scales(SCORED, POOL)
    league = [_team(".470", "140", "3400", "430", games=200) for _ in range(3)]
    league[0] = _team(".480", "150", "3420", "420", games=200)

    totals = league_standing(found, _team(".440", "100", "3600", "380"), [_team(".470", "140", "3400", "430")] * 3)
    rates = league_standing(found, _team(".440", "100", "3600", "380", games=220), league)

    assert totals["PTS"] > 0 > rates["PTS"]


def test_a_teams_rates_divide_its_counts_by_games_and_keep_its_percentages() -> None:
    printed = {FIELD_GOALS.yahoo_stat: ".480", POINTS.yahoo_stat: "3400", "9004003": "1250/2554"}

    assert team_rates(printed, 200) == {FIELD_GOALS.yahoo_stat: 0.48, POINTS.yahoo_stat: 17.0}
    assert team_rates(printed, 0)[POINTS.yahoo_stat] == 3400.0


def test_a_table_too_small_or_without_totals_ranks_nothing() -> None:
    found = scales(SCORED, POOL)
    mine = _team(".440", "100", "3600", "380")

    assert league_standing(found, mine, LEAGUE[:2]) == {}
    assert league_standing(found, {}, LEAGUE) == {}
    assert league_standing(found, mine, [mine, mine, mine]) == {}  # no spread among them


# ── a role that has moved ───────────────────────────────────────────────


def test_a_role_falls_by_the_minutes_a_role_moves_by() -> None:
    assert falling(Role(games=5, minutes=22.0, window=22.0 + ROLE.moved))
    assert not falling(Role(games=5, minutes=22.0, window=24.0))
    assert not falling(None)


def _career(*runs: tuple[int, float, float]) -> PlayerStats:
    """His form, read by Sleeper's reader from runs of (games, minutes, points), oldest run first."""
    played = [(minutes, pts) for games, minutes, pts in runs for _ in range(games)]
    logs = [
        NBAGameLog(player_id="p1", date=f"2026-11-{day + 1:02d}", opponent="BOS", stats={"pts": pts}, minutes=minutes)
        for day, (minutes, pts) in enumerate(played)
    ]
    stats = SleeperNBAForm(FakeSleeperNBA(logs={"p1": logs[::-1]}), season="2026").get_player_stats("Nikola Jokic")
    assert stats is not None
    return stats


def _points(stats: PlayerStats) -> float:
    line = per_game(stats, None)
    assert line is not None
    return line[POINTS.label]


STEADY = _career((15, 30.0, 13.0))


def test_a_riser_outranks_a_steadier_player_with_a_better_window() -> None:
    """Handed a starter's minutes five games ago: fifteen games average his new role away."""
    riser = _career((10, 25.0, 8.0), (5, 38.0, 22.0))

    assert riser["recent"].line[POINTS.label] < STEADY["recent"].line[POINTS.label]
    assert _points(riser) > _points(STEADY)


def test_a_riser_is_pulled_toward_his_last_five_only_as_far_as_they_have_settled() -> None:
    riser = _career((10, 25.0, 8.0), (5, 38.0, 22.0))
    window = riser["recent"].line[POINTS.label]

    pull = settled(ROLE_GAMES, ROLE.settling)
    assert _points(riser) == pytest.approx(window + pull * (22.0 - window))
    assert _points(riser) < 22.0


def test_a_faller_drops_below_a_steadier_player_his_window_beats() -> None:
    faller = _career((10, 32.0, 18.0), (5, 20.0, 6.0))

    assert faller["recent"].line[POINTS.label] > STEADY["recent"].line[POINTS.label]
    assert _points(faller) < _points(STEADY)


def test_one_big_night_on_steady_minutes_is_no_new_role() -> None:
    """Points without the minutes behind them: the night counts its share of the run, and no more."""
    outlier = _career((14, 30.0, 13.0), (1, 30.0, 45.0))

    assert _points(outlier) == pytest.approx((14 * 13 + 45) / 15)


def test_one_long_night_does_not_move_a_role() -> None:
    """An overtime game lifts his last five's minutes by a fraction of the move a role needs."""
    overtime = _career((14, 30.0, 13.0), (1, 45.0, 30.0))

    assert not moved(overtime["role"])
    assert not rising(overtime)
    assert _points(overtime) == pytest.approx(overtime["recent"].line[POINTS.label])


def test_a_reading_carries_his_role_for_the_wire_to_show() -> None:
    riser = _career((10, 25.0, 8.0), (5, 38.0, 22.0))

    reading = read(make_player("A"), riser, None, points_value({POINTS.yahoo_stat: 1.0}), 3)

    assert reading.role == (ROLE_GAMES, 38.0, pytest.approx((10 * 25 + 5 * 38) / 15))
    assert moved(reading.role)
    assert not moved(None)


def test_two_games_of_new_minutes_pull_his_line_before_his_last_five_move_by_a_role() -> None:
    """Twenty a night, then 26 twice: his last five are up under three, but his role is growing now."""
    grower = _career((13, 20.0, 8.0), (2, 26.0, 16.0))
    reading = read(make_player("A"), grower, None, points_value({POINTS.yahoo_stat: 1.0}), 3)

    assert not moved(grower["role"])
    assert rising(grower) and reading.rising
    assert _points(grower) > grower["recent"].line[POINTS.label]


def test_the_game_a_player_ruled_out_got_hurt_in_says_nothing_of_his_role() -> None:
    """Thirty a night, then twelve the night he went down: a swing for a healthy player, none for one out."""
    stats = PlayerStats(minutes=(12.0, 30.0, 31.0, 29.0, 32.0, 30.0))

    assert usage(stats) == 1 - USAGE_SWING
    assert usage(stats, hurt=True) == 1.0
    # A short night earlier in the run, not his latest, is still a swing.
    assert usage(PlayerStats(minutes=(30.0, 31.0, 29.0, 12.0, 32.0)), hurt=True) == 1 - USAGE_SWING


# ── a streak ────────────────────────────────────────────────────────

POINTS_ONLY = points_value({POINTS.yahoo_stat: 1.0})
TWENTY = ProjectedTotals(games=2, totals={"pts": 40.0})
"""Sleeper projects 20 points a game."""


def _run(*games: dict[str, float]) -> PlayerStats:
    """His last games, newest first, each a box score of its own."""
    logs = [
        NBAGameLog(player_id="p", date=f"2026-11-{20 - i:02d}", opponent="BOS", stats=g) for i, g in enumerate(games)
    ]
    line = nine_cat(logs)
    return PlayerStats(last_5=line, run=tuple(nine_cat([g]) for g in logs), recent=RecentForm(len(logs), line))


def _scoring(*points: float) -> PlayerStats:
    return _run(*({"pts": p} for p in points))


def test_most_of_his_last_games_well_under_the_projection_are_a_slump() -> None:
    """Under three-fifths of 20 is 12: his worst night out, 9.5 a game, and all four left under it."""
    found = streak(_scoring(10, 8, 11, 9, 7), TWENTY, POINTS_ONLY)

    assert found is not None
    assert (found.hot, found.games, found.label) == (False, 5, SLUMP_LABEL)
    assert (found.recent, found.usual) == (pytest.approx(9.0), pytest.approx(20.0))


def test_a_low_average_from_bad_nights_beside_good_ones_is_no_slump() -> None:
    assert streak(_scoring(0, 0, 13, 13, 30), TWENTY, POINTS_ONLY) is None
    assert streak(_scoring(10, 8, 25, 9, 7), TWENTY, POINTS_ONLY) is None  # 13 a game without the 7


def test_most_of_his_last_games_well_over_the_projection_are_hot() -> None:
    found = streak(_scoring(30, 31, 30, 29, 40), TWENTY, POINTS_ONLY)

    assert found is not None
    assert (found.hot, found.label) == (True, HOT_LABEL)


def test_one_big_night_is_no_hot_run() -> None:
    """Turner's shape: a 27-point night carrying an average the other four do not reach."""
    assert streak(_scoring(44, 29, 20, 20, 32), TWENTY, POINTS_ONLY) is None


def test_games_around_the_projection_are_no_streak() -> None:
    assert streak(_scoring(18, 22, 15, 25, 20), TWENTY, POINTS_ONLY) is None


def test_without_a_projection_or_five_games_there_is_nothing_to_run_past() -> None:
    assert streak(_scoring(5, 5, 5, 5, 5), None, POINTS_ONLY) is None
    assert streak(_scoring(5, 5, 5, 5), TWENTY, POINTS_ONLY) is None
    assert streak(_scoring(5, 5, 5, 5, 5), ProjectedTotals(games=2, totals={}), POINTS_ONLY) is None


def test_a_slump_weighs_his_week_three_to_one_on_it_and_his_season_a_third_of_the_way() -> None:
    reading = read(make_player("A"), _scoring(10, 8, 11, 9, 7), TWENTY, POINTS_ONLY, 3)

    assert reading.cold and not reading.hot
    assert reading.per_game == pytest.approx(CALL_FORM * 9.0 + (1 - CALL_FORM) * 20.0)
    usual = (9.0 + 20.0) / 2
    assert reading.season_value == pytest.approx(usual + (9.0 - usual) / 3)
    assert kept_value(reading) == pytest.approx(usual + (9.0 - usual) / 3)


def _hot(minutes: float) -> PlayerStats:
    stats = _scoring(30, 31, 30, 29, 40)
    stats["minutes"] = (minutes,) * 5
    return stats


def test_a_hot_run_on_a_starters_minutes_lifts_him_the_same_way() -> None:
    reading = read(make_player("A"), _hot(HOT_MINUTES), TWENTY, POINTS_ONLY, 3)

    assert reading.hot and not reading.unproven
    assert reading.per_game == pytest.approx(CALL_FORM * 32.0 + (1 - CALL_FORM) * 20.0)


def test_a_hot_run_on_few_minutes_or_with_an_injury_open_is_no_streak_and_unproven() -> None:
    """A bench player's big nights, or a questionable one's: read on the usual blend, and never kept."""
    for reading in (
        read(make_player("A"), _hot(HOT_MINUTES - 5), TWENTY, POINTS_ONLY, 3),
        read(make_player("A"), _hot(HOT_MINUTES), TWENTY, POINTS_ONLY, 3, healthy=False),
    ):
        assert reading.streak is None and reading.unproven
        assert reading.per_game == pytest.approx((32.0 + 20.0) / 2)
        assert kept_value(reading) == reading.per_game


def test_a_slump_names_the_categories_it_shows_in_the_way_it_ran() -> None:
    """A shooting collapse and the points with it, in a category league; blocks that held are not named."""
    stats = _run(*({"pts": 8.0, "fgm": 3.0, "fga": 12.0, "blk": 1.0} for _ in range(5)))
    projected = ProjectedTotals(games=1, totals={"pts": 20.0, "fgm": 7.0, "fga": 13.0, "blk": 1.0})
    found = scales(SCORED, POOL)
    value = category_value(SCORED, POOL)

    sunk = swings(streak(stats, projected, value), found)

    assert sunk is not None and not sunk.hot
    assert [s.category.name for s in sunk.swings] == ["FG%", "PTS"]
    assert (sunk.swings[0].now, sunk.swings[0].usual) == (pytest.approx(0.25), pytest.approx(7 / 13))


def test_a_points_league_names_no_category() -> None:
    sunk = streak(_scoring(10, 8, 25, 9, 7), TWENTY, POINTS_ONLY)

    assert swings(sunk, {}) == sunk
    assert swings(None, scales(SCORED, POOL)) is None


def _away(played: int, scheduled: int, spells: int) -> Availability:
    day = date(2026, 11, 2)
    return Availability(played=played, scheduled=scheduled, spells=((day, day),) * spells)


def test_a_player_who_keeps_going_missing_counts_the_games_he_has_played_for_the_season() -> None:
    reading = Reading(player=make_player("A"), line={}, per_game=10.0, games=3)

    assert kept_value(replace(reading, availability=_away(12, 18, FRAGILE_SPELLS))) == pytest.approx(10.0 * 12 / 18)
    assert kept_value(replace(reading, availability=_away(12, 18, FRAGILE_SPELLS - 1))) == pytest.approx(10.0)
    assert counted(reading) == 1.0


def test_a_player_easing_back_from_a_long_injury_is_ramping_until_his_limit_would_lift() -> None:
    reading = Reading(player=make_player("A"), line={}, per_game=10.0, games=3, injury="Knee")

    def back(games: int | None) -> Reading:
        return replace(reading, availability=Availability(played=games or 0, scheduled=20, spells=(), returning=games))

    assert back(1).ramping and back(RAMP_GAMES).ramping
    assert not back(RAMP_GAMES + 1).ramping
    assert not back(None).ramping
    assert not replace(back(1), injury="").ramping, "a call-up's first games are no return from injury"


def test_the_edges_are_the_categories_one_line_leads_another_in_by_a_real_margin() -> None:
    found = scales(SCORED, POOL)
    blocker = {FG: 0.46, FGA: 12.0, BLOCKS.label: 1.0, POINTS.label: 12.0, TURNOVERS.label: 1.5}
    scorer = {FG: 0.46, FGA: 12.0, BLOCKS.label: 0.0, POINTS.label: 20.0, TURNOVERS.label: 1.5}

    assert edges(found, blocker, scorer) == ["BLK"]
    assert edges(found, scorer, blocker) == ["PTS"]
    assert edges(found, scorer, None) == []


FG_SCORED = [StatCategory(FIELD_GOALS.yahoo_stat, "FG%"), StatCategory(POINTS.yahoo_stat, "PTS")]


def _shots(*made: float, attempts: float = 10.0) -> PlayerStats:
    return _run(*({"pts": 2 * m, "fgm": m, "fga": attempts} for m in made))


def test_a_shooting_collapse_on_real_volume_is_named_with_its_best_night_left_out() -> None:
    """Projected .500; three, three, three, two and a hot six of ten: .300 a game without the six."""
    projected = ProjectedTotals(games=1, totals={"pts": 20.0, "fgm": 5.0, "fga": 10.0})
    found = scales(FG_SCORED, POOL)

    [cold] = shooting(_shots(3, 3, 3, 2, 6), projected, found)

    assert (cold.category.name, cold.usual, cold.attempts) == ("FG%", pytest.approx(0.5), pytest.approx(10.0))
    assert cold.now == pytest.approx(0.34)
    assert shooting(_shots(3, 3, 6, 6, 6), projected, found) == ()  # most nights fine
    assert shooting(_shots(1, 1, 1, 1, 1, attempts=4.0), projected, found) == ()  # a few bricks, no volume
    assert shooting(_shots(3, 3, 3, 2, 6), projected, {}) == ()  # a points league names none
    assert shooting(_shots(3, 3, 3, 2), projected, found) == ()
