"""The playoff race in plain terms: what this week's results do to each team's place.

Clinching and elimination are settled mathematically, not simulated: a team has
clinched a place once no way the season can still go leaves it out, and is
eliminated once none puts it in. A week's head-to-heads are what a manager
watches, so each team's place is said as the results this week that settle it —
"clinches with a win, or a loss and Hoops losing" — and the season's simulation
says how likely those results are.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.season import Fixture, TeamRecord


@dataclass(frozen=True)
class Race:
    """What the race is decided on: the table so far, the head-to-heads left, and how many places there are.

    Every head-to-head counts as the table counts it: `per_fixture` results shared
    between its two sides (one for a week won outright, nine where each of nine
    categories counts), a tie half of one to each.
    """

    teams: tuple[TeamRecord, ...]
    fixtures: tuple[Fixture, ...]
    """This week's head-to-heads and every regular-season week's after it; a playoff week is not in the race."""
    spots: int
    """Playoff places."""
    mine: str
    week: int
    """The week being played: the one whose results the scenarios are said in."""
    byes: int = 0
    """Places that skip the first playoff round; none where the bracket has no byes."""
    per_fixture: int = 1
    """Results one head-to-head hands out: one where a week is won outright, one per category where each counts."""
    draws: bool = False
    """Whether a head-to-head can end level, splitting its results: a category week can, a points week all but never."""
    tiebreak: str = "tiebreak"
    """What settles a level record, as the league names it: 'points'. A place that hinges on it is said 'on points'."""


RaceTarget = Literal["playoffs", "bye", "first"]
"""What a team races for: a playoff place, a first-round bye, the first seed."""

RaceWay = Literal["clinches", "eliminated"]

RaceStatus = Literal["clinched", "eliminated", "live", "open"]
"""Where a team's playoff place stands this week: clinched, out of reach, settled by this week's results one way or
another, or none of those."""


class RaceResult(BaseModel):
    """One head-to-head this week going one way, said from one side: 'Hoops losing'."""

    team_id: str
    team: str
    wins: bool = Field(description="Whether the side named wins it; false where it loses.")
    mine: bool = Field(default=False, description="Whether the side named is the team the scenario is for.")


class RaceCondition(BaseModel):
    """This week's results that settle it, all of them together; none where nothing this week can stop it."""

    results: list[RaceResult] = Field(default_factory=list)
    tiebreak: bool = Field(
        default=False,
        description="Whether it then holds only on the tiebreak: level on record with a rival, settled by `tiebreak`.",
    )
    chance: float | None = Field(
        default=None, description="How often the season's simulation has this week go this way; None where none ran."
    )


class RaceScenario(BaseModel):
    """One way one team's race can be settled this week: any of its conditions does it."""

    target: RaceTarget
    way: RaceWay
    conditions: list[RaceCondition] = Field(description="Any one settles it; a condition with no results already has.")
    said: str = Field(default="", description="It in words, every condition: 'Clinches a bye with a win, or ...'.")
    chance: float | None = Field(
        default=None, description="How often the season's simulation settles it this week; None where none ran."
    )

    @property
    def settled(self) -> bool:
        """Whether it holds whatever this week brings."""
        return any(not condition.results and not condition.tiebreak for condition in self.conditions)


class RaceTeam(BaseModel):
    """One team's race: where it stands for each place, and the line that says it."""

    team_id: str
    name: str
    record: str
    mine: bool = False
    line: str = Field(description="The race in a line: 'Clinches with a win, or a loss and Hoops losing'.")
    live: bool = Field(description="Whether this week's results can settle anything for it not settled already.")
    status: RaceStatus = Field(description="Where its playoff place stands: clinched, out, live this week, or open.")
    playoffs: float | None = Field(
        default=None, description="Its chance of a playoff place, from the season's simulation; None where none ran."
    )
    scenarios: list[RaceScenario] = Field(
        default_factory=list, description="Every place it can clinch or lose this week, or already has: playoffs first."
    )


class PlayoffRace(BaseModel):
    """Every team's playoff race this week, in table order."""

    week: int
    spots: int
    byes: int = 0
    tiebreak: str = Field(description="What settles a level record, as the league names it: 'points'.")
    final: bool = Field(description="Whether this is the regular season's last week.")
    with_win: float | None = Field(
        default=None, description="Your playoff chance if you win this week, from the simulation; None without one."
    )
    with_loss: float | None = Field(default=None, description="The same if you lose.")
    teams: list[RaceTeam] = Field(default_factory=list)
