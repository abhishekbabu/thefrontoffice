"""Tests for whether a pickup is a streamer or a keeper: `adapters/outbound/competitions/pickups.py`."""

from datetime import date, timedelta

import pytest

from thefrontoffice.adapters.outbound.competitions import pickups
from thefrontoffice.domain.models import (
    Action,
    ExpectedReturn,
    PlayerCard,
    RoleDependence,
    RoleDirection,
    RoleTeammate,
)

TODAY = date(2026, 12, 4)


def _role(direction: RoleDirection = "boosted", *, back: bool = False, day: date | None = None) -> RoleDependence:
    returning = ExpectedReturn(day=day, firm=day is not None, source="ESPN") if day or not back else None
    mate = RoleTeammate(name="Joel Embiid", player_id="embiid", status="O", expected_return=returning)
    return RoleDependence(
        direction=direction, teammates=[mate], back=back, measure="pts", label="Without Joel Embiid", figures=""
    )


def _term(
    dependence: RoleDependence | None = None, ahead: float | None = 20.0, against: float | None = 15.0
) -> pickups.Term:
    return pickups.term(dependence=dependence, ahead=ahead, against=against, measure="pts", today=TODAY)


@pytest.mark.parametrize(
    "role",
    [_role(back=True), _role(day=TODAY + timedelta(days=10)), _role(day=TODAY + pickups.RETURN_HORIZON)],
    ids=["back", "soon", "at the horizon"],
)
def test_a_role_borrowed_from_a_starter_due_back_is_a_streamer_whatever_his_value(role: RoleDependence) -> None:
    found = _term(role, ahead=40.0, against=10.0)

    assert found.pickup == "streamer" and "Embiid" in found.reason


@pytest.mark.parametrize(
    "role",
    [
        _role(day=TODAY + pickups.RETURN_HORIZON + timedelta(days=1)),
        _role(day=None),
        _role("behind", back=True),
        _role("leans", back=True),
        None,
    ],
    ids=["back later", "no day given", "behind", "leans", "no reading"],
)
def test_a_role_of_his_own_with_value_that_holds_is_a_keeper(role: RoleDependence | None) -> None:
    assert _term(role).pickup == "keeper"


def test_value_that_does_not_hold_against_the_drop_is_a_streamer() -> None:
    assert _term(ahead=12.0, against=15.0).pickup == "streamer"


def test_no_rest_of_season_value_is_a_streamer() -> None:
    assert _term(ahead=None).pickup == "streamer"


def test_a_pickup_into_an_open_spot_needs_only_a_value() -> None:
    assert _term(ahead=5.0, against=None).pickup == "keeper"


@pytest.mark.parametrize(("ahead", "pickup"), [(6.7, "keeper"), (3.0, "streamer")])
def test_the_comparison_names_the_drop_and_the_weeks_it_is_read_over(ahead: float, pickup: str) -> None:
    """Against the drop, by name — never the starter a start benches — over the weeks given."""
    found = pickups.term(
        dependence=None,
        ahead=ahead,
        against=4.7,
        measure="pts",
        today=TODAY,
        against_name="Black",
        span="through week 17",
        per="a week",
    )

    assert found.pickup == pickup
    assert all(part in found.reason for part in (f"{ahead:.1f}", "Black's 4.7", "through week 17", "a week"))


def test_the_label_leads_the_reason_in_place_of_any_it_carried() -> None:
    action = Action(kind="waiver", urgency="soon", title="Add X", reason="Keeper: 30 pts a game. Plays 4.")

    marked = pickups.labelled(action, pickups.Term("streamer", "Streamer: his role is Embiid's."))

    assert (marked.pickup, marked.reason) == ("streamer", "Streamer: his role is Embiid's. 30 pts a game. Plays 4.")


def test_a_keeper_already_judged_turns_streamer_only_where_his_role_is_a_returning_starters() -> None:
    keeper = Action(kind="waiver", urgency="soon", title="Add X", reason="Keeper: 30 pts.", pickup="keeper")
    streamer = keeper.model_copy(update={"pickup": "streamer"})

    assert pickups.checked(keeper, _role(back=True), TODAY).pickup == "streamer"
    assert pickups.checked(keeper, _role("leans", back=True), TODAY) == keeper
    assert pickups.checked(streamer, _role(back=True), TODAY) == streamer


def test_the_wire_marks_each_free_agent_by_his_role_then_the_competitions_test_leaving_the_unread() -> None:
    cards = [
        PlayerCard(player_id="kept", columns={}),
        PlayerCard(player_id="borrowed", columns={}, dependence=_role(back=True)),
        PlayerCard(player_id="short", columns={}),
        PlayerCard(player_id="unread", columns={}),
    ]
    held = {"kept": True, "borrowed": True, "short": False}

    marked = pickups.on_wire(cards, held.get, TODAY)

    assert [c.pickup for c in marked] == ["keeper", "streamer", "streamer", None]


def test_value_holds_at_or_over_the_player_an_add_costs_and_anywhere_he_costs_nobody() -> None:
    holds = pickups.holds_value({"over": 15.0, "under": 14.0}, 15.0)

    assert [holds(pid) for pid in ("over", "under", "unread")] == [True, False, None]
    assert pickups.holds_value({"under": 14.0}, None)("under") is True
