"""What a league rations the manager's moves by, and how much of each is left."""

from typing import Literal

from pydantic import BaseModel, Field, computed_field

from thefrontoffice.domain.models.values import Tone

BudgetKind = Literal["adds", "faab", "priority", "transfers"]
"""adds: a limit on adds a period. faab: a waiver budget claims are bid from. priority: a place in the waiver
order, which decides contested claims. transfers: free transfers, past which each costs points."""


class MoveBudget(BaseModel):
    """One thing a league rations moves by, as it stands for the manager this period.

    A league can ration by more than one at once — a weekly add limit beside a
    waiver budget, a waiver order beside either — so a competition answers with
    each it has, never a blend of them.
    """

    kind: BudgetKind
    amount: int = Field(
        description=(
            "Adds left this period; FAAB dollars left; free transfers banked; for priority, the manager's place "
            "in the waiver order, 1 claiming first."
        )
    )
    limit: int | None = Field(
        default=None, description="Adds a period allows, where the kind has a cap; None where the league names none."
    )
    hit: int = Field(
        default=0,
        description="Points each move past `amount` costs, as FPL charges 4; 0 where a move past it is refused instead.",
    )

    @computed_field
    @property
    def label(self) -> str:
        """'2 of 3 adds left', '$37 FAAB', 'Waiver #4', '1 FT, next −4': the budget as a page and a terminal say it."""
        match self.kind:
            case "adds":
                return (
                    f"{self.amount} of {self.limit} adds left" if self.limit is not None else f"{self.amount} adds left"
                )
            case "faab":
                return f"${self.amount} FAAB"
            case "priority":
                return f"Waiver #{self.amount}"
            case "transfers":
                return f"{self.amount} FT" + (f", next −{self.hit}" if self.hit else "")

    @computed_field
    @property
    def tone(self) -> Tone:
        """'warning' once a rationed move is spent — no adds, no budget, the next transfer a hit; else neutral."""
        return "warning" if self.kind != "priority" and self.amount <= 0 else "neutral"
