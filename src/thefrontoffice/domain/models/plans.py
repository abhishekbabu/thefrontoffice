"""Moves the manager has planned for a later day: "when Schröder returns, drop Reaves"."""

from datetime import date

from pydantic import BaseModel, Field, model_validator

from thefrontoffice.domain.models.week import RosterMove


class PlannedMoveDraft(BaseModel):
    """A move to make on a day to come, as the page sends it: who goes, who comes, and why then."""

    day: date = Field(description="The day to make it: a day on the league's calendar, not an instant.")
    drop_id: str = Field(default="", description="Who to let go, by the platform's id; empty where nobody goes.")
    drop_name: str = ""
    add_id: str = Field(default="", description="Who to bring in, by the platform's id; empty where nobody comes.")
    add_name: str = ""
    returning: str = Field(
        default="",
        description="Whose return the day waits on, by name: 'Dennis Schröder'. Empty for a plain date.",
    )

    @model_validator(mode="after")
    def _moves_somebody(self) -> PlannedMoveDraft:
        if not self.drop_id and not self.add_id:
            raise ValueError("A planned move drops or adds somebody.")
        return self


class PlannedMove(PlannedMoveDraft):
    """A move kept for its day, by the id it is removed with."""

    move_id: str
    void: str = Field(
        default="",
        description=(
            "Why it can no longer be made as planned, read against the rosters each time it is listed: "
            "'Austin Reaves is no longer on your roster'. Empty while it can, and once done; never kept."
        ),
    )
    done: date | None = Field(
        default=None,
        description=(
            "The day it was seen made — from the decision log, or by the rosters on or after its day; null while "
            "it is not. Never kept."
        ),
    )

    def title(self) -> str:
        """'Drop Austin Reaves', 'Add Paul Reed, drop Austin Reaves': the move, as an instruction."""
        parts = [
            *([f"add {self.add_name or self.add_id}"] if self.add_id else []),
            *([f"drop {self.drop_name or self.drop_id}"] if self.drop_id else []),
        ]
        said = ", ".join(parts)
        return said[0].upper() + said[1:]


class RosterPlan(BaseModel):
    """Every move the manager has planned in one league, soonest first."""

    moves: list[PlannedMove] = Field(default_factory=list)
    move: RosterMove = Field(
        default="waiver",
        description="How the league brings a player in, which a planned add is: an add or claim, or a transfer.",
    )
