"""Tests for the inbox's models: which items it keeps, and in what order."""

from datetime import UTC, datetime

from thefrontoffice.domain.models import Action, Deadline, InboxItem, ItemMark, Urgency, inbox_order, pressing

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
