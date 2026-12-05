"""Tests for dating to-do items by when they lock: `competitions/deadlines.py`."""

from datetime import UTC, datetime

from thefrontoffice.adapters.outbound.competitions.deadlines import at_kickoff, at_round, kickoffs
from thefrontoffice.domain.models import Action, ActionKind, Deadline, Side, Spot, Urgency

SUNDAY = datetime(2026, 12, 6, 18, tzinfo=UTC)
MONDAY = datetime(2026, 12, 8, 1, 15, tzinfo=UTC)

SIDE = Side(
    name="Mine",
    lineup=[Spot(player_id="starter", player="S", detail="", value="", kickoff=MONDAY)],
    bench=[
        Spot(player_id="bench", player="B", detail="", value="", kickoff=SUNDAY),
        Spot(player_id="played", player="P", detail="", value=""),
    ],
    reserve=[Spot(player_id="hurt", player="H", detail="", value="", kickoff=SUNDAY)],
)


def _action(kind: ActionKind = "lineup", urgency: Urgency = "soon", player: str = "", replaces: str = "") -> Action:
    return Action(kind=kind, urgency=urgency, title="t", reason="r", player_id=player, replaces=replaces)


def test_a_sides_kickoffs_are_those_of_every_row_not_yet_under_way() -> None:
    assert kickoffs(SIDE) == {"starter": MONDAY, "bench": SUNDAY, "hurt": SUNDAY}
    assert kickoffs(None) == {}


def test_a_swap_locks_at_the_earlier_of_its_two_players_kickoffs() -> None:
    [swap] = at_kickoff([_action(player="starter", replaces="bench")], SIDE, "kickoff") or []

    assert swap.deadline == Deadline(at=SUNDAY, locks="kickoff")


def test_an_add_locks_with_the_starter_it_puts_out() -> None:
    [add] = at_kickoff([_action("waiver", player="free-agent", replaces="starter")], SIDE, "tip-off") or []

    assert add.deadline == Deadline(at=MONDAY, locks="tip-off")


def test_nothing_is_dated_that_cannot_be_placed() -> None:
    """A trade, a week still to come, a player already under way, or one not on the side: no guessed lock."""
    actions = [
        _action("trade", player="starter"),
        _action(urgency="later", player="starter"),
        _action(player="played"),
        _action("waiver", player="free-agent"),
    ]

    assert [a.deadline for a in at_kickoff(actions, SIDE, "kickoff") or []] == [None] * 4


def test_a_competition_with_no_list_still_has_none() -> None:
    assert at_kickoff(None, SIDE, "kickoff") is None


def test_every_move_of_a_round_locks_at_its_deadline() -> None:
    deadline = Deadline(at=SUNDAY, locks="GW14 deadline")

    assert [a.deadline for a in at_round([_action(), _action("transfer")], deadline)] == [deadline, deadline]
