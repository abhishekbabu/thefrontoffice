"""Tests for the nights a daily lineup would start each player: `nba/lineup.py`."""

from datetime import date

from support.nba import make_player

from thefrontoffice.adapters.outbound.competitions.nba.lineup import (
    Week,
    best,
    by_night,
    chosen,
    needed_nights,
    nightly,
    open_nights,
    open_positions,
    placed,
    seated,
    slot_count,
    slots,
    started,
    starts,
    streamed,
)
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooPlayer

MON, TUE, WED, THU = (date(2026, 11, day) for day in (23, 24, 25, 26))


def _games(*nights: tuple[date, str, str]) -> list[ScheduledGame]:
    return [ScheduledGame(week=0, date=day.isoformat(), home=home, away=away) for day, home, away in nights]


def _player(name: str, position: str, team: str, slot: str = "BN", status: str = "") -> YahooPlayer:
    return make_player(name, position=position, team=team, key=name, selected_position=slot, status=status)


GAMES = _games((MON, "LAL", "BOS"), (MON, "DEN", "MIA"), (TUE, "DEN", "NYK"), (WED, "LAL", "NYK"))
"""Monday the Lakers, Celtics, Nuggets and Heat play; Tuesday the Nuggets and Knicks; Thursday nobody."""


def _week(*lineup: str) -> Week:
    return Week(games=GAMES, slots=lineup, today=MON, end=date(2026, 11, 29))


def test_the_settings_slots_expand_to_one_per_place_leaving_out_the_bench_and_injured_ones() -> None:
    assert slots({"PG": 1, "C": 2, "Util": 1, "BN": 3, "IL": 2, "IL+": 1}) == ("PG", "C", "C", "Util")


def test_players_are_seated_in_whatever_arrangement_starts_the_most() -> None:
    """A guard who can play forward moves over so a pure forward fits too."""
    flexible, forward = _player("Flex", "SG,SF", "LAL"), _player("Forward", "SF", "BOS")

    assert seated([flexible, forward], ("SF", "G")) == 2
    assert seated([flexible, forward], ("SF",)) == 1
    assert seated([_player("Center", "C", "LAL")], ("PG", "SG")) == 0


def test_a_pickup_counts_only_the_nights_his_position_finds_an_open_slot() -> None:
    """Monday the lone forward slot is taken; Tuesday it is free."""
    starter = _player("Starter", "SF", "LAL", "SF")
    pickup = _player("Pickup", "SF", "DEN")

    assert open_nights(pickup, [starter], _week("SF"), {}) == [TUE]
    assert open_nights(pickup, [starter], _week("SF", "Util"), {}) == [MON, TUE]
    assert open_nights(_player("Center", "C", "DEN"), [starter], _week("SF"), {}) == []


def test_a_hurt_player_holds_no_slot_until_he_is_back() -> None:
    hurt = _player("Hurt", "SF", "LAL", "SF", status="O")
    pickup = _player("Pickup", "SF", "LAL")

    assert open_nights(pickup, [hurt], _week("SF"), {"Hurt": WED}) == [MON]
    assert open_nights(pickup, [hurt], _week("SF"), {}) == [MON, WED]


def test_a_drop_costs_the_nights_nobody_else_could_take_his_slot() -> None:
    """Monday both play for one slot, so either could go; Wednesday only the Laker plays, Tuesday the Nugget."""
    lakers, nuggets = _player("Laker", "SF", "LAL", "SF"), _player("Nugget", "SF", "DEN", "BN")

    assert needed_nights(lakers, [lakers, nuggets], _week("SF"), {}) == [WED]
    assert needed_nights(nuggets, [lakers, nuggets], _week("SF"), {}) == [TUE]
    assert needed_nights(_player("Hurt", "SF", "LAL", "IL"), [lakers], _week("SF"), {}) == []


def test_a_roster_starts_each_night_as_many_as_its_slots_seat() -> None:
    """Monday three play for two slots; Tuesday one; Wednesday one: four games, the injured list's none."""
    roster = [
        _player("Laker", "SF", "LAL", "SF"),
        _player("Celtic", "SF", "BOS", "BN"),
        _player("Nugget", "C", "DEN", "C"),
        _player("Injured", "C", "MIA", "IL", status="O"),
    ]

    assert starts(roster, _week("SF", "C"), {}) == 4


def test_each_night_counts_who_can_play_as_many_as_the_slots_seat() -> None:
    """Monday three play for two slots; Tuesday the Nugget; Wednesday the Laker; the injured list and the Knick
    ruled out until Thursday never."""
    roster = [
        _player("Laker", "SF", "LAL", "SF"),
        _player("Celtic", "SF", "BOS", "BN"),
        _player("Nugget", "C", "DEN", "C"),
        _player("Injured", "C", "MIA", "IL", status="O"),
        _player("Knick", "C", "NYK", "BN", status="O"),
    ]

    assert nightly(roster, _week("SF", "C"), {"Knick": THU}) == {MON: 2, TUE: 1, WED: 1}
    assert sum(nightly(roster, _week("SF", "C"), {"Knick": THU}).values()) == starts(roster, _week("SF", "C"), {})


def test_a_night_opens_only_the_positions_a_slot_left_empty_takes() -> None:
    """Slots G and C, today Tuesday. Tuesday the Nugget centre fills C, so only a guard starts; Wednesday the Laker
    guard fills G, so only a centre; Monday has passed."""
    roster = [_player("Guard", "PG", "LAL"), _player("Centre", "C", "DEN")]
    week = Week(games=GAMES, slots=("G", "C"), today=TUE, end=date(2026, 11, 29))

    assert open_positions(roster, week, {}, ("PG", "SG", "C")) == {TUE: ["PG", "SG"], WED: ["C"]}


def test_a_util_slot_open_takes_every_position() -> None:
    assert open_positions([], _week("Util"), {}, ("PG", "C"))[MON] == ["PG", "C"]


def test_the_days_without_games_before_a_return_are_the_free_adds() -> None:
    assert _week("SF").quiet(date(2026, 11, 28)) == [THU, date(2026, 11, 27)]
    assert _week("SF").quiet(THU) == []


def test_a_sides_adds_left_could_stream_in_the_starts_its_open_slots_leave() -> None:
    """SF and Util with one Laker: a Knick fills Tuesday and Wednesday, then a Nugget Monday and Tuesday; a Celtic
    finds Monday full by then."""
    roster = [_player("Starter", "SF", "LAL", "SF")]
    wire = [_player("Knick", "SF", "NYK"), _player("Nugget", "SF", "DEN"), _player("Celtic", "SF", "BOS")]
    wire.append(_player("Hurt", "SF", "MIA", status="O"))
    week = _week("SF", "Util")

    assert [streamed(roster, wire, week, {}, adds) for adds in (0, 1, 2, 3)] == [0, 2, 4, 4]


def test_the_best_lineup_seats_as_many_as_placed_and_the_most_valuable_of_them() -> None:
    # One C slot and one Util: both centres start, worth 55, and the forward worth 20 sits.
    eligibilities = ["C", "C", "PF"]

    chosen = best(eligibilities, [30.0, 25.0, 20.0], ("C", "Util"))

    assert chosen == {0, 1}
    assert len(best(["PG", "C", "PF"], [1.0, 1.0, 1.0], ("C", "PF", "Util"))) == placed(
        ["PG", "C", "PF"], ("C", "PF", "Util")
    )


def test_the_best_lineup_moves_a_player_seated_already_to_take_one_more() -> None:
    # The guard worth most takes the G slot first; the point guard worth less still starts, as the guard moves to Util.
    chosen = best(["SG", "PG"], [10.0, 5.0], ("G", "Util"))

    assert chosen == {0, 1}


def test_a_tie_in_value_goes_to_the_player_listed_first() -> None:
    assert best(["C", "C"], [1.0, 1.0], ("C",)) == {0}


def test_the_lineup_starts_the_best_first_and_a_later_one_only_where_he_still_fits() -> None:
    """A centre offered after two centres sits with one C and a Util; a guard offered after them still starts."""
    first, second, third, guard = (
        _player("A", "C", "LAL"),
        _player("B", "C", "LAL"),
        _player("C", "C", "LAL"),
        _player("D", "PG", "LAL"),
    )
    assert chosen([first, second, third, guard], ("C", "Util", "PG")) == [first, second, guard]


def test_the_lineup_keeps_whoever_it_was_offered_first_on_a_tie_for_a_slot() -> None:
    first, second = _player("A", "SF", "LAL"), _player("B", "SF", "LAL")
    assert chosen([second, first], ("SF",)) == [second]


def test_each_night_lists_who_plays_it() -> None:
    a, b = _player("A", "C", "LAL"), _player("B", "PG", "BOS")
    assert by_night([a, b], {"A": [MON, TUE], "B": [MON]}) == {MON: [a, b], TUE: [a]}


def test_a_roster_starts_its_filled_slots_or_every_active_player_where_it_sets_none() -> None:
    set_today = [_player("A", "C", "LAL", slot="C"), _player("B", "PG", "LAL", slot="BN")]
    unset = [_player("A", "C", "LAL", slot=""), _player("B", "PG", "LAL", slot="")]
    hurt = [_player("C", "SF", "LAL", slot="IL")]
    assert slot_count([*set_today, *hurt]) == 1
    assert slot_count([*unset, *hurt]) == 2


# ── games started in a priced week (`started`) ─────────────────────────


def test_each_night_starts_the_best_who_play_up_to_the_slots() -> None:
    days = {"best": frozenset({MON, TUE}), "next": frozenset({MON, TUE}), "third": frozenset({MON, TUE, WED})}

    assert started(["best", "next", "third"], days, slots=2) == {"best": 2, "next": 2, "third": 1}


def test_without_slots_everybody_who_plays_starts() -> None:
    days = {"a": frozenset({MON, TUE}), "b": frozenset({MON, TUE})}

    assert started(["a", "b"], days, slots=0) == {"a": 2, "b": 2}


def test_a_lineup_set_for_the_week_plays_its_starters_every_game_and_nobody_else() -> None:
    """The best who play that week are set, a player with no games passed over for one who has them."""
    days = {"idle": frozenset(), "a": frozenset({MON, TUE, WED}), "b": frozenset({MON, TUE, WED, THU})}

    assert started(["idle", "a", "b"], days, slots=1, weekly=True) == {"a": 3}


CENTRES = {"c1": "C", "c2": "C", "c3": "C", "pg": "PG"}
"""Three centres and a point guard, best first in that order."""

NIGHTS = {key: frozenset({MON, TUE}) for key in CENTRES}


def test_a_third_centre_sits_where_the_slots_take_two_and_a_guard_starts_in_his_place() -> None:
    """One C and a Util take two centres; the third, however good, sits, and the PG slot goes to the guard."""
    lineup = ("C", "Util", "PG")

    by_count = started(list(CENTRES), NIGHTS, slots=3)
    seated = started(list(CENTRES), NIGHTS, slots=3, lineup=lineup, positions=CENTRES)

    assert by_count == {"c1": 2, "c2": 2, "c3": 2}
    assert seated == {"c1": 2, "c2": 2, "pg": 2}


def test_a_lineup_set_for_the_week_seats_its_starters_by_position_too() -> None:
    seated = started(list(CENTRES), NIGHTS, slots=3, weekly=True, lineup=("C", "Util", "PG"), positions=CENTRES)

    assert seated == {"c1": 2, "c2": 2, "pg": 2}
