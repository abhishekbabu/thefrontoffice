"""A schedule grid: which clubs play when, and how hard, over the league's own lineup periods.

The question is the same in every sport — who plays in each period you set a
lineup for, against whom, and how soft that opponent is — and only the period
differs: a day where lineups are set daily, a week, a gameweek. So the grid is
rows of clubs, columns of periods, and in each cell the games that club plays
in that period: none (a bye, a blank), one, or two (a double). What else a row
says is a figure the league fills or leaves out.
"""

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.values import Stat, Tone


class GridStrength(BaseModel):
    """How hard one opponent is to face, against one position or against every one at once."""

    position: str = Field(default="", description="The position it is read against; empty for every one at once.")
    rank: int = Field(description="Lower is easier: 1 the softest defense, or the platform's own lowest difficulty.")
    scale: int = Field(description="The rank's hardest: the number of defenses ranked, or the platform's top rating.")
    detail: str = Field(default="", description="The rank in words, for a reader: '4th-most to RBs (24.1 a game)'.")
    tone: Tone = Field(
        default="neutral", description="Good in the easiest quarter of the scale, warning in the hardest."
    )


class GridGame(BaseModel):
    """One game a club plays in one period."""

    opponent: str = Field(description="The club it faces, as the grid's rows abbreviate clubs.")
    home: bool
    strength: list[GridStrength] = Field(
        default_factory=list,
        description="How hard the opponent is: against every position (empty `position`), and against each where read.",
    )


class GridPeriod(BaseModel):
    """One period a lineup is set for: a day, a week, a gameweek."""

    key: str = Field(description="Identifies it: an ISO day, a week's number.")
    label: str = Field(description="Its column heading, short: 'Mon 30', 'W15', 'GW16'.")
    title: str = Field(default="", description="Its full name, where the heading shortens it: 'Mon 30 Nov'.")
    mark: str = Field(
        default="", description="What the league marks it as, in a word: 'playoffs'. Empty for an ordinary period."
    )
    off: bool = Field(
        default=False, description="Fewer clubs play in it than in the grid's median period: a gap to stream into."
    )
    yours: int | None = Field(
        default=None, description="The games your lineup can start in it, where lineups are set by the period."
    )
    theirs: int | None = Field(default=None, description="Your opponent's, counted the same way.")
    open: int | None = Field(
        default=None,
        description="Slots your lineup leaves empty in it, where a pickup's game would start; None where not counted.",
    )
    fits: list[str] = Field(
        default_factory=list,
        description="The positions a pickup could start at in it: each a slot left open can take. Empty where none.",
    )
    facing: str = Field(
        default="", description="Your fantasy opponent in it, where the league's schedule says; empty where not."
    )
    against: dict[str, int] = Field(
        default_factory=dict,
        description="That opponent's rostered players on each club, by club; empty where `facing` is.",
    )


class GridRow(BaseModel):
    """One club across the grid's periods."""

    club: str
    yours: int = Field(default=0, description="Your rostered players on it.")
    theirs: int = Field(default=0, description="Your opponent's rostered players on it.")
    games: list[list[GridGame]] = Field(
        description="Its games in each of the grid's periods, in order: none a bye or blank, two a double."
    )
    figures: dict[str, int] = Field(
        default_factory=dict, description="Its value for each of the grid's `figures`, by the figure's label."
    )
    run: Stat | None = Field(
        default=None,
        description="Its run through the marked periods in a word ('easy', 'hard', 'mixed'), toned; None unmarked.",
    )


class GridFigure(BaseModel):
    """A per-club figure the grid carries, as a column."""

    label: str = Field(description="The column heading: 'B2B', 'Σ'.")
    hint: str = Field(description="What it counts, said on hover.")
    lower_is_better: bool = Field(default=False, description="Whether fewer is what a manager wants.")


class PositionGroup(BaseModel):
    """A lineup slot that takes several positions but not every one, as the league's slots read: G for PG and SG."""

    label: str = Field(description="The slot, as the league names it.")
    positions: list[str] = Field(description="The positions it takes, in the order a filter offers them.")


class ScheduleGrid(BaseModel):
    """Every club's games over the league's lineup periods, and how hard each is."""

    period: str = Field(description="What a column is, in the league's words: 'day', 'week', 'gameweek'.")
    periods: list[GridPeriod] = Field(default_factory=list)
    rows: list[GridRow] = Field(default_factory=list, description="Alphabetical by club.")
    figures: list[GridFigure] = Field(default_factory=list, description="The per-club figures every row carries.")
    positions: list[str] = Field(
        default_factory=list,
        description="The positions a game's strength is read against, in the order a filter offers them; empty "
        "where only every position at once is.",
    )
    groups: list[PositionGroup] = Field(
        default_factory=list,
        description="The league's slots that take several of `positions` but not all: a filter by one means its own.",
    )
    numbered: bool = Field(
        default=False, description="Whether a cell says its rank as a number, beside its tone and mark."
    )
    idle: str = Field(
        default="", description="What a club's period without a game is called: 'bye', 'blank'. Empty to say nothing."
    )
    note: str = Field(default="", description="Why the grid is not to be read as complete; empty for most.")
