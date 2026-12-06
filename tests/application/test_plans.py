"""Tests for moves planned for a later day: `application/plans.py`."""

from collections.abc import Sequence
from datetime import UTC, date, datetime

import pytest
from support.stores import FakePlanStore, FakeUntouchable
from support.wiring import FakeCompetition

from thefrontoffice.application.plans import RosterPlans, plan_scope
from thefrontoffice.domain.errors import InvalidRequestError, NotFoundError, PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import LoggedMove, PlannedMove, PlannedMoveDraft, PlayerCard, PlayerDetail

TODAY = date(2026, 12, 4)
TOMORROW = date(2026, 12, 5)
SEEN = datetime(2026, 12, 1, tzinfo=UTC)

DROP_REAVES = PlannedMoveDraft(
    day=date(2026, 12, 12), drop_id="reaves", drop_name="Austin Reaves", returning="Dennis Schröder"
)


def _plans(*untouchable: str, store: FakePlanStore | None = None) -> RosterPlans:
    return RosterPlans(store or FakePlanStore(), "nba-yahoo", FakeUntouchable(*untouchable), today=lambda: TODAY)


def test_a_planned_move_is_kept_per_league_and_listed_soonest_first() -> None:
    plans = _plans()
    plans.plan("L1", DROP_REAVES)
    sooner = DROP_REAVES.model_copy(update={"day": date(2026, 12, 6), "drop_id": "gobert", "drop_name": "Rudy Gobert"})

    listed = plans.plan("L1", sooner)

    assert [m.drop_id for m in listed.moves] == ["gobert", "reaves"]
    assert plans.listed("L2").moves == []


def test_a_drop_of_an_untouchable_or_a_day_gone_by_is_refused() -> None:
    with pytest.raises(InvalidRequestError, match="untouchable"):
        _plans("reaves").plan("L1", DROP_REAVES)
    with pytest.raises(InvalidRequestError, match="today or later"):
        _plans().plan("L1", DROP_REAVES.model_copy(update={"day": date(2026, 12, 1)}))


def test_a_move_that_moves_nobody_is_no_plan() -> None:
    with pytest.raises(ValueError, match="drops or adds"):
        PlannedMoveDraft(day=TODAY)


def test_an_edited_move_keeps_its_id_and_is_checked_as_a_new_one() -> None:
    plans = _plans("gobert")
    [move] = plans.plan("L1", DROP_REAVES).moves
    later = DROP_REAVES.model_copy(update={"day": date(2026, 12, 20), "add_id": "reed", "add_name": "Paul Reed"})

    [edited] = plans.edit("L1", move.move_id, later).moves

    assert (edited.move_id, edited.day, edited.add_id) == (move.move_id, date(2026, 12, 20), "reed")
    with pytest.raises(InvalidRequestError, match="untouchable"):
        plans.edit("L1", move.move_id, later.model_copy(update={"drop_id": "gobert"}))
    with pytest.raises(NotFoundError):
        plans.edit("L1", "nope", later)


def test_a_removed_move_is_gone_and_an_unknown_one_is_not_found() -> None:
    plans = _plans()
    [move] = plans.plan("L1", DROP_REAVES).moves

    assert plans.remove("L1", move.move_id).moves == []
    with pytest.raises(NotFoundError):
        plans.remove("L1", move.move_id)


def test_a_move_reaches_the_to_do_list_the_day_before_its_day_and_stays_on_it() -> None:
    store = FakePlanStore()
    store.save(
        plan_scope("nba-yahoo", "L1"),
        [
            PlannedMove(move_id="a", **DROP_REAVES.model_dump()),
            PlannedMove(move_id="b", day=date(2026, 12, 5), add_id="reed", add_name="Paul Reed", drop_id="gobert"),
            PlannedMove(move_id="c", day=date(2026, 12, 1), drop_id="old"),
        ],
    )

    due = _plans(store=store).due("L1")

    assert [(a.key, a.title, a.player_id, a.drop) for a in due] == [
        ("plan:c", "Drop old", "old", ""),
        ("plan:b", "Add Paul Reed, drop gobert", "reed", "gobert"),
    ]
    assert due[1].when == "Sat 5 Dec"


def test_a_due_move_dropping_a_player_marked_untouchable_since_is_held_back() -> None:
    store = FakePlanStore()
    store.save(plan_scope("nba-yahoo", "L1"), [PlannedMove(move_id="a", day=TODAY, drop_id="reaves")])

    assert _plans("reaves", store=store).due("L1") == []


def test_a_move_says_whose_return_it_waits_on() -> None:
    store = FakePlanStore()
    store.save(plan_scope("nba-yahoo", "L1"), [PlannedMove(move_id="a", **DROP_REAVES.model_dump())])

    [due] = RosterPlans(store, "nba-yahoo", FakeUntouchable(), today=lambda: date(2026, 12, 12)).due("L1")

    assert "Dennis Schröder" in due.reason


def test_a_move_is_filed_as_the_competitions_own_kind() -> None:
    store = FakePlanStore()
    store.save(plan_scope("premier-league-fpl", "L1"), [PlannedMove(move_id="a", day=TODAY, add_id="saka")])
    plans = RosterPlans(store, "premier-league-fpl", FakeUntouchable(), move="transfer", today=lambda: TODAY)

    [due] = plans.due("L1")

    assert (due.kind, plans.listed("L1").move) == ("transfer", "transfer")
    assert _plans().listed("L1").move == "waiver"


class _Rosters(FakeCompetition):
    """Your roster by id, and each other player's drawer by id; a drawer not given will not load."""

    def __init__(self, *yours: str, broken: bool = False, **drawers: PlayerDetail) -> None:
        self.yours = yours
        self.broken = broken
        self.drawers = drawers
        self.read: list[str] = []

    def roster(self, league_id: str) -> list[PlayerCard]:
        if self.broken:
            raise TeamNotFoundError("mine")
        return [PlayerCard(player_id=pid, name=pid, position="G", team="LAL", columns={}) for pid in self.yours]

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        self.read.append(player_id)
        if player_id not in self.drawers:
            raise PlayerNotFoundError([player_id])
        return self.drawers[player_id]


def _held(pid: str, owner: str, *, available: bool = False) -> PlayerDetail:
    return PlayerDetail(player_id=pid, name=pid.title(), position="C", team="PHI", owner=owner, available=available)


def _voiding(rosters: _Rosters, *moves: PlannedMove, made: Sequence[LoggedMove] = ()) -> RosterPlans:
    store = FakePlanStore()
    store.save(plan_scope("nba-yahoo", "L1"), list(moves))
    return RosterPlans(
        store, "nba-yahoo", FakeUntouchable(), rosters=rosters, made=lambda league_id: made, today=lambda: TODAY
    )


def test_a_move_overtaken_by_the_rosters_is_void_with_why_and_kept() -> None:
    gone = PlannedMove(move_id="a", day=TOMORROW, drop_id="reaves", drop_name="Austin Reaves")
    taken = PlannedMove(move_id="b", day=TOMORROW, add_id="reed", add_name="Paul Reed")
    mine = PlannedMove(move_id="c", day=TOMORROW, add_id="duren", add_name="Jalen Duren")
    open_add = PlannedMove(move_id="d", day=TOMORROW, add_id="yabusele", drop_id="gobert")
    rosters = _Rosters(
        "gobert", "duren", reed=_held("reed", "Hoop Dreams"), yabusele=_held("yabusele", "Free agent", available=True)
    )

    listed = _voiding(rosters, gone, taken, mine, open_add).listed("L1").moves

    assert [(m.move_id, m.void) for m in listed] == [
        ("a", "Austin Reaves is no longer on your roster."),
        ("b", "Reed is on Hoop Dreams."),
        ("c", "Jalen Duren is on your roster already."),
        ("d", ""),
    ]


def test_a_void_move_never_reaches_the_to_do_list_and_only_due_ones_are_read() -> None:
    later = PlannedMove(move_id="later", day=date(2026, 12, 20), add_id="embiid")
    rosters = _Rosters("gobert", reed=_held("reed", "Hoop Dreams"))
    plans = _voiding(
        rosters,
        PlannedMove(move_id="a", day=TODAY, drop_id="reaves"),
        PlannedMove(move_id="b", day=TODAY, add_id="reed"),
        PlannedMove(move_id="c", day=TODAY, drop_id="gobert"),
        later,
    )

    assert [a.key for a in plans.due("L1")] == ["plan:c"]
    assert rosters.read == ["reed"]


def test_an_add_any_manager_can_hold_or_unread_is_never_void() -> None:
    """FPL names no owner: one rival's pick takes nobody off the market. A drawer that fails voids nothing."""
    plans = _voiding(
        _Rosters(saka=_held("saka", "")),
        PlannedMove(move_id="a", day=TODAY, add_id="saka"),
        PlannedMove(move_id="b", day=TODAY, add_id="unknown"),
    )

    assert [m.void for m in plans.listed("L1").moves] == ["", ""]


def test_a_roster_that_will_not_load_voids_nothing() -> None:
    plans = _voiding(_Rosters(broken=True), PlannedMove(move_id="a", day=TODAY, drop_id="reaves"))

    assert plans.listed("L1").moves[0].void == ""
    assert [a.key for a in plans.due("L1")] == ["plan:a"]


def _logged(key: str, at: datetime | None) -> LoggedMove:
    return LoggedMove(key=key, kind="waiver", title="Drop Austin Reaves", reason="", suggested_at=SEEN, made_at=at)


def test_a_move_made_is_done_on_the_day_the_log_saw_it_not_void() -> None:
    made = [_logged("plan:a", datetime(2026, 12, 3, 18, tzinfo=UTC)), _logged("plan:b", None), _logged("swap:x", SEEN)]
    plans = _voiding(
        _Rosters("gobert"),
        PlannedMove(move_id="a", day=TOMORROW, drop_id="reaves", drop_name="Austin Reaves"),
        PlannedMove(move_id="b", day=TOMORROW, drop_id="lebron"),
        made=made,
    )

    assert [(m.move_id, m.done, m.void) for m in plans.listed("L1").moves] == [
        ("a", date(2026, 12, 3), ""),
        ("b", None, "lebron is no longer on your roster."),
    ]


def test_on_or_after_its_day_a_move_the_rosters_show_made_is_done_and_off_the_to_do_list() -> None:
    """Made before the list ever named it, the log never saw it: the drop gone and the add held say so."""
    plans = _voiding(
        _Rosters("reed", "gobert"),
        PlannedMove(move_id="a", day=TODAY, drop_id="reaves", add_id="reed"),
        PlannedMove(move_id="b", day=TODAY, drop_id="gobert", add_id="duren"),
    )

    assert [(m.move_id, m.done) for m in plans.listed("L1").moves] == [("a", TODAY), ("b", None)]
    assert [a.key for a in plans.due("L1")] == ["plan:b"]
