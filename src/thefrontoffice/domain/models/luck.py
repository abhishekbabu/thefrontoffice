"""A season played, read for luck and lineups: was it you, the schedule, or who you started?

All-play is how a team would have done against every other team every week: it
measures a team without the schedule's draw, so a record ahead of it is luck.
Lineup efficiency is what your lineups scored against the best each could have
been from the same players on the same days, in starts where weeks are won on
categories and in points where they are won on points.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.matchup import ScoredCategory


@dataclass(frozen=True)
class TeamScore:
    """One team's week played: its points, or its total in each category."""

    team_id: str
    opponent: str = ""
    """The team it played that week; empty where it played nobody, or the league plays no head-to-heads."""
    points: float | None = None
    """What it scored, where a week is won on points; None where it is won on categories."""
    categories: Mapping[str, float] = field(default_factory=dict)
    """Its total in each category, by `ScoredCategory.name`; a category it has no figure in is left out."""


@dataclass(frozen=True)
class PlayedWeek:
    """Every team's score in one week of the regular season already settled."""

    week: int
    scores: tuple[TeamScore, ...]
    best: TeamScore | None = None
    """Your week re-scored had every lineup in it been the best one, where a week is won on categories and the
    provider can re-score it; None otherwise (on points it is read off the lineups themselves)."""
    healthy: TeamScore | None = None
    """Your week re-scored had nobody you rostered been out hurt (`SeasonResults.missed`), where the provider can
    read who was; your week as it stands where nobody was, and None where it cannot read it."""


class BenchedStart(BaseModel):
    """Starts or points your lineups left on the bench in one week, by one player."""

    week: int
    player_id: str
    player: str
    lost: float = Field(
        description="What starting him would have added, counted in the season's `LineupEfficiency.unit`."
    )
    times: int = Field(
        default=1, description="How many of the week's lineups left him out when he would have added: nights, or one."
    )
    day: date | None = Field(
        default=None, description="The day it happened, where the lineup is set by day and it was one day."
    )
    armband: bool = Field(
        default=False, description="The captaincy, not a place in the lineup: `player` is who should have worn it."
    )
    inferred: bool = Field(
        default=False,
        description="Who could start that week was inferred, not read: the platform kept no slots for it, and "
        "reading one the other way changes the best lineup.",
    )


@dataclass(frozen=True)
class LineupPeriod:
    """One lineup you set — a day's, or a week's — against the best you could have set from the same players."""

    week: int
    scored: float
    best: float
    benched: tuple[BenchedStart, ...] = ()
    """The players the best lineup started and yours did not, each with what he would have added."""
    inferred: bool = False
    """Whether who could start it was inferred rather than read (`BenchedStart.inferred`)."""


@dataclass(frozen=True)
class MissedGames:
    """One player you rostered, out hurt for games his club played in one week."""

    week: int
    player_id: str
    player: str
    missed: int
    """The games his club played while he was out hurt."""
    started: int
    """Of those, the games a healthy lineup would have started him over whoever did, or in a slot left empty."""
    lost: float = 0.0
    """What those starts would have added, in fantasy points, where a week is won on them; nought on categories."""


LineupUnit = Literal["starts", "pts"]
"""What a lineup is counted in: games started where weeks are won on categories, fantasy points where on points."""


@dataclass(frozen=True)
class SeasonResults:
    """The regular season so far, as a league provider reads it: every team's weeks, and your lineups."""

    mine: str
    """Your team's id."""
    names: Mapping[str, str]
    """Every team's name, by id."""
    weeks: tuple[PlayedWeek, ...]
    categories: tuple[ScoredCategory, ...] = ()
    """What a week is won on, where it is won on categories (only each `name` and `fewer_wins` read); empty where
    it is won on points."""
    lineups: tuple[LineupPeriod, ...] | None = None
    """Your lineups over the weeks, where the provider can read them; None where it cannot."""
    unit: LineupUnit = "pts"
    median: bool = False
    """Whether each week also plays the league's median: a second result, won by scoring in the top half."""
    missed: tuple[MissedGames, ...] | None = None
    """Who you rostered was out hurt, by week and player, each week's `PlayedWeek.healthy` re-scored from it; None
    where the provider cannot read who was."""


class WinLoss(BaseModel):
    """Wins, losses and ties."""

    wins: int = 0
    losses: int = 0
    ties: int = 0


class TeamLuck(BaseModel):
    """One team's season against its schedule and against everyone."""

    team_id: str
    name: str
    mine: bool = False
    record: WinLoss | None = Field(
        default=None,
        description="Its head-to-head record over the weeks counted; None where it plays no head-to-heads.",
    )
    all_play: WinLoss = Field(description="Its record had it played every other team every week counted.")
    expected_wins: float | None = Field(
        default=None, description="The wins its all-play rate earns over the weeks it played somebody, a tie half one."
    )
    luck: float | None = Field(
        default=None, description="Wins over `expected_wins`, a tie half one: above nought the schedule helped."
    )


class LineupEfficiency(BaseModel):
    """What your lineups got against the best they could have been."""

    unit: LineupUnit
    scored: float
    best: float
    share: float | None = Field(description="`scored` over `best`, 0 to 1; None where the best scored nothing.")
    categories: int | None = Field(
        default=None,
        description="Categories the best lineups would have won over the season that yours did not, net of any they "
        "would have lost; None where weeks are won on points or cannot be re-scored.",
    )


class LineupCost(BaseModel):
    """One week a different roster changed — the best lineups, or a healthy one: the categories it would have won,
    or the result."""

    week: int
    was: Literal["win", "loss", "tie"]
    could: Literal["win", "loss", "tie"] = Field(description="The week's result with the other roster.")
    categories: list[str] = Field(
        default_factory=list, description="The categories the other roster would have won that yours did not."
    )
    inferred: bool = Field(
        default=False, description="Whether any of the week's best lineups is inferred (`BenchedStart.inferred`)."
    )


class Absence(BaseModel):
    """One player you rostered, out hurt over the weeks counted."""

    player_id: str
    player: str
    missed: int = Field(description="The games his club played while he was out hurt.")
    started: int = Field(
        description="Of those, the games a healthy lineup would have started him over whoever did, or in a slot "
        "left empty."
    )
    lost: float | None = Field(
        default=None,
        description="What those starts would have added, in fantasy points; None where weeks are won on categories.",
    )


InjuryUnit = Literal["pts", "cats"]
"""What injuries cost is counted in: fantasy points where weeks are won on them, categories where on categories."""


class InjuryCost(BaseModel):
    """What players out hurt cost your weeks: each at his usual game, in the place of whoever started instead."""

    unit: InjuryUnit
    weeks: int = Field(description="How many weeks it counts: those you played somebody in.")
    lost: float = Field(
        description="What a healthy roster would have added a week, on average: points, or categories won net."
    )
    flipped: list[LineupCost] = Field(
        default_factory=list, description="The weeks a healthy roster would have turned: the result, better."
    )
    absences: list[Absence] = Field(
        default_factory=list, description="Who was out, the most games a healthy lineup would have started first."
    )


Fortune = Literal["lucky", "unlucky", "even"]


class SeasonLuck(BaseModel):
    """Luck and lineup efficiency over the regular season played so far."""

    weeks: int = Field(description="How many weeks it counts.")
    through: int | None = Field(default=None, description="The last week counted; None before any is settled.")
    fortune: Fortune | None = Field(
        default=None, description="What your luck adds up to; None where there is no head-to-head record to judge."
    )
    teams: list[TeamLuck] = Field(default_factory=list, description="Every team, luckiest first; yours is `mine`.")
    lineup: LineupEfficiency | None = Field(
        default=None, description="Your lineups against the best ones; None where they cannot be read."
    )
    benched: list[BenchedStart] = Field(
        default_factory=list, description="What your lineups left on the bench, by week and player, the most first."
    )
    costs: list[LineupCost] = Field(
        default_factory=list, description="The weeks the best lineups would have turned a category or the result."
    )
    injuries: InjuryCost | None = Field(
        default=None, description="What players out hurt cost your weeks; None where who was out cannot be read."
    )
