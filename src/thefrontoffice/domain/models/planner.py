"""Moves planned over several periods at once: which to make, when, and what to save a free one for.

Sport-neutral: a period is a gameweek or a fantasy week, a move a transfer or an add, a boost a chip.
A competition supplies what the search needs (`PlanInputs`) and the generic search (`application/planning.py`)
answers with the schedule worth most over the periods (`MovePlan`).
"""

from collections.abc import Set
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from thefrontoffice.domain.models.moves import MoveBudget


class PlanPeriod(BaseModel):
    """One period the plan covers, and what the roster as it stands expects in it."""

    period: int = Field(description="The league's own number for it: gameweek 15, week 9.")
    label: str = Field(description="How the league says it: 'GW15', 'Week 9'.")
    base: float = Field(description="What the best lineup of the roster as it stands expects in it, no move made.")


class PlanMove(BaseModel):
    """One move: who comes in and who goes."""

    move_id: str
    title: str = Field(description="'Wirtz for Cherki': who comes in, for whom.")
    add_id: str
    add_name: str
    drop_id: str
    drop_name: str


class CandidateMove(PlanMove):
    """A move the search may schedule, with what it adds each period it is held."""

    gains: list[float] = Field(
        description="What it adds over the roster as it stands in each period, `PlanInputs.periods` order, once made."
    )
    cost: int = Field(
        default=0,
        description="What it takes from `PlanInputs.funds`, in the league's money unit; negative frees some; 0 free.",
    )
    joins: str = Field(default="", description="The group the incoming player joins, where `room` caps one: his club.")
    leaves: str = Field(default="", description="The group the outgoing player leaves.")


class Boost(BaseModel):
    """A one-off power to play on one period: a chip."""

    name: str = Field(description="'Bench Boost', 'Wildcard'.")
    key: str = Field(
        default="",
        description="Which issue of it, where a league issues one twice a season: 'bboost:1-19'. Two issues are two "
        "boosts, each played once; empty reads as `name`.",
    )
    periods: list[int] = Field(description="The periods it can be played on, by `PlanPeriod.period`.")
    gains: list[float] = Field(
        default_factory=list,
        description="What playing it would add in each period, `PlanInputs.periods` order, the roster as it stands — "
        "those outside `periods` too, which its week is measured against; empty for one whose worth is in the moves "
        "it frees.",
    )
    frees_moves: bool = Field(
        default=False, description="Its period's moves cost nothing and leave the banked ones be: a Wildcard."
    )
    rebuilds: bool = Field(
        default=False,
        description="Its period is played by a roster picked whole for it and undone after, so no move is made in "
        "it and the banked ones are left be: a Free Hit. What that roster adds is its `gains`.",
    )
    later: int = Field(
        default=0,
        description="Periods it can still be played on after the plan's last: 0 for one that expires inside it, which "
        "is played or lost; one with some is played inside the plan only where it beats what keeping it is worth "
        "(`application.planning.threshold`).",
    )

    @property
    def id(self) -> str:
        """`key`, or `name` where the league issues it once."""
        return self.key or self.name


class MoveRenewal(BaseModel):
    """How the free moves come back each period."""

    per_period: int = Field(description="Free moves each new period adds: FPL's one, a weekly add limit.")
    cap: int | None = Field(default=None, description="The most that can be banked; None where there is no cap.")
    rolls: bool = Field(
        default=True, description="Whether a free move unused carries to the next period; false resets to `per_period`."
    )


@runtime_checkable
class Lineups(Protocol):
    """What a period expects with several moves made at once, the lineup re-picked with all of them.

    Moves scored one at a time add up wrong: two forwards bought for one place both count, and a chip is
    valued on a roster about to change. A competition that can re-pick its lineup scores the moves jointly.
    """

    def expected(self, k: int, moves: Set[str], boost: str) -> float:
        """What period `k` (`PlanInputs.periods` order) expects with `moves` (by `move_id`) made and `boost`
        (by `Boost.id`, empty for none) played, on the same footing as `PlanPeriod.base`."""
        ...


class PlanInputs(BaseModel):
    """What a competition hands the planner: the periods, the moves on offer, the allowance and the boosts."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    periods: list[PlanPeriod] = Field(default_factory=list)
    candidates: list[CandidateMove] = Field(default_factory=list)
    allowance: MoveBudget = Field(
        description="The moves rationed now: its `amount` is free in the first period, `hit` the cost of each past it "
        "(0 refuses one), `chip` a chip already played on the first period."
    )
    renewal: MoveRenewal
    boosts: list[Boost] = Field(default_factory=list)
    funds: int | None = Field(default=None, description="Money in the bank; None where moves cost nothing.")
    funds_label: str = Field(default="", description="`funds` as the league says it: '£0.8m'.")
    room: dict[str, int] = Field(
        default_factory=dict, description="Places left in each capped group (`CandidateMove.joins`): club → 1."
    )
    budget: list[MoveBudget] = Field(default_factory=list, description="The budget as the page shows it.")
    unit: str = Field(
        default="pts", description="What `base` and every gain count, as the page says it: 'pts', 'value'."
    )
    lineups: Lineups | None = Field(
        default=None,
        exclude=True,
        description="Scores a period's moves jointly; None adds up each move's `gains` and each boost's alone.",
    )


class PlanStep(BaseModel):
    """One period of a plan: the moves made in it, the allowance spent, the boost played, and what it expects."""

    period: int
    label: str
    moves: list[PlanMove] = Field(default_factory=list)
    free: int = Field(description="Free moves going into it.")
    hits: float = Field(default=0.0, description="What the moves past the free ones cost, in points.")
    boost: str = Field(default="", description="The boost played on it: 'Bench Boost'; empty for none.")
    expected: float = Field(description="What the period expects with the plan as made so far, hits taken off.")
    rolled: bool = Field(
        default=False,
        description="Whether a free move was kept for later: none made, one there to make, no boost, and free moves "
        "that carry over (`MoveRenewal.rolls`).",
    )


class PlanOption(BaseModel):
    """One schedule of moves over the periods, and what it gains over making none."""

    steps: list[PlanStep] = Field(default_factory=list)
    gain: float = Field(default=0.0, description="Points over the periods beyond the roster as it stands, hits off.")


class MovePlan(BaseModel):
    """The moves worth making over the periods ahead: the best schedule, making them all now, and the runners-up."""

    span: str = Field(default="", description="The periods covered: 'GW15–18'. Empty once none are left.")
    best: PlanOption = Field(default_factory=PlanOption)
    now: PlanOption | None = Field(
        default=None, description="Every move made in the first period and no boost: what 'transfer now' gains."
    )
    alternatives: list[PlanOption] = Field(default_factory=list, description="The next best schedules, best first.")
    budget: list[MoveBudget] = Field(default_factory=list)
    allowance: MoveBudget | None = Field(
        default=None, description="The moves the plan was rationed by (`PlanInputs.allowance`): transfers, or adds."
    )
    unit: str = Field(
        default="pts", description="What `expected` and `gain` count, as the page says it: 'pts', 'value'."
    )
    funds: str = Field(default="", description="Money in the bank, as the league says it; empty where moves cost none.")
