"""Tests for which untouchables bind and how a prompt names them: `competitions/untouchables.py`."""

from thefrontoffice.adapters.outbound.competitions.untouchables import binding, given, note


def test_nobody_untouchable_adds_nothing_to_a_prompt() -> None:
    assert note(frozenset()) == []


def test_every_untouchable_is_named_once_in_one_line() -> None:
    [line] = note(frozenset({"Kaelon Black", "Jordyn Tyson"}))

    assert "Kaelon Black" in line and "Jordyn Tyson" in line
    assert "\n" not in line


def test_a_trade_giving_no_untouchable_adds_nothing_and_one_giving_some_names_each() -> None:
    assert given(frozenset()) == []
    [line] = given(frozenset({"Coby White"}))
    assert "Coby White" in line


MARKS = frozenset({"black", "tyson"})


def test_every_mark_binds_through_the_regular_season() -> None:
    assert binding(MARKS, playoffs=False, keeps=False) == MARKS


def test_no_mark_binds_in_the_playoffs_of_a_league_that_keeps_nobody() -> None:
    assert binding(MARKS, playoffs=True, keeps=False) == frozenset()


def test_a_keeper_league_keeps_every_mark_in_the_playoffs() -> None:
    """Next season is still played with whom he keeps: the mark is about that too."""
    assert binding(MARKS, playoffs=True, keeps=True) == MARKS
