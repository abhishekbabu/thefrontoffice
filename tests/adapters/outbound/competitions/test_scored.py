"""Tests for what players have scored since a round: `competitions/scored.py`."""

from thefrontoffice.adapters.outbound.competitions.scored import since


def test_points_are_summed_from_the_round_on_with_how_many_were_played() -> None:
    found = since({"a": [(11, 9.0), (12, 10.5), (13, 20.0)], "b": [(10, 5.0)]}, 12, "game")

    assert {pid: stat.value for pid, stat in found.items()} == {"a": "30.5 pts in 2 games"}


def test_a_nought_played_is_a_score_and_nothing_played_is_none() -> None:
    found = since({"a": [(12, 0.0)], "b": []}, 12, "gameweek")

    assert {pid: stat.value for pid, stat in found.items()} == {"a": "0.0 pts in 1 gameweek"}
