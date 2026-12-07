"""Tests for FPL's usage trends: `premier_league/trends.py`.

Ten gameweeks are over, Arsenal and Liverpool playing each other in every one. P8 is yours and plays every minute;
P200, on the market, sat on the bench until GW7 and has started every match since, the gameweek P202, the Liverpool
midfielder ahead of him, was hurt.
"""

from dataclasses import replace

import pytest
from support.fpl import ENTRY_ID, SQUAD_PLAYERS, FakeFPL, game, player, provider
from support.stores import FakeProjectionLog, FakeUntouchable

from thefrontoffice.adapters.outbound.competitions.premier_league.fpl import FPLProvider
from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import Fixture, LiveStat, PlayerGame
from thefrontoffice.domain.models import UsageTrends

SEASON = [
    Fixture(event=w, home="ARS", away="LIV", home_difficulty=3, away_difficulty=3, finished=True) for w in range(1, 11)
]
STARTER = replace(SQUAD_PLAYERS[8], minutes=900, expected_goal_involvements=3.0)
RISER = replace(player(200, "MID", 5.0, team="LIV"), minutes=400, expected_goal_involvements=2.0)
KEEPER = replace(player(201, "GKP", 4.0, team="LIV"), minutes=900)
HURT = replace(player(202, "MID", 6.0, team="LIV", status="i", news="Knee injury"), minutes=540, starts=6)

LOGS: dict[int, list[PlayerGame]] = {
    200: [
        replace(game(w, 8 if w > 6 else 1, minutes=90 if w > 6 else 10, opponent="ARS"), home=False)
        for w in range(1, 11)
    ],
    202: [
        replace(game(w, 6 if w <= 6 else 0, minutes=90 if w <= 6 else 0, opponent="ARS"), home=False)
        for w in range(1, 11)
    ],
}
"""The riser's and the hurt midfielder's logs, for a teammate split."""


def _results() -> dict[int, dict[int, LiveStat]]:
    def week(w: int) -> dict[int, LiveStat]:
        riser = (
            LiveStat(points=6, minutes=90, matches=1, involvements=0.6, starts=1)
            if w > 6
            else LiveStat(0, 10, matches=1)
        )
        starter = LiveStat(points=5, minutes=90, matches=1, involvements=0.3)
        return {8: starter, 200: riser, 201: LiveStat(points=2, minutes=90, matches=1)}

    return {w: week(w) for w in range(1, 11)}


def _board(fixtures: list[Fixture] | None = None, error: Exception | None = None) -> UsageTrends:
    players = {**SQUAD_PLAYERS, 8: STARTER, 200: RISER, 201: KEEPER, 202: HURT}
    fpl = provider(
        finished=10,
        upcoming=11,
        players=players,
        results=_results(),
        season_fixtures=fixtures,
        season_fixtures_error=error,
        games=LOGS,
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


def test_the_market_riser_carries_the_hurt_teammate_whose_minutes_he_took_and_his_promotion() -> None:
    riser = next(t for t in _board(SEASON).trends if t.player_id == "200")

    assert riser.reason is not None
    assert [m.name for m in riser.reason.teammates] == ["Player 202"]
    assert riser.new_starter


def test_reasons_are_read_in_one_batch_for_the_rising_rows_shown_alone() -> None:
    players = {**SQUAD_PLAYERS, 8: STARTER, 200: RISER, 201: KEEPER, 202: HURT}
    fake = FakeFPL(finished=10, upcoming=11, players=players, results=_results(), season_fixtures=SEASON, games=LOGS)
    FPLProvider(ENTRY_ID, client=fake, untouchable=FakeUntouchable(), pregame=FakeProjectionLog()).usage_trends("900")

    [asked] = fake.summary_requests
    assert 200 in asked and 8 not in asked
