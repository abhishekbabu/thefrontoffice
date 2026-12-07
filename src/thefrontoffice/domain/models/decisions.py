"""The manager's moves the app suggested: what each was, why at the time, and how it has gone since."""

from datetime import datetime

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.players import Pickup
from thefrontoffice.domain.models.values import Stat
from thefrontoffice.domain.models.week import ActionKind, TaskVerdict


class MovedPlayer(BaseModel):
    """One player a move brought in or took out."""

    player_id: str
    name: str = Field(default="", description="As the league named him when the move was seen; empty where unknown.")


class LoggedMove(BaseModel):
    """A to-do item the manager acted on, kept as it read when suggested, with what has happened since.

    Pending until the league shows it made — the player in, the other out — then dated and kept for the season.
    """

    key: str = Field(description="The to-do item's key: which decision it was.")
    kind: ActionKind
    title: str
    reason: str = Field(description="Why, as the item said it the last time it was listed.")
    verdict: TaskVerdict | None = Field(default=None, description="The model's call on it then, where it made one.")
    win_change: float | None = Field(default=None, description="What it did to the week's chance then, where priced.")
    pickup: Pickup | None = Field(default=None, description="For an add, what he was added for: streamer or keeper.")
    swings: list[str] = Field(
        default_factory=list, description="The categories the week is won on that it was to push your way."
    )
    into: list[MovedPlayer] = Field(default_factory=list, description="Who it starts or adds.")
    out: list[MovedPlayer] = Field(default_factory=list, description="Who it benches, drops or sells.")
    suggested_at: datetime = Field(description="When it was first listed, aware UTC.")
    made_at: datetime | None = Field(
        default=None, description="When the league was first seen with it made; None while pending."
    )
    week: int | None = Field(default=None, description="The round it was made in, where the league numbers them.")
    outcome: list[Stat] = Field(
        default_factory=list,
        description=(
            "What each player it moved has scored since, in the league's own scoring, in then out: "
            "'38.4 pts in 3 games'. Empty where the competition cannot say, and until anything is played."
        ),
    )
