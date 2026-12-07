"""Tests for FPL's usage trends: `premier_league/trends.py`.

Ten gameweeks are over, Arsenal and Liverpool playing each other in every one. P8 is yours and plays every minute;
P200, on the market, sat on the bench until GW7 and has started every match since.
"""

from dataclasses import replace

import pytest
from support.fpl import SQUAD_PLAYERS, player, provider

from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import Fixture, LiveStat
from thefrontoffice.domain.models import UsageTrends

SEASON = [
    Fixture(event=w, home="ARS", away="LIV", home_difficulty=3, away_difficulty=3, finished=True) for w in range(1, 11)
]
STARTER = replace(SQUAD_PLAYERS[8], minutes=900, expected_goal_involvements=3.0)
RISER = replace(player(200, "MID", 5.0, team="LIV"), minutes=400, expected_goal_involvements=2.0)
KEEPER = replace(player(201, "GKP", 4.0, team="LIV"), minutes=900)


def _results() -> dict[int, dict[int, LiveStat]]:
    def week(w: int) -> dict[int, LiveStat]:
        riser = LiveStat(points=6, minutes=90, matches=1, involvements=0.6) if w > 6 else LiveStat(0, 10, matches=1)
        starter = LiveStat(points=5, minutes=90, matches=1, involvements=0.3)
        return {8: starter, 200: riser, 201: LiveStat(points=2, minutes=90, matches=1)}

    return {w: week(w) for w in range(1, 11)}


def _board(fixtures: list[Fixture] | None = None, error: Exception | None = None) -> UsageTrends:
    players = {**SQUAD_PLAYERS, 8: STARTER, 200: RISER, 201: KEEPER}
    fpl = provider(
        finished=10,
        upcoming=11,
        players=players,
        results=_results(),
        season_fixtures=fixtures,
        season_fixtures_error=error,
    )
    return fpl.usage_trends("900")


def test_the_market_player_now_starting_is_a_breakout_and_your_steady_starter_stays_on_the_board() -> None:
    board = _board(SEASON)

    riser = next(t for t in board.trends if t.player_id == "200")
    minutes, xgi = riser.measures
    assert (riser.held, riser.games, riser.breakout) == ("free", 4, True)
    assert (minutes.label, minutes.recent, minutes.season, minutes.way) == ("Min", 90.0, 40.0, "up")
    assert (xgi.label, xgi.way) == ("xGI/90", "up")
    assert (xgi.recent, xgi.season) == pytest.approx((0.6, 0.45))
    assert next(t for t in board.trends if t.player_id == "8").held == "mine"
    assert (board.recent, board.watchable) == ("last 4 GWs", False)


def test_a_goalkeeper_is_read_on_his_minutes_alone() -> None:
    keeper = replace(KEEPER, minutes=400)
    players = {**SQUAD_PLAYERS, 201: keeper}
    board = provider(finished=10, upcoming=11, players=players, results=_results(), season_fixtures=SEASON)

    [row] = [t for t in board.usage_trends("900").trends if t.player_id == "201"]

    assert [m.label for m in row.measures] == ["Min"]


def test_season_minutes_are_spread_over_the_finished_gameweeks_where_the_fixtures_will_not_load() -> None:
    board = _board(error=FPLAPIError("down"))

    riser = next(t for t in board.trends if t.player_id == "200")
    assert riser.measures[0].season == 40.0


def test_results_that_will_not_load_refuse_the_board() -> None:
    with pytest.raises(FPLAPIError):
        provider(finished=10, upcoming=11, results_error=FPLAPIError("down")).usage_trends("900")
