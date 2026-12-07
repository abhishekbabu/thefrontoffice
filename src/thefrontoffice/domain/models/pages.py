"""A window onto a player list: its rows, what it can be filtered by, and the to-do list's adds a wire puts first.

Apart from `players` because a page of the wire carries the to-do list's own
moves, and the week's models already read the players'.
"""

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.moves import MoveBudget
from thefrontoffice.domain.models.players import NEEDS_SORT, PAGE_SIZE, PlayerCard
from thefrontoffice.domain.models.week import Action


class PlayerPage(BaseModel):
    """One window onto a player list, and how much there is to page through."""

    players: list[PlayerCard] = Field(default_factory=list)
    total: int = Field(default=0, description="Rows matching the filters, before the window.")
    offset: int = 0
    limit: int = Field(default=PAGE_SIZE, description="The window's size, which the next page steps by.")
    positions: list[str] = Field(
        default_factory=list,
        description="Every position in the unfiltered pool, so a filter can be offered without guessing.",
    )
    views: list[str] = Field(
        default_factory=list,
        description="Other lists of the pool the competition offers, by name: 'Trending', 'IR'. Empty where none.",
    )
    hints: dict[str, str] = Field(
        default_factory=dict,
        description="What a column measures, by its heading, where the heading alone would mislead: said on hover.",
    )
    budget: list[MoveBudget] = Field(
        default_factory=list,
        description="What the league rations adding one of them by, as it stands: empty where it rations nothing.",
    )
    watchable: bool = Field(
        default=False,
        description="Whether these are players nobody holds, each of whom can be starred to watch for a role opening.",
    )
    breakdown: list[str] = Field(
        default_factory=list,
        description=(
            "The columns that only break a figure down — a category league's categories — which a narrow table can "
            "fold away behind a toggle. Empty where every column stands on its own."
        ),
    )
    picks: list[Action] = Field(
        default_factory=list,
        description=(
            f"On a wire ranked by your needs ({NEEDS_SORT!r}): the to-do list's adds, in its order, whose players "
            "lead the page — each with the drop it makes. Empty otherwise."
        ),
    )
