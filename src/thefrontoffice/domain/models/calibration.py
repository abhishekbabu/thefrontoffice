"""How the simulations' chances and ranges held up against what then happened."""

import math
from collections.abc import Sequence
from typing import Literal, get_args

from pydantic import BaseModel, Field, computed_field

Drift = Literal["right", "low", "high"]
"""How a run of chances compares with how often they came true: about right, said too low (won more often than
said), or said too high."""

TOLERANCE = 0.05
"""The least gap between said and won that reads as drift, however many calls there are."""


def drift_of(predicted: float, won: float, variance: float, count: int) -> Drift:
    """Which way `won` strays from `predicted` over `count` calls whose chances add to `variance`: by more than
    one standard error of the rate, and never by less than `TOLERANCE` — a few calls stray by chance alone."""
    band = max(math.sqrt(variance) / count if count else 1.0, TOLERANCE)
    return "low" if won - predicted > band else "high" if predicted - won > band else "right"


class CalibrationBucket(BaseModel):
    """Matchups the simulation gave a similar chance, and how often that side won."""

    low: float
    high: float
    matchups: int
    predicted: float
    won: float

    @computed_field
    @property
    def drift(self) -> Drift:
        """Whether this bucket's chances were about right, said too low or said too high."""
        return drift_of(self.predicted, self.won, self.matchups * self.predicted * (1 - self.predicted), self.matchups)


class RangeScore(BaseModel):
    """How well players' ranges held what they then scored."""

    players: int = Field(description="Player-games scored.")
    inside: float = Field(description="Share whose score fell between the 10th and 90th percentile: 0.8 if right.")
    below: float = Field(description="Share below the 10th percentile: 0.1 if right.")
    above: float = Field(description="Share above the 90th percentile: 0.1 if right.")
    loss: float = Field(
        description="Mean quantile loss across the deciles, in points: lower is a sharper, truer range."
    )


class Calibration(BaseModel):
    """How the simulation's chances compared with what happened."""

    matchups: int
    brier: float = Field(description="Mean squared error of the chances; 0 is perfect, 0.25 is a coin flip.")
    buckets: list[CalibrationBucket] = Field(default_factory=list)

    @computed_field
    @property
    def drift(self) -> Drift | None:
        """Whether the chances were about right overall, said too low or said too high; None before any."""
        if not self.matchups:
            return None
        predicted = sum(b.predicted * b.matchups for b in self.buckets) / self.matchups
        won = sum(b.won * b.matchups for b in self.buckets) / self.matchups
        variance = sum(b.matchups * b.predicted * (1 - b.predicted) for b in self.buckets)
        return drift_of(predicted, won, variance, self.matchups)


def calibration(called: Sequence[tuple[float, float]], width: float = 0.2) -> Calibration:
    """How a run of chances compared with what happened: each a chance and its result, one for won, nought for
    lost, a half for level — scored, and bucketed `width` apart by the chance given."""
    if not called:
        return Calibration(matchups=0, brier=0.0)
    edges = round(1 / width)
    buckets = []
    for step in range(edges):
        low, high = round(step * width, 9), round((step + 1) * width, 9)
        inside = [(c, o) for c, o in called if low <= c < high or (step == edges - 1 and c >= high)]
        if inside:
            buckets.append(
                CalibrationBucket(
                    low=low,
                    high=high,
                    matchups=len(inside),
                    predicted=sum(c for c, _ in inside) / len(inside),
                    won=sum(o for _, o in inside) / len(inside),
                )
            )
    return Calibration(matchups=len(called), brier=sum((c - o) ** 2 for c, o in called) / len(called), buckets=buckets)


OddsModel = Literal["hand-set", "fitted, independent", "fitted"]
"""The spreads a category league's odds can be checked under: those set by hand before any fit, the fitted
ones with every category taken as independent, and the fitted ones as the app runs them."""

ODDS_MODELS: tuple[OddsModel, ...] = get_args(OddsModel)


class OddsFit(BaseModel):
    """How far a category league's weeks strayed from what their games projected, over a season played."""

    season: str
    player_weeks: int = Field(description="Weeks of rostered-calibre players the fit is read from.")
    missed: float = Field(description="Share of their clubs' games those players sat out.")
    form: dict[str, float] = Field(description="Spread of a factor on a player's week in each count, by label.")
    rate: dict[str, float] = Field(description="The same on each percentage's makes, by label.")
    game: dict[str, float] = Field(description="One game's spread around a player's average, as a share of it.")
    typical: dict[str, float] = Field(description="A rostered player's game: a count's average, a percentage's rate.")
    kept: dict[str, float] = Field(
        description="The share of a player's distance from the typical game that his weeks bore out."
    )
    correlation: dict[str, dict[str, float]] = Field(
        description="How each category's miss moves with each other's, summed over a roster's players."
    )
    loadings: dict[str, float] = Field(description="Each category's share in the one swing they move with.")


class OddsCheck(BaseModel):
    """How one set of spreads called the categories and weeks of a season played, in leagues dealt from it."""

    season: str
    model: OddsModel
    weeks: int
    categories: Calibration = Field(description="Each category of each matchup, bucketed a tenth apart.")
    matchups: Calibration = Field(description="Each matchup's week, a level week a half.")
