from support.nba import box_scores, game_log, make_player

from thefrontoffice.adapters.outbound.competitions.nba.trends import read
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBASeason

WARE = make_player("Kel'el Ware", "C", "mia", key="ware")


def _ware(minutes: list[float], fga: float = 6.0) -> dict[str, list]:
    """His games newest first, one a day from the 20th back."""
    return {"w1": [game_log("w1", 20 - i, m, team="MIA", fga=fga) for i, m in enumerate(minutes)]}


def test_his_last_five_games_are_set_beside_his_season_totals() -> None:
    scores = box_scores(_ware([31.0] * 5 + [21.0] * 5, fga=10.0), {"w1": "Kel'el Ware"})
    season = {"w1": NBASeason(player_id="w1", season="2026", games=20, minutes=420.0, totals={"fga": 120.0})}

    [row] = read([(WARE, "free")], scores, season)

    minutes, usage = row.measures
    assert (minutes.label, minutes.recent, minutes.season, minutes.way) == ("Min", 31.0, 21.0, "up")
    assert (usage.recent, usage.season, usage.way) == (10.0, 6.0, "up")
    assert (row.player_id, row.team, row.held, row.games, row.breakout) == ("ware", "MIA", "free", 5, True)


def test_the_sparkline_runs_oldest_first_over_his_last_ten_games() -> None:
    minutes = [float(m) for m in range(30, 18, -1)]  # twelve games, newest first

    [row] = read([(WARE, "mine")], box_scores(_ware(minutes), {"w1": "Kel'el Ware"}), {})

    assert row.measures[0].run == list(reversed(minutes[:10]))


def test_without_season_totals_he_is_set_beside_every_game_of_the_window() -> None:
    [row] = read([(WARE, "mine")], box_scores(_ware([30.0] * 5 + [10.0] * 5), {"w1": "Kel'el Ware"}), {})

    assert (row.measures[0].recent, row.measures[0].season) == (30.0, 20.0)


def test_a_player_the_box_scores_cannot_place_or_with_one_game_is_left_out() -> None:
    scores = box_scores(_ware([30.0]), {"w1": "Kel'el Ware"})
    stranger = make_player("Nobody Known", key="nobody")

    assert read([(WARE, "free"), (stranger, "free")], scores, {}) == []
