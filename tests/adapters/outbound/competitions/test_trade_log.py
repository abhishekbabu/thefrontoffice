"""Tests for logging trades made, as every competition does: `competitions/trade_log.py`."""

from datetime import UTC, datetime

from thefrontoffice.adapters.outbound.competitions.trade_log import Made, logged
from thefrontoffice.domain.models import TradeLog

EARLY = Made(when=datetime(2026, 10, 1, tzinfo=UTC), team_id="2", gave=("a", "b"), got=("c",))
LATE = Made(when=datetime(2026, 11, 1, tzinfo=UTC), team_id="3", gave=("c",), got=("d",))

POINTS = {"a": (30.0, 3), "b": (12.0, 2), "c": (55.0, 4), "d": (8.0, 1)}


def _log() -> list[str]:
    return [t.team for t in _logged().trades]


def _logged() -> TradeLog:
    return logged(
        [EARLY, LATE],
        measure="points",
        team=lambda team_id: f"Team {team_id}",
        name=str.upper,
        scored=lambda pid, _: POINTS[pid],
    )


def test_the_newest_trade_comes_first() -> None:
    assert _log() == ["Team 3", "Team 2"]


def test_a_side_is_its_players_scoring_together() -> None:
    early = _logged().trades[1]

    assert (early.gave.players, early.gave.scored, early.gave.games) == (["A", "B"], 42.0, 5)
    assert (early.got.player_ids, early.got.scored) == (["c"], 55.0)


def test_each_player_is_read_against_the_trade_he_moved_in() -> None:
    seen: list[tuple[str, str]] = []

    logged(
        [EARLY, LATE],
        measure="value",
        team=str,
        name=str,
        scored=lambda pid, trade: seen.append((pid, trade.team_id)) or (0.0, 0),
    )

    assert sorted(seen) == [("a", "2"), ("b", "2"), ("c", "2"), ("c", "3"), ("d", "3")]


def test_a_side_with_no_games_since_has_no_figure_rather_than_a_zero() -> None:
    log = logged([EARLY], measure="points", team=str, name=str, scored=lambda *_: (0.0, 0))

    assert (log.trades[0].gave.scored, log.trades[0].gave.games) == (None, 0)


def test_a_side_whose_players_played_and_scored_nothing_reads_zero() -> None:
    log = logged([EARLY], measure="points", team=str, name=str, scored=lambda *_: (0.0, 1))

    assert log.trades[0].got.scored == 0.0
