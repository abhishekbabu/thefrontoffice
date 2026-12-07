from datetime import date

from support.nba import box_scores, game_log, make_player

from thefrontoffice.adapters.outbound.competitions.nba.trends import days, lineups, read, started, starters
from thefrontoffice.adapters.outbound.platforms.espn.types import Lineup
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, NBASeason

WARE = make_player("Kel'el Ware", "C", "mia", key="ware")


def _ware(minutes: list[float], fga: float = 6.0) -> dict[str, list]:
    """His games newest first, one a day from the 20th back."""
    return {"w1": [game_log("w1", 20 - i, m, team="MIA", fga=fga) for i, m in enumerate(minutes)]}


def test_his_last_five_games_are_set_beside_his_season_totals() -> None:
    scores = box_scores(_ware([31.0] * 5 + [21.0] * 5, fga=10.0), {"w1": "Kel'el Ware"})
    season = {"w1": NBASeason(player_id="w1", season="2026", games=20, minutes=420.0, totals={"fga": 120.0})}

    [row] = read([(WARE, "free")], scores, season, {})

    minutes, usage = row.measures
    assert (minutes.label, minutes.recent, minutes.season, minutes.way) == ("Min", 31.0, 21.0, "up")
    assert (usage.recent, usage.season, usage.way) == (10.0, 6.0, "up")
    assert (row.player_id, row.team, row.held, row.games, row.breakout) == ("ware", "MIA", "free", 5, True)


def test_the_sparkline_runs_oldest_first_over_his_last_ten_games() -> None:
    minutes = [float(m) for m in range(30, 18, -1)]  # twelve games, newest first

    [row] = read([(WARE, "mine")], box_scores(_ware(minutes), {"w1": "Kel'el Ware"}), {}, {})

    assert row.measures[0].run == list(reversed(minutes[:10]))


def test_without_season_totals_he_is_set_beside_every_game_of_the_window() -> None:
    [row] = read([(WARE, "mine")], box_scores(_ware([30.0] * 5 + [10.0] * 5), {"w1": "Kel'el Ware"}), {}, {})

    assert (row.measures[0].recent, row.measures[0].season) == (30.0, 20.0)


def test_a_player_the_box_scores_cannot_place_or_with_one_game_is_left_out() -> None:
    scores = box_scores(_ware([30.0]), {"w1": "Kel'el Ware"})
    stranger = make_player("Nobody Known", key="nobody")

    assert read([(WARE, "free"), (stranger, "free")], scores, {}, {}) == []


def _game(pid: str, day: int, opening: float, minutes: float = 30.0) -> NBAGameLog:
    return NBAGameLog(
        player_id=pid, date=f"2026-11-{day:02d}", opponent="BOS", stats={}, team="MIA", minutes=minutes, opening=opening
    )


def _club(days: range, ware: dict[int, float]) -> dict[str, list[NBAGameLog]]:
    """Five regulars who open every game at 600 seconds of the first quarter, and Ware, who opens with `ware`'s."""
    logs = {f"r{i}": [_game(f"r{i}", d, 600.0 - i) for d in reversed(days)] for i in range(5)}
    return logs | {"w1": [_game("w1", d, ware.get(d, 0.0)) for d in reversed(days)]}


def test_the_five_longest_first_quarters_started_a_game_no_box_score_names_starters_for() -> None:
    scores = box_scores(_club(range(1, 3), {1: 120.0, 2: 700.0}), {"w1": "Kel'el Ware"})

    cutoff = starters(scores)

    assert cutoff == {("MIA", "2026-11-01"): 596.0, ("MIA", "2026-11-02"): 597.0}
    assert started("Kel'el Ware", scores.logs["w1"], {}, cutoff) == ([False, True], "inferred")
    assert started("Kel'el Ware", [_game("x", 9, 0.0)], {}, cutoff) == ([False], "inferred")


def _lineup(day: int, started: dict[str, bool], club: str = "MIA") -> Lineup:
    return Lineup(day=date(2026, 11, day), club=club, started=started)


def test_a_box_score_says_who_started_whatever_his_first_quarter() -> None:
    """Benched two minutes in, he started; on early off the bench for a long first quarter, he did not."""
    scores = box_scores(_club(range(1, 3), {1: 120.0, 2: 700.0}), {"w1": "Kel'el Ware"})
    reported = lineups([_lineup(1, {"Kelel Ware": True}), _lineup(2, {"Kel'el Ware": False})])

    assert started("Kel'el Ware", scores.logs["w1"], reported, starters(scores)) == ([True, False], "reported")


def test_a_game_without_a_box_score_or_a_name_it_lists_twice_is_inferred() -> None:
    scores = box_scores(_club(range(1, 4), {1: 700.0, 2: 700.0, 3: 120.0}), {"w1": "Kel'el Ware"})
    # Game 1 has no box score; game 2's names him twice; game 3's is another club's.
    reported = lineups(
        [_lineup(2, {"Kel'el Ware": False, "Kelel Ware": False}), _lineup(3, {"Kel'el Ware": True}, club="BOS")]
    )

    assert started("Kel'el Ware", scores.logs["w1"], reported, starters(scores)) == ([True, True, False], "inferred")


def test_a_club_is_read_under_espns_spelling_of_it() -> None:
    log = NBAGameLog(player_id="w1", date="2026-11-01", opponent="BOS", stats={}, team="GSW")

    found = started("Kel'el Ware", [log], lineups([_lineup(1, {"Kel'el Ware": True}, club="GS")]), {})

    assert found == ([True], "reported")


def test_box_scores_are_wanted_for_the_days_of_each_players_last_ten_games() -> None:
    scores = box_scores(_club(range(1, 13), {}), {"w1": "Kel'el Ware"})

    assert days(scores) == {date(2026, 11, d) for d in range(3, 13)}


def test_a_player_promoted_into_the_lineup_is_a_new_starter() -> None:
    bench = dict.fromkeys(range(1, 6), 150.0)
    scores = box_scores(_club(range(1, 11), bench | dict.fromkeys(range(6, 11), 700.0)), {"w1": "Kel'el Ware"})

    [row] = read([(WARE, "free")], scores, {}, {})

    assert (row.new_starter, row.start_source) == (True, "inferred")


def test_a_new_starter_by_his_box_scores_is_reported() -> None:
    """His first quarters never moved; the box scores say he went from the bench into the lineup."""
    scores = box_scores(_club(range(1, 11), dict.fromkeys(range(1, 11), 300.0)), {"w1": "Kel'el Ware"})
    reported = lineups([_lineup(d, {"Kel'el Ware": d > 5}) for d in range(1, 11)])

    [row] = read([(WARE, "free")], scores, {}, reported)

    assert (row.new_starter, row.start_source) == (True, "reported")
