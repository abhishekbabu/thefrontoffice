"""The week's contest as margins: what it is won on, how each stands, and which moves on the list can turn it.

Keyed on the scoring format, never the sport: a categories week is one
margin per category, a points week one margin and a chance to win it. Read
off what the week and its forecast already hold, so a page can say what is
close, what is safe, what is gone, and what each move on the list does about it.
"""

from collections.abc import Mapping
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.matchup import MarginRange
from thefrontoffice.domain.models.ranges import EVEN, ScoreRange

ContestFormat = Literal["categories", "points"]
"""How the week is scored: category by category, or one total of points."""

Standing = Literal["safe", "close", "lost"]
"""Where one margin is headed: yours all but surely, either way, or theirs all but surely."""

CLOSE = (0.15, 0.85)
"""The chances of winning a margin that leave it `close`: between them a move can still turn it. Below is `lost`,
above `safe`."""

LOCKED = 0.02
"""How near certain, either way, a margin must be to be `locked`: the games left cannot turn it."""


SWING = 0.02
"""How much a move must raise a category's chance to push it your way: two points. Less is the noise of a forecast
whose weeks are drawn at random."""


def pushed(before: Mapping[str, float], after: Mapping[str, float]) -> list[str]:
    """The categories, in `after`'s order, whose chance of winning rises from `before` to `after` by `SWING`."""
    return [name for name, win in after.items() if name in before and win - before[name] >= SWING]


def chased(
    chances: Mapping[str, float],
    start: Mapping[str, ScoreRange],
    sit: Mapping[str, ScoreRange],
    gains: Mapping[str, float],
) -> str | None:
    """The category a start chases, in a week won on categories: one still close (`CLOSE`) that you trail in by more
    than an even week's band (`EVEN`), where the start's ceiling in it tops the sat player's and the start raises
    your chance of it by `SWING` or more — of those, the one he raises most. None where there is none.

    The week's rule in one category: behind in it, the bigger week in it is what can still turn it.
    `start` and `sit` are each one's range in each category, turned so more is better (fewest turnovers highest).
    """
    low, _ = CLOSE
    found = [
        name
        for name, chance in chances.items()
        if low <= chance < 0.5 - EVEN
        and name in start
        and name in sit
        and start[name].ceiling > sit[name].ceiling
        and gains.get(name, 0.0) >= SWING
    ]
    return max(found, key=lambda name: gains[name], default=None)


def standing(win: float) -> Standing:
    """Where a margin with chance `win` is headed (`CLOSE`)."""
    low, high = CLOSE
    if win < low:
        return "lost"
    return "safe" if win > high else "close"


def locked(win: float) -> bool:
    """Whether a margin with chance `win` is settled whatever the games left do (`LOCKED`)."""
    return min(win, 1.0 - win) <= LOCKED


class ContestLine(BaseModel):
    """One margin a categories week is won on: a category, both sides' figures now and by the period's end."""

    name: str = Field(description="As the league abbreviates it: 'PTS', 'FG%'.")
    mine: str = Field(description="Your figure so far, as the league prints it; empty before any is recorded.")
    theirs: str = Field(description="Theirs, the same way.")
    projected_mine: str = Field(
        default="", description="Your median figure by the period's end, printed like `mine`; empty where unforecast."
    )
    projected_theirs: str = Field(default="", description="Theirs, the same way.")
    win: float = Field(description="Your chance of winning it by the period's end.")
    standing: Standing
    locked: bool = Field(description="Settled whatever the games left do: no move can turn it.")


class ContestMove(BaseModel):
    """One move on the to-do list, and the margins it turns your way."""

    key: str = Field(description="The to-do item's key.")
    title: str
    flips: list[str] = Field(
        default_factory=list,
        description=(
            "The close categories it pushes your way, by the league's name; empty in a points week, "
            "where the one margin it moves is `win_change`."
        ),
    )
    costs: list[str] = Field(
        default_factory=list,
        description="The categories it pushes the other way (`Action.costs`), by the league's name.",
    )
    win_change: float | None = Field(default=None, description="What it does to the chance of winning the week.")
    day: date | None = Field(default=None, description="The day it is made for (`Action.day`); None for any.")


class Contest(BaseModel):
    """The week as margins: one per category, or one of points, with the chance of winning and the moves that turn it."""

    format: ContestFormat
    win: float = Field(description="Your chance of winning the week, a tie counting half.")
    margin: MarginRange = Field(
        description="How the week's margin falls: categories won less lost, or points for less points against."
    )
    lines: list[ContestLine] = Field(
        default_factory=list, description="One per category, in the league's order; empty in a points week."
    )
    moves: list[ContestMove] = Field(
        default_factory=list,
        description="The moves on the to-do list that turn a margin, most first; empty where none does.",
    )
    games_mine: int | None = Field(
        default=None,
        description=(
            "Games your lineup has still to play this period: the starts its slots can seat where lineups are "
            "set day by day (`Side.starts_left`), else its rows' `Spot.games_left`; None where unknown."
        ),
    )
    games_theirs: int | None = Field(default=None, description="Theirs, the same way.")
