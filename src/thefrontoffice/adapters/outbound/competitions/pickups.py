"""Whether a pickup is a streamer or a keeper, whatever the sport: every add on the to-do list says which, and why.

A keeper is worth his spot for the rest of the season. That takes two things:
a role of his own, rather than one borrowed from an injured starter about to
return (`RoleDependence` read as 'boosted', with the teammate's
`ExpectedReturn`), and a rest-of-season value that holds against the player
he costs. Anything less is a streamer: worth this week's games, then let go.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from thefrontoffice.adapters.outbound.competitions.dates import day_month
from thefrontoffice.domain.models import Action, Pickup, PlayerCard, RoleDependence, RoleTeammate

RETURN_HORIZON = timedelta(days=21)
"""How soon a starter must be due back for his stand-in's role to read as borrowed: three weeks, about the
longest a fantasy manager holds a stand-in before the starter's return makes him a drop."""

_LABELS = ("Keeper: ", "Streamer: ")


@dataclass(frozen=True)
class Term:
    """What an add is for, and the one line that says why."""

    pickup: Pickup
    reason: str


def returning(dependence: RoleDependence | None, today: date) -> RoleTeammate | None:
    """The injured starter whose work this player is doing and who is due back soon; None where his role is his own.

    Due back means the reading already counts him as playing, or his source expects him within
    `RETURN_HORIZON`. A teammate with no day given is not called back: a guess would cost a real keeper.
    """
    if dependence is None or dependence.direction != "boosted":
        return None
    for mate in dependence.teammates:
        back = mate.expected_return.day if mate.expected_return else None
        if dependence.back or (back is not None and back <= today + RETURN_HORIZON):
            return mate
    return None


def term(
    *, dependence: RoleDependence | None, ahead: float | None, against: float | None, measure: str, today: date
) -> Term:
    """Keeper only where his role is his own and his rest-of-season value a game (`ahead`) holds against the
    player he costs (`against`, None where he costs nobody); streamer otherwise."""
    mate = returning(dependence, today)
    if mate is not None:
        day = mate.expected_return.day if mate.expected_return else None
        back = f", back {day_month(day)}" if day else ", back now"
        return Term("streamer", f"Streamer: his role is {mate.name}'s{back}.")
    if ahead is None:
        return Term("streamer", "Streamer: no rest-of-season value to keep him on.")
    if against is not None and ahead < against:
        return Term(
            "streamer",
            f"Streamer: {ahead:.1f} {measure} a game for the rest of the season, under {against:.1f}.",
        )
    beside = f" against {against:.1f}" if against is not None else ""
    return Term("keeper", f"Keeper: {ahead:.1f} {measure} a game for the rest of the season{beside}, his own role.")


def on_wire(
    cards: Sequence[PlayerCard], ahead: Mapping[str, float], against: float | None, today: date
) -> list[PlayerCard]:
    """Each free agent marked streamer or keeper as an add of him would be (`term`): his own role
    (`PlayerCard.dependence`), and his rest-of-season value a game (`ahead`) against `against`, the bar the player
    an add would cost sets — None where he would cost nobody. A row whose value is unread is left unmarked."""
    return [
        card.model_copy(
            update={
                "pickup": term(
                    dependence=card.dependence, ahead=ahead[card.player_id], against=against, measure="", today=today
                ).pickup
            }
        )
        if card.player_id in ahead
        else card
        for card in cards
    ]


def labelled(action: Action, found: Term) -> Action:
    """`action` marked with `found`, its reason led by the one line in place of any label it carried."""
    reason = action.reason
    for label in _LABELS:
        reason = reason.removeprefix(label)
    return action.model_copy(update={"pickup": found.pickup, "reason": f"{found.reason} {reason}".strip()})


def checked(action: Action, dependence: RoleDependence | None, today: date) -> Action:
    """A keeper the competition already judged on value, turned streamer where his role is a returning starter's."""
    mate = returning(dependence, today)
    if action.pickup != "keeper" or mate is None:
        return action
    return labelled(action, term(dependence=dependence, ahead=None, against=None, measure="", today=today))
