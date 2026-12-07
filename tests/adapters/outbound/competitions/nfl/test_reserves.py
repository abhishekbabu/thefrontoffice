"""Tests for who could start a week played: `nfl/reserves.py`."""

from support.stores import FakeReserveLog

from thefrontoffice.adapters.outbound.competitions.nfl.reserves import could_start, record
from thefrontoffice.adapters.outbound.platforms.sleeper.types import PlayerMeta, SleeperRoster

PLAYERS = {
    "bench": PlayerMeta(player_id="bench", name="Bench", position="RB", team="BUF"),
    "hurt": PlayerMeta(player_id="hurt", name="Hurt", position="RB", team="MIA"),
}


def roster(reserve: tuple[str, ...] = (), injured: tuple[str, ...] = ()) -> SleeperRoster:
    """Yours, holding both players: `reserve` in a reserve or taxi slot, `injured` the injured-reserve ones."""
    return SleeperRoster(
        roster_id=1,
        owner_id="me",
        player_ids=["bench", "hurt"],
        starter_ids=[],
        reserve_ids=list(reserve),
        ir_ids=list(injured),
    )


def test_each_players_slot_is_kept_as_read_before_his_club_kicks_off() -> None:
    log = FakeReserveLog()

    record(log, "L1", 5, roster(("hurt",), ("hurt",)), PLAYERS, started=set())

    assert log.week("L1", 5) == {"bench": False, "hurt": True}


def test_a_player_already_locked_keeps_the_slot_read_before_his_kickoff() -> None:
    log = FakeReserveLog({("L1", 5): {"bench": False, "hurt": False}})

    # Moved to injured reserve after his club (MIA) kicked off: the week locked him in the lineup's pool.
    record(log, "L1", 5, roster(("hurt",), ("hurt",)), PLAYERS, started={"MIA"})

    assert log.week("L1", 5) == {"bench": False, "hurt": False}


def test_a_player_first_read_after_his_kickoff_has_no_slot_kept() -> None:
    log = FakeReserveLog()

    record(log, "L1", 5, roster(), PLAYERS, started={"MIA"})

    assert log.week("L1", 5) == {"bench": False}


def test_a_kept_slot_is_fact_for_that_week() -> None:
    found = could_start({"bench": 9.0, "hurt": 12.0}, set(), {"hurt": True, "bench": False}, roster())

    assert (found.active, found.doubted) == ({"bench"}, set())


def test_a_player_who_scored_and_holds_no_slot_now_could_start() -> None:
    found = could_start({"bench": 9.0}, set(), None, roster())

    assert (found.active, found.doubted) == ({"bench"}, set())


def test_a_player_started_that_week_could_start_whatever_his_slot_now() -> None:
    found = could_start({"hurt": 0.0}, {"hurt"}, {"hurt": True}, roster(("hurt",), ("hurt",)))

    assert found.active == {"hurt"}


def test_on_injured_reserve_now_he_is_inferred_active_the_weeks_he_scored_and_reserved_those_he_did_not() -> None:
    ir = roster(("hurt",), ("hurt",))

    scored = could_start({"hurt": 12.0}, set(), None, ir)
    blank = could_start({"hurt": 0.0}, set(), None, ir)

    assert (scored.active, scored.assumed, scored.doubted) == (set(), {"hurt"}, {"hurt"})
    assert (blank.assumed, blank.doubted) == (set(), {"hurt"})


def test_on_the_taxi_squad_now_he_is_inferred_on_it_then() -> None:
    found = could_start({"hurt": 12.0}, set(), None, roster(("hurt",)))

    assert (found.assumed, found.doubted) == (set(), {"hurt"})


def test_a_player_who_scored_nothing_and_holds_no_slot_is_inferred_on_the_bench() -> None:
    found = could_start({"bench": 0.0}, set(), None, roster())

    assert (found.active, found.assumed, found.doubted) == (set(), {"bench"}, {"bench"})
