"""Tests for the players the manager will not let go: `application/untouchables.py`."""

import pytest
from pydantic import ValidationError
from support.stores import FakePlayerListStore, FakeUntouchable

from thefrontoffice.application.untouchables import BindingMarks, UntouchableMarks
from thefrontoffice.domain.errors import PlatformError
from thefrontoffice.domain.models import UntouchableMark, Untouchables


def _marks(store: FakePlayerListStore | None = None, key: str = "nfl-sleeper") -> UntouchableMarks:
    return UntouchableMarks(store or FakePlayerListStore(), key)


def test_a_league_with_nobody_marked_has_no_untouchables() -> None:
    marks = _marks()

    assert marks.of("L1") == frozenset()
    assert marks.listed("L1") == Untouchables()


def test_a_marked_player_is_untouchable_in_his_league_alone() -> None:
    marks = _marks()

    answered = marks.mark("L1", UntouchableMark(player_id="4881", untouchable=True))

    assert answered.player_ids == ["4881"]
    assert marks.of("L1") == {"4881"}
    assert marks.of("L2") == frozenset()


def test_marks_are_kept_per_competition() -> None:
    """The same league id on another platform is another league."""
    store = FakePlayerListStore()
    _marks(store, "nfl-sleeper").mark("L1", UntouchableMark(player_id="4881", untouchable=True))

    assert _marks(store, "nba-yahoo").of("L1") == frozenset()


def test_marking_twice_keeps_him_once_and_clearing_leaves_the_rest_in_order() -> None:
    marks = _marks()
    for pid in ("a", "b", "a", "c"):
        marks.mark("L1", UntouchableMark(player_id=pid, untouchable=True))

    assert marks.listed("L1").player_ids == ["b", "a", "c"]
    assert marks.mark("L1", UntouchableMark(player_id="a", untouchable=False)).player_ids == ["b", "c"]


def test_clearing_a_player_never_marked_changes_nothing() -> None:
    marks = _marks()
    marks.mark("L1", UntouchableMark(player_id="a", untouchable=True))

    assert marks.mark("L1", UntouchableMark(player_id="z", untouchable=False)).player_ids == ["a"]


def test_a_mark_has_to_name_a_player() -> None:
    with pytest.raises(ValidationError):
        UntouchableMark(player_id="", untouchable=True)


# ── one squad, every league ─────────────────────────────────────────────


def _squad(store: FakePlayerListStore) -> UntouchableMarks:
    return UntouchableMarks(store, "premier-league-fpl", squad=lambda _: "42")


def test_a_mark_on_a_squad_holds_in_every_league_it_plays() -> None:
    store = FakePlayerListStore()
    _squad(store).mark("L1", UntouchableMark(player_id="7", untouchable=True))

    assert _squad(store).of("L2") == {"7"}
    assert _squad(store).mark("L3", UntouchableMark(player_id="7", untouchable=False)).player_ids == []
    assert _squad(store).of("L1") == frozenset()


def test_marks_kept_per_league_read_with_the_squads_and_move_onto_it_on_the_next_mark() -> None:
    store = FakePlayerListStore()
    _marks(store, "premier-league-fpl").mark("L1", UntouchableMark(player_id="7", untouchable=True))
    _marks(store, "premier-league-fpl").mark("L2", UntouchableMark(player_id="9", untouchable=True))
    _squad(store).mark("L3", UntouchableMark(player_id="3", untouchable=True))

    assert _squad(store).listed("L1").player_ids == ["3", "7"]
    assert _squad(store).of("L2") == {"3", "9"}
    _squad(store).mark("L1", UntouchableMark(player_id="5", untouchable=True))
    assert _squad(store).of("L2") == {"3", "7", "5", "9"}
    # Moved, not copied: clearing one on the squad does not bring the league's copy back.
    _squad(store).mark("L2", UntouchableMark(player_id="7", untouchable=False))
    assert _squad(store).of("L1") == {"3", "5", "9"}


def test_reading_marks_writes_nothing() -> None:
    store = FakePlayerListStore()
    _marks(store, "premier-league-fpl").mark("L1", UntouchableMark(player_id="7", untouchable=True))
    _marks(store).mark("L1", UntouchableMark(player_id="a", untouchable=True))
    writes = store.writes

    _squad(store).listed("L1", lambda: ["8"])
    _squad(store).of("L1")
    _marks(store).listed("L1", lambda: ["b"])

    assert store.writes == writes


# ── players who have left ───────────────────────────────────────────────


def test_a_mark_on_a_player_no_longer_held_is_hidden_from_the_list_and_kept() -> None:
    """A roster read short loses no mark: he shows again once it reads him, and every chooser still reads it."""
    marks = _marks()
    for pid in ("a", "b"):
        marks.mark("L1", UntouchableMark(player_id=pid, untouchable=True))

    assert marks.listed("L1", lambda: ["b", "c"]).player_ids == ["b"]
    assert marks.of("L1") == {"a", "b"}
    assert marks.listed("L1", lambda: ["a", "b"]).player_ids == ["a", "b"]


def test_a_roster_that_fails_or_reads_empty_drops_nothing() -> None:
    marks = _marks()
    marks.mark("L1", UntouchableMark(player_id="a", untouchable=True))

    def down() -> list[str]:
        raise PlatformError("down")

    assert marks.listed("L1", down).player_ids == ["a"]
    assert marks.listed("L1", list).player_ids == ["a"]


def test_with_nobody_marked_the_roster_is_not_read() -> None:
    def unread() -> list[str]:
        raise AssertionError("read")

    assert _marks().listed("L1", unread).player_ids == []


class _Playoffs:
    """A provider whose marks bind in no league this week, and each league it was asked about."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def binding(self, league_id: str, marks: frozenset[str]) -> frozenset[str]:
        self.asked.append(league_id)
        return frozenset()


def test_every_mark_binds_where_the_provider_says_nothing_about_them() -> None:
    assert BindingMarks(FakeUntouchable("black"), object()).of("L1") == {"black"}


def test_the_marks_bind_as_the_provider_says_while_they_stay_kept() -> None:
    marks = FakeUntouchable("black")

    assert BindingMarks(marks, _Playoffs()).of("L1") == frozenset()
    assert marks.of("L1") == {"black"}


def test_a_league_with_nobody_marked_asks_the_provider_nothing() -> None:
    provider = _Playoffs()

    assert BindingMarks(FakeUntouchable(), provider).of("L1") == frozenset()
    assert provider.asked == []
