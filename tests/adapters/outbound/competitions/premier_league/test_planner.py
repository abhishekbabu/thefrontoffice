"""What the FPL provider hands the planner: the horizon's gameweeks, the to-do's transfers by gameweek, the free
transfers and the chips left — and the plan the search makes of them."""

from support.fpl import ENTRY_ID, LEAGUE_ID, FakeFPL, provider
from support.stores import FakeProjectionLog, FakeUntouchable

from thefrontoffice.adapters.outbound.competitions.premier_league.fpl import FPLProvider
from thefrontoffice.adapters.outbound.platforms.fpl.types import Chip, ChipPlay, Fixture
from thefrontoffice.application.planning import plan_moves

DOUBLE_GW7 = [
    Fixture(event=7, home="ARS", away="LIV", home_difficulty=2, away_difficulty=4),
    Fixture(event=7, home="TOT", away="ARS", home_difficulty=2, away_difficulty=3),
    Fixture(event=7, home="MCI", away="CHE", home_difficulty=2, away_difficulty=3),
]
"""Gameweek 7 with Arsenal, most of the squad, playing twice."""


def test_the_periods_are_the_valuations_horizon_from_the_next_deadline() -> None:
    inputs = provider().plan_inputs(LEAGUE_ID)

    assert [p.label for p in inputs.periods] == ["GW5", "GW6", "GW7", "GW8"]
    assert all(p.base > 0 for p in inputs.periods)


def test_a_double_gameweek_raises_that_periods_base() -> None:
    periods = provider(fixtures_by_week={7: DOUBLE_GW7}).plan_inputs(LEAGUE_ID).periods

    assert periods[2].base > periods[1].base


def test_the_moves_on_offer_are_the_to_dos_transfers_by_what_the_eleven_gains_each_gameweek() -> None:
    """P100 (DEF, £5.5m) for P7, the weakest defender; P103 is injured and P102 is £20.0m, past a £3.0m bank."""
    inputs = provider().plan_inputs(LEAGUE_ID)

    [move] = inputs.candidates
    assert (move.add_id, move.drop_id, move.cost, move.joins, move.leaves) == ("100", "7", 5, "LIV", "ARS")
    assert len(move.gains) == 4
    assert all(gain > 0 for gain in move.gains)


def test_an_untouchable_is_never_offered_for_sale() -> None:
    planned = FPLProvider(
        ENTRY_ID, client=FakeFPL(), untouchable=FakeUntouchable("7"), pregame=FakeProjectionLog()
    ).plan_inputs(LEAGUE_ID)

    assert all(move.drop_id != "7" for move in planned.candidates)


def test_the_allowance_is_the_free_transfers_banked_renewing_by_one_up_to_five_and_the_bank() -> None:
    inputs = provider().plan_inputs(LEAGUE_ID)

    assert (inputs.allowance.amount, inputs.allowance.hit) == (4, 4)
    assert (inputs.renewal.per_period, inputs.renewal.cap, inputs.renewal.rolls) == (1, 5, True)
    assert (inputs.funds, inputs.funds_label) == (30, "£3.0m")
    assert inputs.room["MCI"] == 1


def test_each_chip_left_is_offered_with_the_gameweeks_it_has_past_the_horizon() -> None:
    boosts = {b.name: b for b in provider().plan_inputs(LEAGUE_ID).boosts}

    assert set(boosts) == {"Wildcard", "Free Hit", "Bench Boost", "Triple Captain"}
    bench = boosts["Bench Boost"]
    assert (bench.periods, bench.later) == ([5, 6, 7, 8], 11)
    assert boosts["Wildcard"].frees_moves and not boosts["Wildcard"].rebuilds
    assert boosts["Free Hit"].rebuilds


def test_a_chip_expiring_inside_the_horizon_is_played_whatever_the_week() -> None:
    chips = [Chip(name="bboost", start_event=1, stop_event=6)]
    planned = provider(chips=chips).plan_inputs(LEAGUE_ID)

    [bench] = planned.boosts
    assert (bench.periods, bench.later) == ([5, 6], 0)
    assert "Bench Boost" in [s.boost for s in plan_moves(planned).best.steps]


def test_a_chip_issued_in_both_halves_is_two_each_inside_its_own_window() -> None:
    chips = [Chip(name="bboost", start_event=1, stop_event=6), Chip(name="bboost", start_event=7, stop_event=38)]
    planned = provider(chips=chips, fixtures_by_week={7: DOUBLE_GW7}).plan_inputs(LEAGUE_ID)

    assert [(b.name, b.periods, b.later) for b in planned.boosts] == [
        ("Bench Boost", [5, 6], 0),
        ("Bench Boost", [7, 8], 30),
    ]
    played = [s.label for s in plan_moves(planned).best.steps if s.boost == "Bench Boost"]
    assert len(played) == 2
    assert played[0] in {"GW5", "GW6"}


def test_the_bench_boost_is_valued_on_the_squad_its_transfers_leave() -> None:
    """P100 for P7 starts P100, which leaves a stronger bench behind the eleven than the squad as it stands has."""
    planned = provider().plan_inputs(LEAGUE_ID)
    bench = next(b for b in planned.boosts if b.name == "Bench Boost")
    [move] = planned.candidates
    assert planned.lineups is not None

    after = planned.lineups.expected(0, {move.move_id}, bench.id) - planned.lineups.expected(0, {move.move_id}, "")

    assert after > bench.gains[0]


def test_the_free_hit_fields_its_own_fifteen_whatever_the_transfers_made() -> None:
    """The fake squad holds thirteen Arsenal players, past any legal fifteen, so its Free Hit fields the squad."""
    planned = provider().plan_inputs(LEAGUE_ID)
    free_hit = next(b for b in planned.boosts if b.name == "Free Hit")
    assert planned.lineups is not None

    fifteen = planned.lineups.expected(0, set(), free_hit.id)

    assert fifteen == planned.periods[0].base + free_hit.gains[0]
    assert planned.lineups.expected(0, {m.move_id for m in planned.candidates}, free_hit.id) == fifteen


def test_with_flat_fixtures_no_chip_is_spent_and_the_transfer_is_made_now() -> None:
    plan = plan_moves(provider().plan_inputs(LEAGUE_ID))

    assert [s.boost for s in plan.best.steps] == ["", "", "", ""]
    assert [m.add_id for m in plan.best.steps[0].moves] == ["100"]
    assert plan.span == "GW5–8"


def test_a_double_gameweek_is_where_a_chip_is_played() -> None:
    plan = plan_moves(provider(fixtures_by_week={7: DOUBLE_GW7}).plan_inputs(LEAGUE_ID))

    played = {s.label: s.boost for s in plan.best.steps if s.boost}
    assert list(played) == ["GW7"]


def test_a_chip_already_played_on_the_next_deadline_is_the_first_gameweeks_and_not_offered() -> None:
    planned = provider(chips_played=[ChipPlay(name="wildcard", event=5)]).plan_inputs(LEAGUE_ID)

    assert planned.allowance.chip == "Wildcard"
    assert "Wildcard" not in {b.name for b in planned.boosts}
    assert plan_moves(planned).best.steps[0].boost == "Wildcard"


def test_once_the_season_is_over_there_is_nothing_to_plan() -> None:
    planned = provider(finished=38).plan_inputs(LEAGUE_ID)

    assert (planned.periods, planned.candidates) == ([], [])
    assert planned.budget
