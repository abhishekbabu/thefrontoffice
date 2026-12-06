"""Tests for moves planned for a later day: `application/plans.py`."""

from datetime import date

import pytest
from support.stores import FakePlanStore, FakeUntouchable

from thefrontoffice.application.plans import RosterPlans, plan_scope
from thefrontoffice.domain.errors import InvalidRequestError, NotFoundError
from thefrontoffice.domain.models import PlannedMove, PlannedMoveDraft

TODAY = date(2026, 12, 4)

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
