"""A category league's build: the categories a manager gives up, how the season so far reads against each, and
which set of them the roster already fits.

Keyed on the scoring format, never the sport: a build exists only where a week
is won category by category, and a points league has none. A build is a weight
on each category — nought for one punted, one for the rest — that every ranking
reading categories can take as an input, so "you're short in AST" becomes a
choice: chase it, or give it up.
"""

from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.league import Outcome, ScheduleRow
from thefrontoffice.domain.models.needs import TeamNeeds

MAX_PUNTED = 2
"""The most categories a build gives up: past two of nine, a week needs nearly every category left."""

PUNTABLE = 0.5
"""A category is worth punting only where you take it less often than not: one you win is never given up."""

FITS_SHOWN = 3
"""The builds a plan ranks: the best fit and two to weigh it against."""


class Build(BaseModel):
    """The categories given up: weighed at nought by every ranking that reads categories, the rest at one."""

    punted: list[str] = Field(
        default_factory=list, description="The categories given up, by the league's name for each, in its order."
    )

    def weight(self, name: str) -> float:
        """What `name` counts for under the build: nought where punted, one otherwise."""
        return 0.0 if name in self.punted else 1.0

    def within(self, categories: Sequence[str]) -> Build:
        """The build restricted to `categories`, in their order: a name the league no longer scores is dropped."""
        return Build(punted=[name for name in categories if name in self.punted])

    def needs(self, needs: TeamNeeds) -> TeamNeeds:
        """`needs` with the punted categories no longer counted as short: a need you gave up is not one to fill."""
        if not self.punted or needs.format != "categories":
            return needs
        return needs.model_copy(update={"weak": [name for name in needs.weak if name not in self.punted]})


class BuildFit(BaseModel):
    """How well the roster as it stands fits one build: the categories it takes a week among those it keeps."""

    punted: list[str] = Field(default_factory=list, description="The categories the build gives up; none for no punt.")
    wins: float = Field(description="Categories you expect to take a week among those kept.")
    kept: int = Field(description="The categories the build keeps: what `wins` is out of.")
    rate: float = Field(description="`wins` over `kept`: the share of the kept categories you take a week.")


def fits(chances: Mapping[str, float]) -> list[BuildFit]:
    """The builds the roster fits best, best first (`FITS_SHOWN`), from your chance of taking each category a week.

    A build punts at most `MAX_PUNTED` categories, each one you take less often than not (`PUNTABLE`), and is
    scored by the share of the categories it keeps that you take: a team already losing FG% and AST wins more of
    what is left, and that is the build it fits. No punt is always weighed, so a team winning everything is told
    to keep it all. A tie goes to the build giving up fewer.
    """
    if not chances:
        return []
    weak = [name for name, chance in chances.items() if chance < PUNTABLE]
    candidates = [list(punted) for size in range(MAX_PUNTED + 1) for punted in combinations(weak, size)]
    scored = [_fit(chances, punted) for punted in candidates if len(punted) < len(chances)]
    ranked = sorted(scored, key=lambda fit: (-round(fit.rate, 9), len(fit.punted)))
    return ranked[:FITS_SHOWN]


def _fit(chances: Mapping[str, float], punted: Sequence[str]) -> BuildFit:
    kept = [chance for name, chance in chances.items() if name not in punted]
    wins = sum(kept)
    return BuildFit(punted=list(punted), wins=wins, kept=len(kept), rate=wins / len(kept))


class ProfileWeek(BaseModel):
    """One settled week of your season, category by category."""

    week: int
    label: str = Field(description="What the league calls the week: 'Week 3'.")
    results: dict[str, Outcome] = Field(description="How each category ended for you, by name, in the league's order.")


class CategoryRecord(BaseModel):
    """One category over the season so far: the weeks you took it, lost it, and split it."""

    name: str
    won: int
    lost: int
    tied: int

    @property
    def chance(self) -> float:
        """The share of weeks you took it, a split counting half."""
        weeks = self.won + self.lost + self.tied
        return (self.won + self.tied / 2) / weeks if weeks else 0.0


class CategoryProfile(BaseModel):
    """Every settled week of your season against every category, and each category's record over them.

    The evidence for a build: losing FG% five weeks in six is punting it by accident. Empty in a points league,
    and before any week is settled.
    """

    weeks: list[ProfileWeek] = Field(default_factory=list, description="Each settled week, in order.")
    totals: list[CategoryRecord] = Field(
        default_factory=list, description="Each category over those weeks, in the league's order."
    )

    def chances(self) -> dict[str, float]:
        """Each category's share of weeks taken, by name: the season so far as a chance of taking it."""
        return {record.name: record.chance for record in self.totals}


def category_profile(season: Sequence[ScheduleRow]) -> CategoryProfile:
    """Your season's settled weeks (`ScheduleRow.categories`), category by category, with a record for each."""
    weeks = [
        ProfileWeek(week=row.week, label=row.label, results=dict(row.categories)) for row in season if row.categories
    ]
    names = list(dict.fromkeys(name for week in weeks for name in week.results))
    totals = [
        CategoryRecord(
            name=name,
            won=sum(1 for week in weeks if week.results.get(name) == "won"),
            lost=sum(1 for week in weeks if week.results.get(name) == "lost"),
            tied=sum(1 for week in weeks if week.results.get(name) == "drawn"),
        )
        for name in names
    ]
    return CategoryProfile(weeks=weeks, totals=totals)


ChancesFrom = Literal["forecast", "season"]
"""What a build's fit is read from: the regular-season weeks left, as their lineups project, or the season so far."""

BuildChangeKind = Literal["add", "sell", "drop", "buy"]
"""What a build changes for a player: a free agent to add, who ranks higher under it; one of yours to sell, whose
value rests on what it gives up — or, while the league takes no trades, to drop, where the best free agent under it
ranks above him; one of theirs to buy for him, in a trade priced under it."""


class BuildChange(BaseModel):
    """One player a build moves: a free agent who climbs the wire under it, one of yours whose value it drops, or
    one of theirs a trade of him brings in."""

    kind: BuildChangeKind
    player_id: str
    name: str
    places: int = Field(default=0, description="For an add, the places he climbs on the wire ranked by your needs.")
    categories: list[str] = Field(
        default_factory=list,
        description=(
            "For an add, the kept needs he helps, most first; to sell or drop, the punted categories his value rests "
            "on; to buy, the kept categories the trade lifts most."
        ),
    )
    team: str = Field(default="", description="For a buy, the team he would come from; empty otherwise.")
    team_id: str = Field(default="", description="That team's id, whose roster a kept buy is checked against.")
    gives: str = Field(default="", description="For a buy, who of yours the trade gives: the player to sell.")


class BuildPlan(BaseModel):
    """A category league's build: the one chosen, the builds the roster fits best, and what the chosen one changes.

    Empty in a points league: no categories, no build.
    """

    categories: list[str] = Field(
        default_factory=list, description="The league's categories, in its order: what a build can punt."
    )
    build: Build = Field(default_factory=Build, description="The build chosen for the league; none punted by default.")
    fits: list[BuildFit] = Field(default_factory=list, description="The builds the roster fits best, best first.")
    source: ChancesFrom = Field(default="forecast", description="What the fits are read from.")
    changes: list[BuildChange] = Field(
        default_factory=list, description="What the chosen build moves: adds first, then sells; none for no punt."
    )


class BuildBuys(BaseModel):
    """The trade a build points to: one of yours to sell for one of theirs, priced under it. Its own read, a trade
    search being seconds where the plan is not."""

    buys: list[BuildChange] = Field(
        default_factory=list, description="At most one; none for no punt, nobody to sell, or no trade worth offering."
    )
