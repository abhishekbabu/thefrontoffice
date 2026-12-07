"""Tests for what a simulation takes and gives: `domain/models/matchup.py`."""

import pytest

from thefrontoffice.domain.models import CategoryMatchup, MatchupInput, Outcomes, ScoredCategory


def _player(floor: float = 0.0, remaining: float = 1.0) -> Outcomes:
    return Outcomes("p", "P", 10.0, (8.0, 12.0), floor=floor, remaining=remaining)


@pytest.mark.parametrize(
    ("player", "begun"),
    [(_player(), False), (_player(floor=4.0, remaining=0.5), True), (_player(remaining=0.0), True)],
    ids=["before kickoff", "under way", "over with nothing scored"],
)
def test_a_points_week_has_begun_once_any_game_in_it_has(player: Outcomes, begun: bool) -> None:
    assert MatchupInput(mine=(player,), theirs=(_player(),)).begun is begun


@pytest.mark.parametrize(("board", "begun"), [((0.0,), False), ((3.0,), True)], ids=["empty board", "a figure in"])
def test_a_category_week_has_begun_once_either_board_holds_a_figure(board: tuple[float, ...], begun: bool) -> None:
    week = CategoryMatchup(
        stats=("pts",),
        categories=(ScoredCategory(name="PTS", made="pts"),),
        mine=(),
        theirs=(),
        board_mine=(0.0,),
        board_theirs=board,
    )

    assert MatchupInput(mine=(), theirs=(), categories=week).begun is begun
