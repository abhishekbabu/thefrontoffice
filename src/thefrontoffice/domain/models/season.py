"""What simulating the rest of a season takes and gives: records in, playoff odds, outlooks and trades out."""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.acceptance import Acceptance, PerceivedMarket
from thefrontoffice.domain.models.contest import Standing
from thefrontoffice.domain.models.values import Stat


@dataclass(frozen=True)
class TeamRecord:
    """One team's regular season so far: what is already banked."""

    team_id: str
    name: str
    wins: int
    losses: int
    ties: int
    points_for: float


@dataclass(frozen=True)
class TeamWeek:
    """How one team is expected to score in one week still to come."""

    team_id: str
    week: int
    mean: float
    spread: float
    """Standard deviation of a week's score around `mean`."""


@dataclass(frozen=True)
class Fixture:
    """One head-to-head matchup still to be played."""

    week: int
    home: str
    away: str
    chances: tuple[float, float] | None = None
    """The home side's chance of winning it and the away side's, a draw the rest, where a week is not
    two scores compared — one won on the most categories. None where the teams' `TeamWeek` scores decide it."""


@dataclass(frozen=True)
class SeasonInput:
    """The rest of a regular season, ready to simulate: records, fixtures, and each team's weekly scoring.

    Seeded by record, then points for — the tiebreak a league uses unless it says otherwise.
    """

    teams: tuple[TeamRecord, ...]
    fixtures: tuple[Fixture, ...]
    scoring: tuple[TeamWeek, ...]
    spots: int
    mine: str
    week: int
    """The week in progress: the one whose result the odds are split on."""
    strength_error: float = 0.0
    """How far a team's real strength may sit from its means, in points: one offset per
    team per simulated season, so a team that is better than it looks stays better all
    season rather than winning a week and losing the next."""
    chance_error: float = 0.0
    """The same doubt for weeks decided on `Fixture.chances`, which have no points to offset: how far a team's
    real strength may sit from what its chances say, in standard deviations of a week's chance read as a normal
    margin (probit). One offset per team per simulated season, raising every chance it has and lowering its
    opponents'."""
    chance_drift: float = 0.0
    """How much further that offset may wander each week after `week`, on the same scale, as a random walk:
    rosters, injuries and roles change more over twelve weeks than over one."""
    seed: int = 0


class TeamOdds(BaseModel):
    """One team's chance of reaching the playoffs."""

    team_id: str
    name: str
    playoffs: float


class PlayoffOdds(BaseModel):
    """The rest of the regular season played many times over."""

    spots: int
    teams: list[TeamOdds] = Field(default_factory=list)
    playoffs: float = Field(description="Your chance of a playoff place.")
    with_win: float | None = Field(default=None, description="Your chance if you win this week; None on a bye.")
    with_loss: float | None = Field(default=None, description="Your chance if you lose this week; None on a bye.")
    simulations: int
    weeks: dict[int, float] = Field(
        default_factory=dict,
        description="Your chance of winning each regular-season week still to play, by week; none on a bye.",
    )


class WeekAhead(BaseModel):
    """One coming week for your roster: what its best lineup projects, and what to do if that is short.

    Byes and injuries are known weeks out, and a week where several land at
    once is a loss that can be seen coming: this is where it is seen, while
    there is a waiver run or two to fix it.
    """

    week: int
    points: float = Field(description="Your best legal lineup's projection that week.")
    missing: list[str] = Field(
        default_factory=list, description="Regular starters who will not play that week, and why: 'Josh Allen (bye)'."
    )
    short_by: float = Field(description="How far the week falls below the usual one; negative where it is above.")
    short: bool = Field(description="Whether the week falls far enough below the usual to act on.")
    light: list[str] = Field(
        default_factory=list,
        description="Regulars with few games that week, where a week counts games: 'Jalen Brunson (2 games)'.",
    )
    heavy: bool = Field(
        default=False,
        description="Whether most clubs play four or more games that week: a stream brings more of them.",
    )
    provisional: bool = Field(
        default=False,
        description="Whether the league has days of that week still to schedule, so its games are a floor.",
    )
    fix: str = Field(default="", description="The pickup that closes most of the gap, and who to drop for him.")
    gain: float = Field(default=0.0, description="What that pickup adds to the week, in its competition's measure.")


class Opposition(BaseModel):
    """One match a club plays in a week to come, as a fixture grid cell reads it."""

    opponent: str = Field(description="The club faced, as a table spells it: 'ARS'.")
    home: bool
    difficulty: int = Field(description="The league's own 1-5 rating of the match for the club facing it; 5 hardest.")


class FixtureWeek(BaseModel):
    """One week of a player's run: no match is a blank, two a double."""

    week: int
    games: list[Opposition] = Field(default_factory=list)


class FixtureRun(BaseModel):
    """One player's matches over the weeks ahead, with why the row is worth a look."""

    player_id: str
    player: str
    detail: str = Field(default="", description="Position and club: 'MID · LIV'.")
    weeks: list[FixtureWeek] = Field(description="One per week the grid covers, in order, a blank included.")
    flags: list[str] = Field(
        default_factory=list,
        description="What earns the row its place, in words: 'blank GW14', 'double GW15', '3 hard', 'injured'.",
    )


class PlayoffPeriod(BaseModel):
    """One of the league's playoff periods still to play, for one player: his club's games in it and how soft."""

    label: str = Field(description="The period as the league names it: 'W15'.")
    games: int = Field(description="His club's games in it; nought is a bye.")
    detail: str = Field(default="", description="Whom they are against and how soft: '@ KC, 3rd-toughest'.")


class PlayoffRun(BaseModel):
    """One player's schedule over the league's playoff periods still to play: what a stash or a trade is for."""

    periods: list[PlayoffPeriod] = Field(description="Each playoff period left, soonest first.")
    games: int = Field(description="His club's games over them.")
    strength: float = Field(
        description=(
            "Those games against the usual run, each weighed by its opponent's softness at his position: 1 is a "
            "typical club's run, 1.1 a tenth more — more games, softer ones, or both."
        )
    )
    summary: str = Field(description="The run in a cell: '11 games · 9th-easiest', '9th-easiest · W15 bye'.")


class Outlook(BaseModel):
    """The next few weeks for your roster, soonest first, each measured against the same usual week."""

    usual: float | None = Field(
        default=None,
        description="What your best lineup projects in a typical one of these weeks. None once none are left.",
    )
    measure: Literal["proj", "games"] = Field(
        default="proj",
        description=(
            "What a week's `points` count: projected points, or the games the daily lineups can start "
            "where a week is won on how many games are played."
        ),
    )
    weeks: list[WeekAhead] = Field(default_factory=list)
    run_weeks: list[int] = Field(
        default_factory=list,
        description=(
            "The weeks a fixture grid covers, soonest first — where the competition projects its weeks "
            "ahead as fixtures rather than as lineups. Empty otherwise."
        ),
    )
    runs: list[FixtureRun] = Field(
        default_factory=list,
        description="The players whose run has something to act on — a blank, a double, a hard stretch, a doubt.",
    )
    clear: int = Field(default=0, description="Players on the roster whose run has nothing to flag, left off `runs`.")
    warnings: list[Stat] = Field(
        default_factory=list,
        description="Each week a blank or a double lands on the roster, naming who: 'GW14' — '3 blank: Saka, Rice, Raya'.",
    )


class CategoryFit(BaseModel):
    """What a trade does to one margin a categories week is won on, over the regular season left: how often you
    take it now, where that leaves it (`Contest`'s standings), and how far the trade moves it."""

    name: str = Field(description="As the league abbreviates it: 'PTS', 'FG%'.")
    before: float = Field(description="Your chance of taking it in a regular-season week left, without the trade.")
    standing: Standing = Field(description="Where `before` leaves it: yours, either way, or theirs.")
    change: float = Field(description="That chance with the trade, less without it.")


@dataclass(frozen=True)
class TradeOption:
    """One trade worth simulating: who moves, and how both teams score once it has.

    The provider proposes it, because which trades make sense is a question of
    lineups and positions; the season engine prices it, by playing the season
    out with these rows in place of the two teams' own.
    """

    team_id: str
    """The other side of the trade."""
    giving: tuple[str, ...]
    receiving: tuple[str, ...]
    """Who moves each way, by name."""
    points: float
    """Your starters' projected points a week, with the trade less without it."""
    their_points: float
    """The same for theirs, across every week left: what a manager still chasing a place weighs."""
    scoring: tuple[TeamWeek, ...]
    """Both teams' scoring in each week the trade changes, replacing their rows in the season."""
    playoff_points: float | None = None
    """Your starters' projected points a playoff week, with the trade less without it; None where
    the playoff weeks are not projected yet."""
    pickup: str = ""
    """The free agent who fills the roster spot a two-for-one frees, where one helps."""
    form: tuple[Stat, ...] = ()
    """The players in it whose own games move their price off their projection, and why."""
    fixtures: tuple[Fixture, ...] = ()
    """Both teams' fixtures in each week the trade changes, replacing theirs in the season, where a
    week is decided on `Fixture.chances` rather than on scores."""
    giving_ids: tuple[str, ...] = ()
    receiving_ids: tuple[str, ...] = ()
    """The same players by id, in the same order, for opening them."""
    fit: tuple[CategoryFit, ...] = ()
    """Each category a week is won on, as the trade moves your chance of taking it; none in a points league."""
    their_margins: tuple[tuple[str, float], ...] = ()
    """How the trade moves the other side in each margin it is won on, by name: its chance of taking a category a
    week, or its lineup's points a week at a position. Filled where a counter is pitched on its needs."""


TradeMeasure = Literal["points", "categories"]
"""What a trade's figures count: fantasy points, or the categories a side expects to win."""


@dataclass(frozen=True)
class TradeMarket:
    """The rest of the season, and the trades worth playing it out with."""

    season: SeasonInput
    options: tuple[TradeOption, ...]
    regular_weeks: int
    """The regular-season weeks a trade changes: those after this one, whose lineups are not yet set."""
    playoff_weeks: int
    """The playoff weeks projected, which a trade's `playoff_points` is a week of."""
    measure: TradeMeasure = "points"
    deadline: date | None = None
    """The last day the league takes a trade, where its settings name one."""
    least_their_gain: float | None = None
    """What a week the other side's lineup must gain for him to say yes, in `measure`; None for football's half-point."""
    least_total_gain: float | None = None
    """The least over the rest of the season a trade must add for you, in `measure`; None for football's three points."""
    perceived: PerceivedMarket | None = None
    """How the league's managers see its players, which says whether the other side would take a trade; None where
    the platform publishes no signal of it, and only weeks are read."""


class TradeIdea(BaseModel):
    """A trade worth offering, priced in what it does to the playoff race and to the playoffs themselves."""

    team_id: str
    team: str = Field(description="The manager to offer it to.")
    giving: list[str]
    receiving: list[str]
    giving_ids: list[str] = Field(
        default_factory=list, description="Who you give, by player id, in the order of `giving`: to open them."
    )
    receiving_ids: list[str] = Field(
        default_factory=list, description="Who you get, by player id, in the order of `receiving`."
    )
    playoffs: float = Field(description="Your chance of a playoff place with the trade made.")
    playoffs_change: float = Field(description="That chance less your chance without it.")
    their_playoffs_change: float = Field(description="The same for the other side: what you would hand a rival.")
    points: float = Field(
        description="Your starters' projected points a week over the regular season left, with the trade less without "
        "it — or, where `Trades.measure` is categories, the categories you expect to win a week."
    )
    their_points: float = Field(
        description="The same for theirs over every week left, which is the case for them saying yes."
    )
    playoff_points: float | None = Field(
        default=None, description="Your starters' projected points a playoff week, with the trade less without it."
    )
    total: float = Field(
        description="Your starters' expected points over the rest of the season, with the trade less without it: "
        "every regular-season week left, and each playoff week weighed by your chance of being in it."
    )
    their_playoffs: float = Field(
        default=0.0,
        description="Their chance of a playoff place before the trade: out of it, they have only worth to weigh.",
    )
    pickup: str = Field(
        default="",
        description="The free agent added to the roster spot a two-for-one frees, where not the list's shared one.",
    )
    form: list[Stat] = Field(
        default_factory=list,
        description="The players in it whose own games move their price off their projection, and why, "
        "each said on the first trade he is in.",
    )
    acceptance: Acceptance | None = Field(
        default=None,
        description="Whether the other side would take it: on the names each side gives, and on their weeks.",
    )


TradeRank = Literal["playoffs_change", "total"]
"""Which of a `TradeIdea`'s figures for you a list of them is ordered by."""


TradeClosure = Literal["deadline_passed", "season_over", "no_season"]
"""Why a league takes no trade now: its deadline is behind it, its regular season is played, or none is under way."""


class TradeWindow(BaseModel):
    """Whether a league takes trades now, why not where it does not, and its deadline where the league names one."""

    open: bool
    closed_because: TradeClosure | None = Field(default=None, description="Why it is closed; null while it is open.")
    deadline: date | None = Field(
        default=None, description="The last day the league takes a trade, where its settings name one and it is known."
    )

    @classmethod
    def reading(
        cls, *, deadline: date | None, deadline_passed: bool, season_under_way: bool, regular_season_over: bool
    ) -> TradeWindow:
        """The window from what a provider reads: a passed deadline is said first, as the reason a manager acts on."""
        closure: TradeClosure | None = (
            "deadline_passed"
            if deadline_passed
            else "no_season"
            if not season_under_way
            else "season_over"
            if regular_season_over
            else None
        )
        return cls(open=closure is None, closed_because=closure, deadline=deadline)


class Trades(BaseModel):
    """The trades worth offering, best first, with what most of them share said once rather than on each."""

    ideas: list[TradeIdea] = Field(default_factory=list)
    measure: TradeMeasure = Field(
        default="points",
        description="What each idea's figures for a lineup count: fantasy points, or expected categories won.",
    )
    window: TradeWindow = Field(
        default_factory=lambda: TradeWindow(open=True),
        description="Whether the league takes trades now, and its deadline: none are listed while it is closed.",
    )
    ranked_by: TradeRank = Field(
        default="playoffs_change",
        description="The figure on each idea the list is ordered by: your playoff chance, or once that is "
        "safe, your starters' expected points over the rest of the season.",
    )
    pickup: str = Field(
        default="",
        description="The free agent most of the two-for-ones would add to the spot they free; an idea "
        "names its own pickup only where it is someone else.",
    )
    punted: list[str] = Field(
        default_factory=list,
        description="The categories the league's build punts, which your side was measured without; none for no build.",
    )


class Offer(BaseModel):
    """A trade somebody offered you, by player id: who you would give, who you would get, and from whom."""

    team_id: str = Field(description="The team offering it.")
    giving_ids: list[str] = Field(description="Your players it asks for.")
    receiving_ids: list[str] = Field(description="Their players it gives you.")


OfferCall = Literal["accept", "close", "decline"]
"""What to do with an offer: take it, weigh it — it moves nothing worth a trade either way — or turn it down."""


class OfferVerdict(BaseModel):
    """An offer priced as a trade worth offering is: what it does to your playoff race and your weeks, and the call."""

    call: OfferCall
    idea: TradeIdea = Field(description="The offer priced: its figures for you and for them.")
    measure: TradeMeasure = "points"
    decided_by: TradeRank = Field(
        default="playoffs_change",
        description="The figure the call reads: your playoff chance, or once that is safe, your expected points "
        "over the rest of the season.",
    )
    fit: list[CategoryFit] = Field(
        default_factory=list,
        description="Each category a week is won on, weakest first, as the offer moves your chance of taking it; "
        "empty in a points league.",
    )
    untouchable: list[str] = Field(
        default_factory=list, description="Players it asks for whom you marked untouchable, by name."
    )
    punted: list[str] = Field(
        default_factory=list,
        description="The categories the league's build punts, which your side was measured without; none for no build.",
    )


class Counter(BaseModel):
    """A counter to an offer received: the trade priced, and why the other side might take it."""

    idea: TradeIdea
    pitch: list[str] = Field(
        default_factory=list,
        description="What it does for the other side, from its needs: the weak margins it lifts, the spot it frees.",
    )


class Counters(BaseModel):
    """The counters worth sending back, best first, priced as the trades worth offering are."""

    counters: list[Counter] = Field(default_factory=list)
    measure: TradeMeasure = "points"
    ranked_by: TradeRank = "playoffs_change"
    punted: list[str] = Field(
        default_factory=list,
        description="The categories the league's build punts, which your side was measured without; none for no build.",
    )


class ShopTarget(BaseModel):
    """One trade giving the player shopped: who you would get, from whom, and the call on it as an offer."""

    call: OfferCall = Field(description="The call this trade would get as an offer received: accept, close, decline.")
    idea: TradeIdea
    fit: list[CategoryFit] = Field(
        default_factory=list,
        description="Each category a week is won on, weakest first, as the trade moves your chance of taking it; "
        "empty in a points league.",
    )
    pitch: list[str] = Field(
        default_factory=list,
        description="What it does for the other side, from its needs: the weak margins it lifts, the spot it frees.",
    )


class Shopping(BaseModel):
    """Where one of your players could go: the trades giving him, accepts first, each priced as an offer is."""

    player_id: str
    player: str = Field(default="", description="His name, as the trades list him; empty where none was found.")
    targets: list[ShopTarget] = Field(default_factory=list)
    measure: TradeMeasure = "points"
    ranked_by: TradeRank = "playoffs_change"
    untouchable: bool = Field(default=False, description="Whether you marked him untouchable: never shopped.")
    punted: list[str] = Field(
        default_factory=list,
        description="The categories the league's build punts, which your side was measured without; none for no build.",
    )
