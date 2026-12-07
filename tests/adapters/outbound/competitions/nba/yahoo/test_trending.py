from datetime import UTC, date, datetime

import pytest
from support.espn import FakeESPN
from support.nba import FakeNBA, FakeYahoo, box_scores, game_log, make_player, nba_provider

from thefrontoffice.adapters.outbound.platforms.espn.errors import ESPNAPIError
from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport, Lineup
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError

POELTL = make_player("Jakob Poeltl", "C", "TOR", key="poeltl")
MINE = make_player("Roster One", "PF", "TOR", key="one")
RIVAL = make_player("Rival One", "SG", "TOR", key="rival")
BARNES_OUT = [
    InjuryReport(
        name="Scottie Barnes",
        club="TOR",
        status="Out",
        updated=datetime(2026, 11, 18, tzinfo=UTC),
        returns=date(2026, 11, 22),
    )
]


def _toronto() -> FakeNBA:
    """Barnes played Toronto's first four games and sat the next four; Poeltl played fifteen minutes beside him and
    thirty without; the others the same minutes throughout."""
    days = range(1, 9)
    return FakeNBA(
        scores=box_scores(
            {
                "s1": [game_log("s1", d, 35.0, pts=25) for d in (4, 3, 2, 1)],
                "c1": [
                    game_log("c1", d, 30.0 if d > 4 else 15.0, fga=12.0 if d > 4 else 4.0, pts=12 if d > 4 else 6)
                    for d in reversed(days)
                ],
                "m1": [game_log("m1", d, 25.0, fga=8.0) for d in reversed(days)],
                "r1": [game_log("r1", d, 25.0, fga=8.0) for d in reversed(days)],
            },
            {"s1": "Scottie Barnes", "c1": "Jakob Poeltl", "m1": "Roster One", "r1": "Rival One"},
        )
    )


def _yahoo() -> FakeYahoo:
    yahoo = FakeYahoo(roster=[MINE], available=[POELTL])
    yahoo.others = {"t.2": [RIVAL]}
    return yahoo


def test_the_board_holds_yours_whatever_their_trend_and_the_wires_rising_role_with_why() -> None:
    board = nba_provider(_yahoo(), nba=_toronto(), espn=FakeESPN(injuries=BARNES_OUT)).usage_trends("")

    assert [(t.name, t.held) for t in board.trends] == [("Jakob Poeltl", "free"), ("Roster One", "mine")]
    [poeltl, _] = board.trends
    assert poeltl.breakout and poeltl.reason is not None
    assert [mate.name for mate in poeltl.reason.teammates] == ["Scottie Barnes"]
    assert board.recent == "last 5 games"


def test_a_board_whose_season_totals_will_not_load_reads_beside_the_window() -> None:
    nba = _toronto()
    nba.season_error = SleeperAPIError("down")

    board = nba_provider(_yahoo(), nba=nba).usage_trends("")

    [poeltl] = [t for t in board.trends if t.name == "Jakob Poeltl"]
    assert poeltl.measures[0].season == 22.5


def test_a_board_whose_box_scores_will_not_load_is_refused() -> None:
    nba = _toronto()
    nba.scores_error = SleeperAPIError("down")

    with pytest.raises(SleeperAPIError):
        nba_provider(_yahoo(), nba=nba).usage_trends("")


def test_starts_are_read_off_espns_box_scores_for_the_days_played() -> None:
    espn = FakeESPN()
    espn.lineups = [Lineup(day=date(2026, 11, d), club="TOR", started={"Roster One": True}) for d in range(1, 9)]

    board = nba_provider(_yahoo(), nba=_toronto(), espn=espn).usage_trends("")

    assert espn.lineup_days == [date(2026, 11, d) for d in range(1, 9)]
    [mine] = [t for t in board.trends if t.name == "Roster One"]
    assert mine.start_source == "reported"


def test_starts_are_inferred_where_espns_box_scores_will_not_load() -> None:
    espn = FakeESPN()
    espn.lineups_error = ESPNAPIError("down")

    board = nba_provider(_yahoo(), nba=_toronto(), espn=espn).usage_trends("")

    assert {t.start_source for t in board.trends} == {"inferred"}
