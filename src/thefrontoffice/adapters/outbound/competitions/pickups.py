"""Whether a pickup is a streamer or a keeper, whatever the sport: every add on the to-do list says which, and why.

A keeper is worth his spot for the rest of the season. That takes two things:
a role of his own, rather than one borrowed from an injured starter about to
return (`RoleDependence` read as 'boosted', with the teammate's
`ExpectedReturn`), and a rest-of-season value that holds against the player
he costs. Anything less is a streamer: worth this week's games, then let go.
"""

from collections.abc import Callable, Mapping, Sequence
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


REST_OF_SEASON = "for the rest of the season"
"""The span a keeper is weighed over by default: every week left of the season."""


def term(
    *,
    dependence: RoleDependence | None,
    ahead: float | None,
    against: float | None,
    measure: str,
    today: date,
    against_name: str = "",
    span: str = REST_OF_SEASON,
    per: str = "a game",
) -> Term:
    """Keeper only where his role is his own and his value a game over `span` (`ahead`) holds against the player he
    costs (`against`, None where he costs nobody); streamer otherwise.

    `against_name` names the player he costs — the drop, not whoever he would start over — so the comparison
    says whose figure it is: '6.7 pts a game for the rest of the season against Black's 4.7 (the drop)'. `span`
    is the weeks both are read over, `per` the unit of each figure: the weeks your season still counts for, a week
    at a time, once only those do."""
    mate = returning(dependence, today)
    if mate is not None:
        day = mate.expected_return.day if mate.expected_return else None
        back = f", back {day_month(day)}" if day else ", back now"
        return Term("streamer", f"Streamer: his role is {mate.name}'s{back}.")
    if ahead is None:
        return Term("streamer", f"Streamer: no value {span} to keep him on.")
    whose = (f"{against_name}'" if against_name.endswith("s") else f"{against_name}'s") + " " if against_name else ""
    drop = " (the drop)" if against_name else ""
    if against is not None and ahead < against:
        return Term(
            "streamer",
            f"Streamer: {ahead:.1f} {measure} {per} {span}, under {whose}{against:.1f}{drop}.",
        )
    beside = f" against {whose}{against:.1f}{drop}" if against is not None else ""
    return Term("keeper", f"Keeper: {ahead:.1f} {measure} {per} {span}{beside}, his own role.")


def on_wire(cards: Sequence[PlayerCard], holds: Callable[[str], bool | None], today: date) -> list[PlayerCard]:
    """Each free agent marked streamer or keeper by the rule the to-do list's pickups follow: a streamer where his
    role is a returning starter's (`returning`), else a keeper where `holds` — the competition's own keeper test of
    his value and form, by player id — says he holds his spot, a streamer where it says not. A row `holds` cannot
    read (None) is left unmarked."""
    marked = []
    for card in cards:
        held = holds(card.player_id)
        pickup: Pickup | None = None
        if held is not None:
            pickup = "streamer" if returning(card.dependence, today) is not None or not held else "keeper"
        marked.append(card.model_copy(update={"pickup": pickup}) if pickup else card)
    return marked


def holds_value(ahead: Mapping[str, float], against: float | None) -> Callable[[str], bool | None]:
    """The value half of `term` as a wire row's test: his rest-of-season value a game at least `against`'s, the
    player an add would cost (any where he costs nobody); None where his value is unread."""
    return lambda pid: None if pid not in ahead else against is None or ahead[pid] >= against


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
