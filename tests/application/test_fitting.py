"""Tests for ranking the wire by your needs: `application/fitting.py`."""

from thefrontoffice.application.fitting import ranked
from thefrontoffice.domain.models import POSITION_COLUMN, PlayerCard, TeamNeeds


def _card(pid: str, position: str = "", **values: float) -> PlayerCard:
    return PlayerCard(player_id=pid, columns={"Player": pid, POSITION_COLUMN: position}, values=values)


def _needs(*weak: str, points: bool = False, fewer: tuple[str, ...] = ()) -> TeamNeeds:
    return TeamNeeds(
        team_id="1",
        team="Me",
        is_mine=True,
        format="points" if points else "categories",
        weak=list(weak),
        fewer_wins=list(fewer),
    )


def _ids(cards: list[PlayerCard]) -> list[str]:
    return [c.player_id for c in cards]


POOL = [
    _card("scorer", AST=1.0, ST=0.5, TO=3.0),
    _card("passer", AST=8.0, ST=0.6, TO=3.5),
    _card("thief", AST=2.0, ST=2.0, TO=1.0),
]


def test_the_rest_are_ranked_by_what_they_give_of_the_categories_you_are_short_of() -> None:
    assert _ids(ranked(POOL, _needs("AST"), [])) == ["passer", "thief", "scorer"]


def test_a_category_won_by_less_is_helped_by_the_player_who_puts_up_least() -> None:
    found = ranked(POOL, _needs("TO", fewer=("TO",)), [])

    assert _ids(found)[0] == "thief"
    assert found[0].helps == ["TO"]


def test_each_player_says_which_of_your_needs_he_helps_most_first() -> None:
    by_id = {c.player_id: c for c in ranked(POOL, _needs("AST", "ST"), [])}

    assert by_id["thief"].helps == ["ST"]
    assert by_id["passer"].helps == ["AST"]
    assert by_id["scorer"].helps == []


def test_the_to_do_lists_adds_lead_in_its_order_whatever_their_fit() -> None:
    assert _ids(ranked(POOL, _needs("AST"), ["scorer", "thief"])) == ["scorer", "thief", "passer"]


def test_without_needs_the_rest_keep_the_competitions_order() -> None:
    assert _ids(ranked(POOL, None, ["thief"])) == ["thief", "scorer", "passer"]


def test_a_points_league_ranks_first_whoever_plays_a_position_you_are_short_at() -> None:
    pool = [_card("big", "C"), _card("guard", "PG,SG"), _card("wing", "SF")]
    found = ranked(pool, _needs("SG", "SF", points=True), [])

    assert _ids(found) == ["guard", "wing", "big"]
    assert found[0].helps == ["SG"]


def test_a_category_nobody_in_the_pool_differs_in_ranks_nobody() -> None:
    flat = [_card("a", AST=2.0), _card("b", AST=2.0)]

    assert _ids(ranked(flat, _needs("AST", "BLK"), [])) == ["a", "b"]


def test_a_category_the_competition_reads_ranks_by_its_standing_not_the_raw_figure() -> None:
    """A .688 on 3 shots has the higher FG%, and the lower standing: the standing decides."""
    pool = [
        _card("big", **{"FG%": 0.688}).model_copy(update={"standing": {"FG%": 0.2}}),
        _card("guard", **{"FG%": 0.520}).model_copy(update={"standing": {"FG%": 1.1}}),
        _card("unread", **{"FG%": 0.900}),
    ]
    found = ranked(pool, _needs("FG%"), [])

    assert _ids(found) == ["guard", "big", "unread"]
    assert found[0].helps == ["FG%"]
    assert found[2].helps == []
