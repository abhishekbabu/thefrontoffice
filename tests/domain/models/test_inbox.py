"""Tests for the inbox's models: which items it keeps, and in what order."""

from datetime import UTC, datetime

from thefrontoffice.domain.models import (
    Action,
    Deadline,
    InboxItem,
    ItemMark,
    Urgency,
    adds,
    inbox_order,
    pressing,
    stream,
)

EARLY = Deadline(at=datetime(2026, 12, 6, 18, tzinfo=UTC), locks="kickoff")
LATE = Deadline(at=datetime(2026, 12, 7, 1, tzinfo=UTC), locks="kickoff")


def _item(
    key: str, *, deadline: Deadline | None = None, gain: float | None = None, urgency: Urgency = "soon"
) -> InboxItem:
    action = Action(kind="lineup", urgency=urgency, title=key, reason="", key=key, deadline=deadline, win_change=gain)
    return InboxItem(key="nfl-sleeper", league_id="L1", league="Work", action=action)


def test_the_soonest_lock_comes_first_then_the_biggest_gain_then_urgency() -> None:
    items = [
        _item("undated-now", urgency="now"),
        _item("undated-priced", gain=0.01),
        _item("late", deadline=LATE, gain=0.2),
        _item("early-small", deadline=EARLY, gain=0.01),
        _item("early-big", deadline=EARLY, gain=0.05),
        _item("early-unpriced", deadline=EARLY),
    ]

    assert [i.action.key for i in sorted(items, key=inbox_order)] == [
        "early-big",
        "early-small",
        "early-unpriced",
        "late",
        "undated-priced",
        "undated-now",
    ]


def test_only_this_weeks_items_left_showing_are_pressing() -> None:
    soon = _item("soon").action
    hidden = soon.model_copy(update={"mark": ItemMark(hidden="snoozed")})

    assert pressing(soon)
    assert not pressing(_item("later", urgency="later").action)
    assert not pressing(hidden)


def _add(key: str, *, drop: str = "", urgency: Urgency = "soon", pickup: bool = True) -> Action:
    return Action(
        kind="waiver",
        urgency=urgency,
        title=key,
        reason="",
        key=key,
        player_id=key,
        drop=drop,
        pickup="streamer" if pickup else None,
    )


def _never() -> frozenset[str]:
    raise AssertionError("nothing to drop, so nothing to check")


def test_the_adds_are_the_pickups_in_their_order() -> None:
    unlabelled = _add("unlabelled", pickup=False)
    nobody = _add("nobody").model_copy(update={"player_id": ""})

    assert [a.key for a in adds([_add("b"), unlabelled, nobody, _add("a")])] == ["b", "a"]


def test_a_leagues_stream_is_its_first_pressing_add() -> None:
    hidden = _add("hidden").model_copy(update={"mark": ItemMark(hidden="dismissed")})
    later = _add("later", urgency="later")
    start = Action(kind="lineup", urgency="now", title="start", reason="", key="start")

    found = stream([start, hidden, later, _add("first"), _add("second")], _never)

    assert found is not None and found.key == "first"


def test_a_stream_never_drops_an_untouchable() -> None:
    actions = [_add("cuts-star", drop="star"), _add("cuts-bench", drop="bench")]

    found = stream(actions, lambda: frozenset({"star"}))

    assert found is not None and (found.key, found.drop) == ("cuts-bench", "bench")


def test_a_league_offering_no_add_has_no_stream() -> None:
    assert stream([_add("cuts-star", drop="star"), _add("later", urgency="later")], lambda: frozenset({"star"})) is None
