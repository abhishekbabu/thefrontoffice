"""What needs the manager now, across every league: each league's pressing to-do items in one list."""

from datetime import datetime

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.week import Action, urgency_rank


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


def pressing(action: Action) -> bool:
    """Whether `action` belongs in the inbox: due this week, and not hidden by the manager's own decision."""
    return action.urgency != "later" and action.mark.hidden is None


def inbox_order(item: InboxItem) -> tuple[bool, datetime | None, float, int]:
    """Where `item` sorts: the soonest lock first, then the biggest gain in win chance, then urgency.

    An item with no deadline follows every one with a deadline, and one never priced every one priced:
    neither is less pressing for it, but nothing can be said of when it locks or what it is worth.
    """
    action = item.action
    at = action.deadline.at if action.deadline else None
    gain = -action.win_change if action.win_change is not None else float("inf")
    return (at is None, at, gain, urgency_rank(action.urgency))
