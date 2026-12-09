"""Tests for the shared playoff bracket: `competitions/brackets.py`."""

from dataclasses import replace

from thefrontoffice.adapters.outbound.competitions.brackets import Spot, byes, lengths, round_at, round_name, spot
from thefrontoffice.adapters.outbound.platforms.sleeper.types import BracketFeed, BracketMatch, SleeperBracket


def test_a_bracket_takes_enough_rounds_for_its_teams_byes_filling_the_first() -> None:
    assert [len(lengths(teams)) for teams in (2, 4, 6, 8, 12)] == [1, 2, 3, 3, 4]


def test_the_top_seeds_skip_the_first_round_where_the_bracket_is_not_a_power_of_two() -> None:
    assert [byes(teams) for teams in (2, 4, 6, 7, 8, 10, 12)] == [0, 0, 2, 1, 0, 6, 4]


def test_no_bracket_without_two_teams_to_play_it() -> None:
    assert lengths(0) == lengths(1) == []


def test_rounds_last_two_weeks_each_or_only_in_the_final() -> None:
    assert lengths(6, two_week_rounds=True) == [2, 2, 2]
    assert lengths(6, two_week_final=True) == [1, 1, 2]


def test_rounds_are_named_back_from_the_final() -> None:
    rounds = lengths(12)

    assert [round_name(rounds, 15, week) for week in range(15, 19)] == [
        "Round 1",
        "Quarterfinals",
        "Semifinals",
        "Final",
    ]


def test_a_two_week_round_says_which_week_of_it() -> None:
    assert [round_name([1, 2], 20, week) for week in (20, 21, 22)] == [
        "Semifinals",
        "Final, week 1 of 2",
        "Final, week 2 of 2",
    ]


def test_weeks_outside_the_bracket_have_no_round() -> None:
    assert (round_name([1, 1], 19, 18), round_name([1, 1], 19, 21)) == ("", "")


def test_a_week_falls_in_a_round_and_one_of_its_weeks() -> None:
    rounds = lengths(6, two_week_final=True)

    assert [round_at(rounds, 14, week) for week in range(13, 19)] == [None, (1, 1), (2, 1), (3, 1), (3, 2), None]


# ── who plays whom: six teams from week 14, two with byes, and an eight-team consolation ──────


def _won(m: int) -> BracketFeed:
    return BracketFeed(won=True, match=m)


def _lost(m: int) -> BracketFeed:
    return BracketFeed(won=False, match=m)


SIX = SleeperBracket(
    winners=[
        BracketMatch(match=1, round=1, first=7, second=13),
        BracketMatch(match=2, round=1, first=12, second=1),
        BracketMatch(match=3, round=2, first=11, second_from=_won(1)),
        BracketMatch(match=4, round=2, first=5, second_from=_won(2)),
        BracketMatch(match=5, round=2, first_from=_lost(1), second_from=_lost(2), place=5),
        BracketMatch(match=6, round=3, first_from=_won(3), second_from=_won(4), place=1),
        BracketMatch(match=7, round=3, first_from=_lost(3), second_from=_lost(4), place=3),
    ],
    losers=[BracketMatch(match=1, round=1, first=2, second=3)],
)
"""The bracket Sleeper draws for six of fourteen: the top two seeds sit out the quarterfinals."""


def _decided(bracket: SleeperBracket, match: int, winner: int, loser: int) -> SleeperBracket:
    return replace(
        bracket,
        winners=[replace(m, winner=winner, loser=loser) if m.match == match else m for m in bracket.winners],
    )


def test_a_quarterfinal_pairs_its_two_seeded_sides() -> None:
    assert spot(SIX, 7, 1) == Spot("playing", 1, opponent=13)
    assert spot(SIX, 13, 1).opponent == 7


def test_a_top_seed_has_a_bye_through_the_first_round() -> None:
    assert spot(SIX, 11, 1).standing == "bye"


def test_a_bye_team_waits_on_the_quarterfinal_that_feeds_it() -> None:
    found = spot(SIX, 11, 2)

    assert (found.standing, found.candidates, found.feed_won) == ("awaiting", (7, 13), True)
    assert found.opponent is None


def test_a_side_settles_once_its_feeding_match_is_played() -> None:
    played = _decided(SIX, 1, winner=7, loser=13)

    assert spot(played, 11, 2).opponent == 7
    assert spot(played, 7, 2) == Spot("playing", 3, opponent=11)
    # The loser drops to the fifth-place game, against whoever loses the other quarterfinal.
    assert (spot(played, 13, 2).standing, spot(played, 13, 2).place) == ("awaiting", 5)


def test_a_team_whose_own_match_is_unplayed_is_pending_in_the_next_round() -> None:
    assert spot(SIX, 7, 2).standing == "pending"
    assert spot(SIX, 7, 3).standing == "pending"


def test_a_team_in_the_consolation_bracket_plays_there() -> None:
    found = spot(SIX, 2, 1)

    assert (found.standing, found.opponent, found.consolation) == ("playing", 3, True)
    assert found.match is not None and found.match != spot(SIX, 7, 1).match


def test_a_team_in_no_match_is_out() -> None:
    assert spot(SIX, 9, 1).standing == "out"
    # Beaten in the fifth-place game, a team has nothing left in the final round.
    settled = _decided(_decided(_decided(SIX, 1, 7, 13), 2, 12, 1), 5, 13, 1)
    assert spot(settled, 1, 3).standing == "out"
