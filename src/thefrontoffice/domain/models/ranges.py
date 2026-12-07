"""A player's week as a range, and which end of it a start should lean on given the chance of winning.

The simulation already plays every player's week thousands of times; read
player by player, those weeks are his floor, his median and his ceiling. Which
of them a start/sit should turn on depends on the week: behind, only a big
week wins it, so the higher ceiling is the better start; ahead, only a dud
loses it, so the higher floor is. Pure, and the same for any competition: the
range is in the league's own measure — points, or a category league's value.
"""

from typing import Literal

from pydantic import BaseModel, Field

Stance = Literal["chase", "protect"]
"""What the week's odds ask of a start: `chase` the ceiling when behind, `protect` the floor when ahead."""

EVEN = 0.05
"""How far from a coin flip the chance of winning must be before the range, not the median, picks the start.

Derived from the simulation's margin, which is near symmetric: a chance below
one half is a median margin below nought, which only a wider spread crosses more
often (and above one half, one a wider spread falls under more often). Within
five points of a coin flip the margin sits so near nought that spread changes the
chance by less than a median's gap does, so the median decides there."""


class ScoreRange(BaseModel):
    """One player's week as the simulation plays it: the 10th, 50th and 90th percentile of what he scores."""

    floor: float = Field(description="Tenth percentile: nine weeks in ten he scores at least this.")
    median: float
    ceiling: float = Field(description="Ninetieth percentile: one week in ten he scores more.")
    games: int = Field(
        default=1,
        description="How many games the range sums: a week of three reads as three games' total, never a game's.",
    )
    unit: str = Field(
        default="",
        description=(
            "What it is counted in where that is not the league's points: 'value' for a category league's value "
            "(the scale of a game's Value), or the category a range of one category is in: '3PTM'."
        ),
    )

    def end(self, stance: Stance | None) -> float:
        """The end of the range `stance` values: the ceiling to chase, the floor to protect, else the median."""
        return self.ceiling if stance == "chase" else self.floor if stance == "protect" else self.median


class RangeCall(BaseModel):
    """A start/sit read by both players' ranges: who starts, who sits, and whether the odds turned it."""

    start: ScoreRange
    sit: ScoreRange
    stance: Stance | None = Field(
        default=None,
        description=(
            "Set where the start has the lower median and is still the better start for the week's odds: "
            "`chase` (behind, the higher ceiling) or `protect` (ahead, the higher floor). None otherwise."
        ),
    )
    category: str = Field(
        default="",
        description=(
            "In a week won on categories, the close category you trail in that the start chases with the higher "
            "ceiling in it (`contest.chased`); `start` and `sit` are then each one's range in it. Empty otherwise."
        ),
    )


def stance(win: float) -> Stance | None:
    """What a chance of winning asks of a start: chase below an even week (`EVEN`), protect above it, none near it."""
    if win < 0.5 - EVEN:
        return "chase"
    if win > 0.5 + EVEN:
        return "protect"
    return None


def preferred(first: ScoreRange, second: ScoreRange, win: float) -> ScoreRange:
    """The better start of two for a week won with chance `win`: the one higher at the end `stance` values, the
    higher median breaking a level end; the first where they are level in both."""
    lean = stance(win)
    if first.end(lean) != second.end(lean):
        return first if first.end(lean) > second.end(lean) else second
    return second if second.median > first.median else first


def turned(start: ScoreRange, sit: ScoreRange, win: float) -> Stance | None:
    """The stance under which `start` is the better start although `sit` has the higher median; None where the
    median picks `start` already, or the odds do not pick him either."""
    lean = stance(win)
    if lean is None or start.median >= sit.median:
        return None
    return lean if preferred(start, sit, win) is start else None
