"""Tests for what each team needs, as every competition reads it: `competitions/needs.py`."""

from datetime import date, timedelta

import pytest

from thefrontoffice.adapters.outbound.competitions.needs import (
    NAMED,
    RETURNING,
    Returning,
    by_position,
    crunch,
    needs,
    spare,
    standing,
    weak,
)

FIGURES = {
    "a": {"PTS": 120.0, "FT%": 0.70, "TO": 18.0},
    "b": {"PTS": 100.0, "FT%": 0.80, "TO": 14.0},
    "c": {"PTS": 100.0, "FT%": 0.80, "TO": 14.0},
    "d": {"PTS": 80.0, "FT%": 0.82, "TO": 14.0},
}

TODAY = date(2026, 12, 4)


def test_a_team_stands_in_each_margin_by_its_distance_from_the_league_in_the_leagues_spread() -> None:
    stands = standing(FIGURES)

    assert stands["a"]["PTS"] == pytest.approx(1.414, abs=0.01)
    assert stands["d"]["PTS"] == pytest.approx(-1.414, abs=0.01)
    assert stands["b"]["PTS"] == 0.0


def test_a_margin_won_by_less_reads_the_other_way() -> None:
    assert standing(FIGURES, fewer_wins={"TO"})["a"]["TO"] < 0
    assert standing(FIGURES)["a"]["TO"] > 0


def test_a_margin_too_few_teams_carry_or_nobody_differs_in_is_left_out() -> None:
    few = {team: {"BLK": 5.0} for team in "abc"}
    alike = {team: {"BLK": 5.0} for team in "abcd"}

    assert standing(few) == {team: {} for team in "abc"}
    assert standing(alike) == {team: {} for team in "abcd"}


def test_a_team_needs_what_it_is_furthest_under_and_spares_what_it_is_furthest_over() -> None:
    stands = standing(FIGURES, fewer_wins={"TO"})["a"]

    assert set(weak(stands)) == {"FT%", "TO"}
    assert spare(stands) == ["PTS"]


def test_no_more_than_a_few_needs_are_named() -> None:
    stands = {f"C{n}": -1.0 - n for n in range(6)}

    assert weak(stands) == [f"C{n}" for n in range(5, 5 - NAMED, -1)]


def _back(name: str, days: int | None) -> Returning:
    return Returning(name.lower(), name, TODAY + timedelta(days=days) if days is not None else None)


def test_a_return_with_an_open_spot_for_it_is_no_crunch() -> None:
    assert crunch([_back("Kawhi", 2)], room=1, today=TODAY) == []


def test_returns_past_the_room_are_the_crunch_soonest_kept_last_named() -> None:
    returning = [_back("Late", 6), _back("Soon", 1), _back("Far", 30), _back("Unknown", None)]

    found = crunch(returning, room=1, today=TODAY)

    assert [p.name for p in found] == ["Late"]
    assert found[0].detail.startswith("back ~")


def test_a_return_beyond_the_week_is_not_yet_a_crunch() -> None:
    far = RETURNING.days + 1

    assert crunch([_back("Far", far)], room=0, today=TODAY) == []


def test_needs_carry_the_team_and_its_format() -> None:
    found = needs("a", "A", standing(FIGURES)["a"], format="categories", is_mine=True)

    assert (found.team_id, found.format, found.is_mine, found.crunch) == ("a", "categories", True, [])
    assert found.fewer_wins == []


def test_needs_say_which_margins_are_won_by_less() -> None:
    found = needs("a", "A", {}, format="categories", fewer_wins={"TO"})

    assert found.fewer_wins == ["TO"]


def test_a_points_teams_figure_at_a_position_is_its_players_there_a_player_at_several_split_across_them() -> None:
    held = by_position([(["PG", "SG"], 40.0), (["C"], 30.0), (["SG"], 10.0), ([], 99.0)])

    assert held == {"PG": 20.0, "SG": 30.0, "C": 30.0}
