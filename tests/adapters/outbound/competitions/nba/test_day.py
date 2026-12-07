"""A basketball day: both sides as slotted on it, each player's line or projection, the day's score, what to fix."""

import re
from collections.abc import Mapping, Sequence
from datetime import date

import pytest
from support.nba import make_player
from support.stores import FakeDayLog

from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba.rules import CATEGORIES, TURNOVERS, Line
from thefrontoffice.adapters.outbound.competitions.nba.week import Stage
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.types import MatchupSide, Pairing, StatCategory, YahooPlayer
from thefrontoffice.domain.errors import NotFoundError
from thefrontoffice.domain.models import DayRange, Spot, Summary, WeekRange

MONDAY, SUNDAY = date(2026, 11, 23), date(2026, 11, 29)
WEDNESDAY = date(2026, 11, 25)
SCORED = [StatCategory(c.yahoo_stat, c.label, fewer_wins=c is TURNOVERS) for c in CATEGORIES]
WEIGHTS = {"12": 1.0, "15": 1.2, "16": 1.5}
"""Points, rebounds and assists: a points league."""
SLOTS = ("PG", "C", "Util")

FOUND = Pairing(
    start=MONDAY,
    end=SUNDAY,
    mine=MatchupSide(team_key="t.1", name="Mine", points="", stats={}),
    opponent=MatchupSide(team_key="t.2", name="Theirs", points="", stats={}),
)
WEEKS = WeekRange(week=6, current=6, first=1, last=21)


def game(home: str, away: str, status: str = "pre_game") -> ScheduledGame:
    return ScheduledGame(week=0, date=WEDNESDAY.isoformat(), home=home, away=away, status=status)


def line(pts: int, reb: int = 0, made: int = 0, taken: int = 0, to: int = 0) -> dict[str, str]:
    """A day's line as Yahoo prints it: points, rebounds, field goals as '7/15' and their rate, turnovers."""
    return {
        "12": str(pts),
        "15": str(reb),
        "9004003": f"{made}/{taken}",
        "5": f"{made / taken:.3f}" if taken else "-",
        "19": str(to),
    }


SAT_OUT = {"12": "0", "15": "0", "9004003": "0/0", "5": "-", "19": "0"}
"""A game he never checked into: Yahoo prints a nought in every count."""

TO_COME = {"12": "-", "15": "-", "9004003": "-/-", "5": "-"}


def a_day(
    stage: Stage,
    games: Sequence[ScheduledGame] | None = (),
    projected: Mapping[str, Line] | None = None,
    minutes: Mapping[str, float] | None = None,
    week: Mapping[str, str] | None = None,
) -> nba_day.Day:
    return nba_day.Day(
        day=WEDNESDAY,
        stage=stage,
        games=games,
        projected=projected or {},
        slots=SLOTS,
        minutes=minutes or {},
        week=week or {},
    )


def board(
    mine: list[YahooPlayer],
    theirs: list[YahooPlayer],
    day: nba_day.Day,
    by_points: bool = False,
) -> Summary:
    span = DayRange(day=day.day, first=MONDAY, last=SUNDAY, today=WEDNESDAY)
    return nba_day.board(
        FOUND,
        WEEKS,
        span,
        {"t.1": "4-1", "t.2": "2-3"},
        (mine, theirs),
        None if by_points else SCORED,
        WEIGHTS if by_points else None,
        day,
    )


def rows(summary: Summary, side: str = "mine") -> dict[str, Spot]:
    found = summary.mine if side == "mine" else summary.opponent
    assert found is not None
    return {spot.player: spot for spot in (*found.lineup, *found.bench, *found.reserve)}


def stats(summary: Summary) -> dict[str, str]:
    return {stat.label: stat.value for stat in summary.headline}


def starts(summary: Summary) -> str:
    """Each side's starts as its lineup's line says them ('2 played'), 'mine – theirs': said once, beside each side."""
    said = [re.match(r"(\d+) play", side.detail) if side else None for side in (summary.mine, summary.opponent)]
    return " – ".join(found.group(1) if found else "–" for found in said)


# ── which day ────────────────────────────────────────────────────────────


def test_a_week_opens_on_today_where_it_holds_it_and_on_its_first_day_where_it_does_not() -> None:
    assert nba_day.pick(None, MONDAY, SUNDAY, WEDNESDAY) == WEDNESDAY
    assert nba_day.pick(None, MONDAY, SUNDAY, date(2026, 12, 2)) == MONDAY
    assert nba_day.pick(SUNDAY, MONDAY, SUNDAY, WEDNESDAY) == SUNDAY


def test_a_day_outside_the_week_is_not_found() -> None:
    with pytest.raises(NotFoundError):
        nba_day.pick(date(2026, 11, 30), MONDAY, SUNDAY, WEDNESDAY)


def test_a_weeks_days_run_from_its_first_to_its_last() -> None:
    assert nba_day.days(MONDAY, SUNDAY) == [date(2026, 11, d) for d in range(23, 30)]


@pytest.mark.parametrize(
    ("figures", "did"),
    [(TO_COME, False), (SAT_OUT, False), (line(0, made=0, taken=2), True), (line(12), True)],
)
def test_a_player_has_a_line_once_he_has_done_anything(figures: dict[str, str], did: bool) -> None:
    assert nba_day.played(make_player("A", stats=figures)) is did


# ── a day played ─────────────────────────────────────────────────────────


def test_a_day_played_totals_only_the_starters_and_says_what_the_bench_left_out() -> None:
    games = [game("LAL", "BOS", "complete"), game("DEN", "MIA", "complete")]
    mine = [
        make_player("Guard", team="LAL", selected_position="PG", stats=line(20, 5, made=8, taken=16, to=3)),
        make_player("Center", team="DEN", selected_position="C", stats=line(10, 12, made=4, taken=4, to=1)),
        make_player("Benched", team="BOS", selected_position="BN", stats=line(30, 9, made=12, taken=20)),
    ]
    theirs = [make_player("Rival", team="MIA", selected_position="PG", stats=line(25, 4, made=10, taken=20, to=2))]

    summary = board(mine, theirs, a_day("played", games))

    figures = {c.name: (c.mine, c.theirs, c.lead) for c in summary.categories}
    assert figures["PTS"] == ("30", "25", "mine")
    assert figures["REB"] == ("17", "4", "mine")
    assert figures["FG%"] == (".600", ".500", "mine")  # 12 of 20, not the mean of .500 and 1.000
    assert figures["TO"] == ("4", "2", "theirs")
    assert summary.mine is not None and "30p" in summary.mine.detail and "9r" in summary.mine.detail
    assert starts(summary) == "2 – 1"
    assert summary.days is not None and summary.days.day == WEDNESDAY


def test_a_game_the_box_scores_give_no_minutes_reads_as_sat_out_and_counts_no_start() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [make_player("Rested", team="LAL", selected_position="PG", stats=SAT_OUT)]

    summary = board(mine, [], a_day("played", games, minutes={"rested": 0.0}))

    assert rows(summary)["Rested"].value == nba_day.DNP
    assert rows(summary)["Rested"].line == []
    assert starts(summary) == "0 – 0"


def test_a_game_played_that_filled_no_column_is_a_line_of_noughts_and_a_start() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [make_player("Cameo", team="LAL", selected_position="PG", stats=SAT_OUT)]

    summary = board(mine, [], a_day("played", games, minutes={"cameo": 3.0}))

    row = rows(summary)["Cameo"]
    assert row.value != nba_day.DNP
    assert {stat.label: stat.value for stat in row.line}["PTS"] == "0"
    assert starts(summary) == "1 – 0"


def test_noughts_the_box_scores_cannot_place_are_called_neither_played_nor_sat_out() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [make_player("Unknown", team="LAL", selected_position="PG", stats=SAT_OUT)]

    row = rows(board(mine, [], a_day("played", games)))["Unknown"]

    assert (row.value, row.line) == ("", [])


def test_a_day_played_shows_no_status_since_yahoo_gives_only_todays() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [make_player("Hurt Now", team="LAL", selected_position="PG", status="O", stats=line(20))]

    assert "O" not in rows(board(mine, [], a_day("played", games)))["Hurt Now"].detail.split(" · ")


def test_each_row_keeps_his_week_beside_his_day() -> None:
    games = [game("LAL", "BOS")]
    mine = [make_player("Guard", team="LAL", selected_position="PG", stats=TO_COME)]

    row = rows(board(mine, [], a_day("to come", games, week={"guard": "3G · 22.1p 8.3r 4.0a"})))["Guard"]

    assert "3G · 22.1p 8.3r 4.0a" in row.detail


def test_a_day_played_flags_nothing_to_fix_and_projects_nobody() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [
        make_player("Idle", team="NYK", selected_position="PG", stats=TO_COME),
        make_player("Benched", team="LAL", selected_position="BN", stats=line(15)),
    ]

    summary = board(mine, [], a_day("played", games, {"benched": {"PTS": 20.0}}))

    assert not any(row.mark or row.tone == "warning" or row.projection for row in rows(summary).values())
    assert "Lineup" not in stats(summary)


def test_a_points_day_played_scores_each_side_in_fantasy_points() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [
        make_player("Starter", team="LAL", selected_position="PG", points="31.20", stats=line(20)),
        make_player("Benched", team="BOS", selected_position="BN", points="18.40", stats=line(12)),
    ]
    theirs = [make_player("Rival", team="BOS", selected_position="PG", points="40.10", stats=line(30))]

    summary = board(mine, theirs, a_day("played", games), by_points=True)

    row = rows(summary)["Starter"]
    assert (row.scored, row.scoring) == ("31.2", "final")
    assert summary.categories == []
    assert stats(summary)["Day"] == "31.2 – 40.1"
    assert summary.mine is not None and "18.4" in summary.mine.detail


# ── the day being played ─────────────────────────────────────────────────


def test_the_day_being_played_says_which_games_are_on_or_over_and_shows_what_is_in() -> None:
    games = [game("LAL", "BOS", "in_game"), game("DEN", "MIA")]
    mine = [
        make_player("On", team="LAL", selected_position="PG", points="12.00", stats=line(8)),
        make_player("Later", team="DEN", selected_position="C", stats=TO_COME),
    ]

    summary = board(mine, [], a_day("playing", games, {"later": {"PTS": 20.0, "REB": 10.0}}), by_points=True)

    on, later = rows(summary)["On"], rows(summary)["Later"]
    assert (on.scoring, on.scored) == ("live", "12")
    assert "live" in on.today
    assert (later.scoring, later.projection) == ("projected", "32.0")
    assert summary.mine is not None and "44.0 proj" in summary.mine.points  # 12 in, 32 to come


def test_a_bench_player_whose_game_is_under_way_can_no_longer_be_started() -> None:
    games = [game("LAL", "BOS", "in_game")]
    mine = [
        make_player("Idle", team="NYK", position="C", selected_position="C", stats=TO_COME),
        make_player("Locked", team="LAL", position="C", selected_position="BN", stats=line(4)),
    ]

    summary = board(mine, [], a_day("playing", games))

    assert rows(summary)["Locked"].mark == ""
    assert "Lineup" not in stats(summary)


# ── a day to come ────────────────────────────────────────────────────────


def test_a_bench_player_with_a_game_who_would_add_a_start_is_marked_and_the_idle_starter_flagged() -> None:
    """C sits idle; the bench center plays and fits it, the bench point guard plays but every slot he fits is full."""
    games = [game("LAL", "BOS"), game("DEN", "MIA")]
    mine = [
        make_player("Point", team="LAL", position="PG", selected_position="PG", stats=TO_COME),
        make_player("Idle Big", team="NYK", position="C", selected_position="C", stats=TO_COME),
        make_player("Wing", team="BOS", position="SF", selected_position="Util", stats=TO_COME),
        make_player("Bench Big", team="DEN", position="C", selected_position="BN", stats=TO_COME),
        make_player("Bench Guard", team="MIA", position="PG", selected_position="BN", stats=TO_COME),
    ]

    summary = board(mine, [], a_day("to come", games))

    found = rows(summary)
    assert found["Bench Big"].mark == nba_day.START
    assert found["Bench Guard"].mark == ""
    assert (found["Idle Big"].tone, found["Idle Big"].idle) == ("warning", True)
    assert stats(summary)["Lineup"].startswith("1")
    assert starts(summary) == "2 – 0"


def test_two_bench_players_wanting_the_one_open_slot_count_as_one_start() -> None:
    games = [game("LAL", "BOS"), game("DEN", "MIA")]
    mine = [
        make_player("Point", team="LAL", position="PG", selected_position="PG", stats=TO_COME),
        make_player("Idle Big", team="NYK", position="C", selected_position="C", stats=TO_COME),
        make_player("Wing", team="BOS", position="SF", selected_position="Util", stats=TO_COME),
        make_player("Big One", team="DEN", position="C", selected_position="BN", stats=TO_COME),
        make_player("Big Two", team="MIA", position="C", selected_position="BN", stats=TO_COME),
    ]

    summary = board(mine, [], a_day("to come", games))

    assert {name for name, row in rows(summary).items() if row.mark} == {"Big One", "Big Two"}
    assert stats(summary)["Lineup"].startswith("1")


def test_an_idle_starter_nobody_could_replace_is_left_unflagged() -> None:
    games = [game("LAL", "BOS")]
    mine = [
        make_player("Point", team="LAL", position="PG", selected_position="PG", stats=TO_COME),
        make_player("Idle Big", team="NYK", position="C", selected_position="C", stats=TO_COME),
    ]

    summary = board(mine, [], a_day("to come", games))

    assert rows(summary)["Idle Big"].tone == "neutral"
    assert "Lineup" not in stats(summary)


def test_a_starter_ruled_out_is_flagged_by_his_status_and_never_marked_to_start() -> None:
    games = [game("LAL", "BOS")]
    mine = [
        make_player("Hurt", team="LAL", position="PG", selected_position="PG", status="O", stats=TO_COME),
        make_player("Also Hurt", team="BOS", position="C", selected_position="BN", status="INJ", stats=TO_COME),
    ]

    summary = board(mine, [], a_day("to come", games))

    assert (rows(summary)["Hurt"].value, rows(summary)["Hurt"].tone) == ("O", "warning")
    assert rows(summary)["Also Hurt"].mark == ""


def test_only_your_own_side_is_told_what_to_fix() -> None:
    games = [game("DEN", "MIA")]
    theirs = [
        make_player("Idle Big", team="NYK", position="C", selected_position="C", stats=TO_COME),
        make_player("Bench Big", team="DEN", position="C", selected_position="BN", stats=TO_COME),
    ]

    summary = board([], theirs, a_day("to come", games))

    assert not any(row.mark or row.tone == "warning" for row in rows(summary, "opponent").values())


def test_a_category_day_to_come_shows_each_game_projected_and_no_categories_yet() -> None:
    games = [game("LAL", "BOS")]
    mine = [make_player("Guard", team="LAL", selected_position="PG", stats=TO_COME)]

    summary = board(mine, [], a_day("to come", games, {"guard": {"PTS": 21.4, "REB": 6.0, "AST": 7.2}}))

    assert rows(summary)["Guard"].value == "21p 6r 7a"
    assert summary.categories == []
    assert "Day" not in stats(summary)


def test_a_day_whose_schedule_would_not_load_says_nothing_of_who_plays() -> None:
    mine = [make_player("Guard", team="LAL", selected_position="PG", stats=TO_COME)]

    summary = board(mine, [], a_day("to come", None))

    row = rows(summary)["Guard"]
    assert (row.today, row.idle) == ("", False)
    assert starts(summary) == "– – –"
    assert "Starts" not in stats(summary)


def test_a_bench_player_ruled_out_is_left_to_his_detail_rather_than_flagged() -> None:
    games = [game("LAL", "BOS")]
    mine = [make_player("Hurt Sub", team="LAL", selected_position="BN", status="O", stats=TO_COME)]

    row = rows(board(mine, [], a_day("to come", games)))["Hurt Sub"]

    assert (row.value, row.tone) == ("", "neutral")
    assert "O" in row.detail


def test_a_day_played_shows_the_status_recorded_that_day() -> None:
    games = [game("LAL", "BOS", "complete")]
    mine = [make_player("Was Doubtful", team="LAL", selected_position="PG", status="O", stats=line(20))]
    day = nba_day.Day(day=WEDNESDAY, stage="played", games=games, statuses={"was-doubtful": "GTD"})

    assert rows(board(mine, [], day))["Was Doubtful"].detail.split(" · ")[2] == "GTD"


def test_statuses_seen_on_the_day_being_played_are_kept_the_last_seen_standing() -> None:
    log = FakeDayLog({WEDNESDAY: {"a": "GTD", "b": ""}})

    nba_day.record_statuses(log, WEDNESDAY, [make_player("A", status="O"), make_player("C")])

    assert log.statuses(WEDNESDAY) == {"a": "O", "b": "", "c": ""}


def test_minutes_of_a_day_that_stood_are_kept_once_and_the_kept_ones_answer_after() -> None:
    log = FakeDayLog(minutes={WEDNESDAY: {"a": 0.0}})

    answered = nba_day.record_minutes(log, WEDNESDAY, {"a": 12.0, "b": 30.0})

    assert answered == {"a": 0.0, "b": 30.0}
    assert log.minutes(WEDNESDAY) == {"a": 0.0, "b": 30.0}
    # Sleeper's window has moved on: the day reads what was kept.
    assert nba_day.record_minutes(log, WEDNESDAY, {}) == {"a": 0.0, "b": 30.0}


def test_a_status_seen_before_tip_off_is_the_one_kept_for_the_day() -> None:
    """GTD before his game, out once it is on: the day is read as the game-time decision it was played under."""
    log = FakeDayLog()
    early = [game("LAL", "BOS")]
    later = [game("LAL", "BOS", "in_game")]

    nba_day.record_statuses(log, WEDNESDAY, [make_player("A", team="LAL", status="GTD")], early)
    nba_day.record_statuses(log, WEDNESDAY, [make_player("A", team="LAL", status="O")], later)

    assert nba_day.recorded(log, WEDNESDAY) == {"a": "GTD"}


def test_with_no_status_seen_before_tip_off_the_days_last_stands() -> None:
    log = FakeDayLog()

    nba_day.record_statuses(
        log, WEDNESDAY, [make_player("A", team="LAL", status="O")], [game("LAL", "BOS", "complete")]
    )
    nba_day.record_statuses(log, WEDNESDAY, [make_player("B", team="NYK", status="INJ")])

    assert nba_day.recorded(log, WEDNESDAY) == {"a": "O", "b": "INJ"}


# ── injuries kept, and rest nights ──────────────────────────────────

MON, TUE, WED = date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25)


def test_an_injury_is_kept_as_it_is_seen_and_stays_once_the_report_drops_it() -> None:
    log = FakeDayLog()

    nba_day.record_injuries(log, MON, {"a": ("Left hip, soreness", "Caruso left with hip soreness.")})
    nba_day.record_injuries(log, TUE, {"a": ("Left hip, soreness", "Out Tuesday.")})
    kept = nba_day.record_injuries(log, WED, {})

    assert kept == {"a": [nba_day.Hurt("Left hip, soreness", MON, TUE)]}
    assert log.injuries() == kept


def test_a_new_injury_starts_a_record_of_its_own_and_a_rest_night_is_kept_as_one() -> None:
    log = FakeDayLog()
    nba_day.record_injuries(log, MON, {"a": ("Left ankle, sprain", "")})

    kept = nba_day.record_injuries(log, WED, {"a": ("Left ankle, sprain", ""), "b": ("", "He is out for rest.")})
    again = nba_day.record_injuries(log, WED, {"a": ("Left ankle, sprain", ""), "c": ("", "")})

    assert kept["a"] == [nba_day.Hurt("Left ankle, sprain", MON, WED)]
    assert kept["b"] == [nba_day.Hurt("Rest", WED, WED, rest=True)]
    assert again == kept and "c" not in again
    nba_day.record_injuries(log, TUE, {"a": ("Right knee, soreness", "")})
    assert [h.injury for h in log.injuries()["a"]] == ["Left ankle, sprain", "Right knee, soreness"]


@pytest.mark.parametrize(
    ("words", "rest"),
    [("Load management", True), ("He is resting on the second night", True), ("Left knee, soreness", False)],
)
def test_a_reports_words_say_whether_a_night_off_is_rest(words: str, rest: bool) -> None:
    assert nba_day.says_rest(words) is rest


def test_a_missed_night_is_rest_only_by_what_was_kept_of_it() -> None:
    """A rest report rests him any night; a back-to-back's second night only with a well status kept for it."""
    rested = nba_day.Hurt("Rest", MON, MON, rest=True)
    hurt = nba_day.Hurt("Left knee, soreness", WED, WED)
    rest = nba_day.rest_of([rested, hurt], {TUE: "", WED: ""})

    assert rest(MON, False)
    assert rest(TUE, True) and not rest(TUE, False)
    assert not rest(WED, True)  # well by Yahoo, but a report covers the day
    assert not nba_day.rest_of([], {TUE: "O"})(TUE, True)
    assert not nba_day.rest_of([], {})(TUE, True)  # the schedule alone says nothing


# ── a day played against the best lineup ────────────────────────────────


def test_a_day_counts_the_starts_a_benched_player_who_played_would_have_added() -> None:
    mine = [
        make_player("Starter", position="PG", selected_position="PG", stats=line(20)),
        make_player("Idle", position="C", selected_position="C", stats=TO_COME),
        make_player("Benched", position="C", selected_position="BN", stats=line(15)),
        make_player("Hurt", position="C", selected_position="IL", stats=line(30)),
    ]

    period = nba_day.lineup_period(5, WEDNESDAY, mine, ("PG", "C"), by_points=False, minutes={}).period

    assert (period.week, period.scored, period.best) == (5, 1, 2)
    assert [(b.player, b.lost, b.day) for b in period.benched] == [("Benched", 1, WEDNESDAY)]


def test_a_benched_player_who_sat_out_cost_nothing() -> None:
    mine = [
        make_player("Starter", position="PG", selected_position="PG", stats=line(20)),
        make_player("Rested", position="C", selected_position="BN", stats=SAT_OUT),
    ]

    period = nba_day.lineup_period(5, WEDNESDAY, mine, ("PG", "C"), by_points=False, minutes={"rested": 0.0}).period

    assert (period.scored, period.best, period.benched) == (1, 1, ())


def test_a_benched_player_with_minutes_and_no_figure_counted_as_a_start() -> None:
    mine = [make_player("Cameo", position="C", selected_position="BN", stats=SAT_OUT)]

    period = nba_day.lineup_period(5, WEDNESDAY, mine, ("C",), by_points=False, minutes={"cameo": 4.0}).period

    assert period.best == 1 and period.scored == 0


def test_a_points_day_counts_the_points_the_bench_held_over_the_starter_it_would_have_replaced() -> None:
    mine = [
        make_player("Starter", position="C", selected_position="C", stats=line(10), points="12.5"),
        make_player("Benched", position="C", selected_position="BN", stats=line(30), points="40"),
    ]

    period = nba_day.lineup_period(2, WEDNESDAY, mine, ("C",), by_points=True, minutes={}).period

    assert (period.scored, period.best) == (12.5, 40)
    assert [(b.player, b.lost) for b in period.benched] == [("Benched", 27.5)]


def test_a_week_is_rescored_with_the_lines_the_best_lineups_add_and_drop() -> None:
    benched = make_player(
        "Benched", position="C", selected_position="BN", stats={"12": "20", "9004003": "10/10", "19": "3"}
    )
    idle = make_player("Idle", position="C", selected_position="C", stats={"12": "2", "9004003": "0/0"})
    day = nba_day.lineup_period(5, WEDNESDAY, [idle, benched], ("C",), by_points=False, minutes={"idle": 0.0})
    swapped = nba_day.AgainstBest(period=day.period, added=(benched,), dropped=(idle,))
    week = {"12": "400", "15": "200", "5": ".500", "9004003": "100/200", "19": "50"}

    found = nba_day.rescored(week, [swapped], SCORED)

    assert (found["PTS"], found["REB"], found["TO"]) == (418, 200, 53)
    assert found["FG%"] == pytest.approx(110 / 210)


def test_a_percentage_the_scoreboard_prints_no_shots_for_keeps_its_figure() -> None:
    assert nba_day.rescored({"5": ".480"}, [], SCORED)["FG%"] == pytest.approx(0.48)


def test_the_best_lineup_names_who_it_would_have_swapped() -> None:
    mine = [
        make_player("Idle", position="C", selected_position="C", stats=TO_COME),
        make_player("Benched", position="C", selected_position="BN", stats=line(15)),
    ]

    found = nba_day.lineup_period(5, WEDNESDAY, mine, ("C",), by_points=False, minutes={})

    assert ([p.name for p in found.added], [p.name for p in found.dropped]) == (["Benched"], ["Idle"])
