"""Tests for the schedule grid's sport-neutral policy: `competitions/schedule_grid.py`."""

from datetime import date

from thefrontoffice.adapters.outbound.competitions import schedule_grid
from thefrontoffice.adapters.outbound.competitions.matchups import Defense, Matchup
from thefrontoffice.domain.models import GridGame, GridPeriod, GridRow, GridStrength


def _periods(*marks: str) -> list[GridPeriod]:
    return [GridPeriod(key=str(i), label=f"W{i}", mark=mark) for i, mark in enumerate(marks, start=1)]


def _ranked(rank: int, scale: int = 32, position: str = "") -> list[GridStrength]:
    return [GridStrength(position=position, rank=rank, scale=scale)]


def _row(*games: list[GridGame]) -> GridRow:
    return GridRow(club="DET", games=list(games))


def _game(rank: int, scale: int = 32, position: str = "") -> GridGame:
    return GridGame(opponent="ATL", home=True, strength=_ranked(rank, scale, position))


def test_a_row_per_club_carries_its_games_each_period_home_and_away_with_the_opponents_strength() -> None:
    """Week 1 DET hosts ATL; week 2 DET is at chi (any case); week 3 DET has a bye. MIA, named, plays nothing."""
    periods = _periods("", "", "")
    found = schedule_grid.rows(
        periods,
        [(0, "DET", "ATL"), (1, "chi", "det"), (7, "X", "Y")],
        lambda club: _ranked(3) if club == "ATL" else [],
        held={"DET": (2, 1)},
        clubs=["MIA"],
    )

    assert [r.club for r in found] == ["ATL", "CHI", "DET", "MIA"]
    det = found[2]
    assert [[(g.opponent, g.home) for g in week] for week in det.games] == [[("ATL", True)], [("CHI", False)], []]
    assert det.games[0][0].strength[0].rank == 3
    assert (det.yours, det.theirs) == (2, 1)
    assert found[3].games == [[], [], []]


def test_a_period_is_off_where_fewer_clubs_play_than_in_the_median_one_and_never_where_nobody_plays() -> None:
    """Four clubs play period 1, two period 2, four period 3, none period 4: the median of 4, 2, 4 is 4."""
    periods = _periods("", "", "", "")
    found = schedule_grid.rows(
        periods, [(0, "A", "B"), (0, "C", "D"), (1, "A", "C"), (2, "A", "B"), (2, "C", "D")], _no
    )

    marked = schedule_grid.off(periods, found)

    assert [p.off for p in marked] == [False, True, False, False]
    assert [schedule_grid.off_nights(r, marked) for r in found] == [1, 0, 1, 0]


def test_back_to_backs_count_a_game_the_day_after_another_and_a_gap_breaks_the_run() -> None:
    days = [date(2026, 11, 23), date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 27)]
    row = _row([_game(1)], [_game(1)], [], [_game(1)])

    assert schedule_grid.back_to_backs(row, days) == 1


def test_a_rows_difficulty_blanks_and_doubles() -> None:
    row = _row([_game(2, 5), _game(4, 5)], [], [_game(3, 5)])

    assert (schedule_grid.difficulty(row), schedule_grid.blanks(row), schedule_grid.doubles(row)) == (9, 1, 1)


def test_a_run_through_the_marked_periods_reads_easy_hard_or_mixed_by_its_games_mean_rank() -> None:
    """Weeks 2 and 3 are marked; week 1's game is not read."""
    periods = _periods("", "playoffs", "playoffs")

    easy = schedule_grid.run(_row([_game(32)], [_game(1)], [_game(5)]), periods)
    hard = schedule_grid.run(_row([_game(1)], [_game(30)], [_game(28)]), periods)
    mixed = schedule_grid.run(_row([_game(1)], [_game(1)], [_game(32)]), periods)

    assert (easy and easy.value, easy and easy.tone) == ("easy", "good")
    assert (hard and hard.value, hard and hard.tone) == ("hard", "warning")
    assert mixed is not None and mixed.value == "mixed"


def test_a_run_reads_one_positions_rank_and_none_without_marked_periods_or_ranked_games() -> None:
    periods = _periods("playoffs")
    row = _row([GridGame(opponent="ATL", home=True, strength=[*_ranked(32), *_ranked(1, position="RB")])])

    by_rb = schedule_grid.run(row, periods, "RB")

    assert by_rb is not None and by_rb.value == "easy"
    assert schedule_grid.run(row, _periods("")) is None
    assert schedule_grid.run(_row([]), periods) is None


def test_each_row_carries_each_figure_by_its_label() -> None:
    [row] = schedule_grid.with_figures([_row([], [_game(1)])], {"Blank": schedule_grid.blanks})

    assert row.figures == {"Blank": 1}


def test_a_clubs_strength_is_its_defense_against_every_position_then_each_one_it_has_a_record_at() -> None:
    allowed = {("ATL", "RB"): Matchup(opponent="ATL", position="RB", allowed=20.0, rank=2, defenses=32)}

    strength = schedule_grid.matchup_strengths(allowed, {"ATL": Defense("ATL", 5, 32)}, ["QB", "RB"])

    assert [(s.position, s.rank, s.scale) for s in strength("ATL")] == [("", 5, 32), ("RB", 2, 32)]
    assert strength("DET") == []


def _no(club: str) -> list[GridStrength]:
    return []


def test_each_period_can_read_its_opponents_by_its_own_ranks() -> None:
    periods = _periods("", "")
    by_period = [lambda club: _ranked(1), lambda club: _ranked(9)]

    [_, det] = schedule_grid.rows(periods, [(0, "DET", "ATL"), (1, "DET", "ATL")], _no, by_period=by_period)

    assert [week[0].strength[0].rank for week in det.games] == [1, 9]


def test_a_rank_read_as_of_another_period_says_so_after_its_detail() -> None:
    allowed = {("ATL", "RB"): Matchup(opponent="ATL", position="RB", allowed=20.0, rank=2, defenses=32)}

    strength = schedule_grid.matchup_strengths(allowed, {"ATL": Defense("ATL", 5, 32)}, ["RB"], "rank as of W14")

    assert all(s.detail.endswith("· rank as of W14") for s in strength("ATL"))


def test_a_clubs_players_are_counted_for_each_side_whatever_the_platforms_casing() -> None:
    assert schedule_grid.held(["LAL", "lal", "BOS"], ["Bos"]) == {"LAL": (2, 0), "BOS": (1, 1)}
