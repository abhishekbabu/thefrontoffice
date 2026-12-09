"""What needs the manager now, across every league: each league's pressing to-do items in one list."""

from collections.abc import Callable, Iterable
from datetime import datetime

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.moves import MoveBudget
from thefrontoffice.domain.models.week import Action, adds, urgency_rank


class InboxItem(BaseModel):
    """One league's to-do item, with the league it belongs to, so a page can open it there."""

    key: str = Field(description="The competition's registry key: 'nfl-sleeper'.")
    league_id: str
    league: str = Field(description="The league's name, as its own platform calls it.")
    action: Action


class WeekGlance(BaseModel):
    """One league's week as the inbox reads it: the to-do list, and where the manager stands."""

    actions: list[Action] = Field(default_factory=list)
    record: str = Field(
        default="", description="Your season record, in the league's own terms; empty where it keeps none."
    )
    win: float | None = Field(
        default=None, description="Your chance of winning this week; None where it is not forecast."
    )
    window: str = Field(default="", description="The week being played, as its page heads it: 'Week 7 · Dec 1-7'.")
    opponent: str = Field(default="", description="Who you play this week; empty where nobody is.")
    race: str = Field(
        default="",
        description="Your playoff race in a line, where this week's results can settle it: 'You clinch with a win'.",
    )
    budget: list[MoveBudget] = Field(
        default_factory=list, description="What is left of the moves the league rations; empty where it rations none."
    )


class LeagueStatus(BaseModel):
    """Where the manager stands in one league, in a line: what the league switcher says beside its name."""

    key: str = Field(description="The competition's registry key: 'nfl-sleeper'.")
    league_id: str
    league: str = Field(description="The league's name, as its own platform calls it.")
    record: str = Field(
        default="", description="Your season record, in the league's own terms; empty where it keeps none."
    )
    win: float | None = Field(
        default=None, description="Your chance of winning this week; None where it is not forecast."
    )
    detail: str = Field(default="", description="What the league lists beside its name: format, rank, team count.")
    url: str = Field(default="", description="The league on its own platform; empty where it has no page.")
    public: bool = Field(default=False, description="Open to anybody, played among strangers.")
    pinned: bool = Field(default=False, description="Pinned by the manager, to head every list of leagues.")
    window: str = Field(default="", description="The week being played, as its page heads it: 'Week 7 · Dec 1-7'.")
    opponent: str = Field(default="", description="Who you play this week; empty where nobody is.")
    race: str = Field(
        default="",
        description="Your playoff race in a line, where this week's results can settle it: 'You clinch with a win'.",
    )
    budget: list[MoveBudget] = Field(
        default_factory=list, description="What is left of the moves the league rations; empty where it rations none."
    )
    stream: Action | None = Field(
        default=None,
        description=(
            "The week's best add, as its to-do list ranks them: who comes in, who goes, what he adds and whether he "
            "streams or is kept. None where the league offers no add this week."
        ),
    )


class PinnedLeague(BaseModel):
    """A league the manager pinned to head every list of leagues, by competition and id."""

    key: str = Field(description="The competition's registry key: 'nba-yahoo'.")
    league_id: str = Field(min_length=1)


class LeaguePin(PinnedLeague):
    """Pin a league, or take its pin off."""

    pinned: bool


class PinnedLeagues(BaseModel):
    """Every league pinned, in the order pinned."""

    leagues: list[PinnedLeague] = Field(default_factory=list)


def league_order(status: LeagueStatus) -> tuple[bool, bool]:
    """Where `status` sorts among the leagues: pinned first, then each played with people you know, then public."""
    return (not status.pinned, status.public)


def pressing(action: Action) -> bool:
    """Whether `action` belongs in the inbox: due this week, and not hidden by the manager's own decision."""
    return action.urgency != "later" and action.mark.hidden is None


def stream(actions: Iterable[Action], untouchable: Callable[[], frozenset[str]]) -> Action | None:
    """The first add in `actions` that is `pressing` and drops nobody `untouchable` names; None where there is none.

    `untouchable` is read only once an add would drop somebody: most leagues ask nothing more of it.
    """
    for action in adds(actions):
        if pressing(action) and not (action.drop and action.drop in untouchable()):
            return action
    return None


def inbox_order(item: InboxItem) -> tuple[bool, datetime | None, float, int]:
    """Where `item` sorts: the soonest lock first, then the biggest gain in win chance, then urgency.

    An item with no deadline follows every one with a deadline, and one never priced every one priced:
    neither is less pressing for it, but nothing can be said of when it locks or what it is worth.
    """
    action = item.action
    at = action.deadline.at if action.deadline else None
    gain = -action.win_change if action.win_change is not None else float("inf")
    return (at is None, at, gain, urgency_rank(action.urgency))
