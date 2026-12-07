"""The league's season: the schedule, standings, the week's matches and recent moves."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.activity import ActivityRow
from thefrontoffice.domain.models.players import PlayerRef
from thefrontoffice.domain.models.season import FixtureRun
from thefrontoffice.domain.models.values import Stat, Tone

Outcome = Literal["won", "lost", "drawn"]


def outcome(mine: float, theirs: float) -> Outcome:
    """How a played matchup ended for the side scoring `mine`."""
    return "won" if mine > theirs else "lost" if mine < theirs else "drawn"


def record(wins: int, losses: int, ties: int = 0) -> str:
    """A head-to-head season as it is said: '4-2', and '4-2-1' only where there was a tie."""
    base = f"{wins}-{losses}"
    return f"{base}-{ties}" if ties else base


class ScheduleRow(BaseModel):
    """One week of your own season, played or still to come."""

    label: str = Field(description="What the league calls the week: 'Week 3', 'GW 12'.")
    week: int = Field(default=0, description="Its number in the season, as a simulated season numbers it.")
    date: str = Field(default="", description="When it is played, in the reader's words: 'Sep 14', 'Sat 13 Sep'.")
    opponent: str = Field(default="", description="Who you play. Empty on a bye, which is not an opponent named 'bye'.")
    detail: str = Field(default="", description="Their record, or however the league identifies them.")
    result: str = Field(
        default="",
        description="The score once it is played, the score so far while it is, and nothing before that.",
    )
    outcome: Outcome | None = Field(
        default=None, description="How it ended, once it has; None before, and while it is being played."
    )
    is_current: bool = False
    """The week in progress, so a long table can say where you are in it."""
    marks: list[str] = Field(
        default_factory=list,
        description="What else falls in the week, in the league's words: 'Trade deadline'. Empty for most.",
    )
    playoffs: bool = False
    """A bracket week rather than the regular season, so the two can be read apart."""
    win: float | None = Field(
        default=None,
        description=(
            "Your chance of winning it, for a week not yet decided in a simulated season: the week's own "
            "forecast for the week being played, the season's simulation for those after it. None otherwise."
        ),
    )


class TeamRef(BaseModel):
    """One team in the league, addressable so its roster can be opened."""

    team_id: str = Field(description="Identifier this platform uses for a team, roster or entry.")
    name: str
    detail: str = Field(default="", description="Record, manager, or however the league identifies them.")
    url: str = Field(default="", description="This team on its own platform, where there is such a page.")
    is_mine: bool = False


class StandingRow(BaseModel):
    """One team in the league table."""

    rank: int
    name: str
    detail: str = Field(default="", description="Manager, or however the league identifies the entry.")
    record: str = Field(default="", description="In the league's own terms: '3-1', '2W 1D 1L'.")
    points: str = Field(default="", description="What the table is actually sorted on.")
    team_id: str = Field(
        default="",
        description="Addresses this team's roster. Empty where the platform cannot serve one.",
    )
    playoffs: str = Field(
        default="", description="Chance of a playoff place, formatted. Empty where the season is not simulated."
    )
    points_against: str = Field(default="", description="Points scored against, formatted; empty where none.")
    waiver_budget: str = Field(default="", description="Waiver budget left, formatted: '$73'. Empty where none.")
    waiver_order: str = Field(default="", description="Place in the waiver order: '3'. Empty where none.")
    is_mine: bool = False
    """Yours, so a fourteen-team table does not have to be read to find it."""


class Match(BaseModel):
    """One real-world game behind a fantasy week.

    Distinct from a fantasy fixture: this is two actual clubs, on a date, and
    it is what a projection is a projection *about*.
    """

    label: str = Field(default="", description="When it kicks off, already formatted.")
    home: str
    away: str
    detail: str = Field(default="", description="Difficulty, status, or whatever that competition reads off a fixture.")
    tone: Tone = "neutral"
    home_score: int | None = Field(default=None, description="Points on the board once it has kicked off.")
    away_score: int | None = None
    kickoff: datetime | None = Field(
        default=None, description="When it starts, in UTC, for the page to show in the viewer's own zone."
    )
    yours: list[PlayerRef] = Field(
        default_factory=list, description="Your players in this game, starters first. Empty where you have none."
    )
    theirs: list[PlayerRef] = Field(
        default_factory=list, description="Your opponent's players in this game, starters first; empty where none."
    )


class LineupDay(BaseModel):
    """One day of a week where lineups are set a day at a time: how many games each side's lineup can start on it."""

    label: str = Field(description="The day, already formatted, as the games' own labels give it.")
    day: date = Field(description="The day itself, so two days can be told apart as consecutive.")
    games: int = Field(default=0, description="Real games that day; 0 for a day inside the week with none.")
    yours: int = Field(
        description=(
            "Your players who can play that day — none in an injured slot or ruled out for it — as many as your "
            "lineup's slots seat."
        )
    )
    theirs: int = Field(description="Your opponent's, counted the same way.")
    open: int = Field(
        default=0,
        description=(
            "Scoring slots your lineup leaves empty that day, where a pickup's game would start; none on a day "
            "already played."
        ),
    )
    fits: list[str] = Field(
        default_factory=list,
        description=(
            "The positions a pickup could start at that day: each whose player your lineup would seat one more "
            "with, by the league's slots. None on a day already played."
        ),
    )


class ClubDefense(BaseModel):
    """How soft one club's defense is against one position."""

    position: str
    defense: str = Field(description="What it gives up to the position, against the rest, in words.")
    tone: Tone = Field(
        default="neutral",
        description="Good for a defense in the softest quarter at the position, a warning in the toughest.",
    )


class PositionGroup(BaseModel):
    """A lineup slot that takes several positions but not every one, as the league's slots read: G for PG and SG."""

    label: str = Field(description="The slot, as the league names it.")
    positions: list[str] = Field(description="The positions it takes, in the order a filter offers them.")


class ClubWeek(BaseModel):
    """One club in a week where lineups are set a day at a time: whose players it carries, and how soft it plays."""

    club: str = Field(description="As the week's games abbreviate it.")
    yours: int = Field(default=0, description="Your rostered players on it.")
    theirs: int = Field(default=0, description="Your opponent's rostered players on it.")
    defense: str = Field(
        default="",
        description="How much it gives up, against the rest, in words: '4th-softest of 30'. Empty where unread.",
    )
    tone: Tone = Field(
        default="neutral",
        description="Good for a defense in the softest quarter to play against, a warning in the toughest.",
    )
    by_position: list[ClubDefense] = Field(
        default_factory=list, description="Its defense against each position on its own, where read; empty where not."
    )


class Slate(BaseModel):
    """The real games one fantasy week is made of, and the clubs with none in it."""

    games: list[Match] = Field(default_factory=list, description="In kickoff order.")
    byes: list[str] = Field(
        default_factory=list,
        description="Clubs with no game that week, alphabetical; empty where every club plays, or none has played yet.",
    )
    note: str = Field(
        default="",
        description="One line on the slate as a whole, where it is not to be read as complete; empty for most.",
    )
    lineup: list[FixtureRun] = Field(
        default_factory=list,
        description=(
            "Your starters' matches that week, one week each, hardest first, where the competition rates its "
            "fixtures; empty elsewhere."
        ),
    )
    days: list[LineupDay] = Field(
        default_factory=list,
        description=(
            "Each day of the week with games, in order, and the games each side's lineup can start on it, where "
            "lineups are set a day at a time; empty elsewhere."
        ),
    )
    positions: list[str] = Field(
        default_factory=list,
        description="The positions a day's `fits` is read for, in the order a filter offers them; empty with no days.",
    )
    groups: list[PositionGroup] = Field(
        default_factory=list,
        description="The league's slots that take several of `positions` but not all: a filter by one means its own.",
    )
    clubs: list[ClubWeek] = Field(
        default_factory=list,
        description="Every club playing that week, alphabetical, where lineups are set a day at a time; empty elsewhere.",
    )


class LeagueSchedule(BaseModel):
    """The league beyond this week: where the season goes, and where you sit.

    Every section is optional because the platforms genuinely differ — a
    classic FPL league has a table and no head-to-head season, and FPL has no
    transaction feed at all. An empty section renders as nothing rather than as
    an empty promise.
    """

    headline: list[Stat] = Field(
        default_factory=list, description="Your season in figures: record, place, points, playoff chance."
    )
    season: list[ScheduleRow] = Field(default_factory=list)
    standings: list[StandingRow] = Field(default_factory=list)
    matches: list[Match] = Field(default_factory=list)
    activity: list[ActivityRow] = Field(default_factory=list)
