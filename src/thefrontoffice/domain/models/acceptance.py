"""Whether the other side would take a trade: what its manager sees, not only what a simulation says.

A simulation prices a trade by what it does to two lineups' weeks; a manager
prices it by names — where each player went in drafts, how the platform ranks
him, how his season reads — and says no to giving a bigger name for a smaller
one whatever his weeks gain. So a trade's acceptance is read two ways, and is
the worse of them:

- **Names.** Each player's perceived rank (`PerceivedMarket.ranks`) becomes a
  price that falls by the same share every so many places down the pool. A side
  is its best player's price and a share of the rest's: two lesser players are
  not a star. How fast a price falls and what depth adds are a `PriceCurve`,
  fitted on the trades managers made. What they give up beyond what they get is
  weighed against the widest gap the league's own completed trades crossed,
  each priced on the ranks of its own day.
- **Weeks.** A manager still chasing a playoff place weighs what his lineup
  gains over every week left, and his playoff chance; one out of it has only
  names left to weigh.
"""

import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from pydantic import BaseModel, Field

Likelihood = Literal["likely", "maybe", "long_shot"]
"""How likely the other side is to say yes: on names and weeks alike; one of them short; or past what anyone takes."""

LIKELIHOODS: tuple[Likelihood, ...] = ("likely", "maybe", "long_shot")
"""Most likely first: a list ranked on acceptance sorts by the index."""

PRICE_SPREAD = 4.0
"""A name's price falls by e every quarter of the players rostered across the league: in ten teams of thirteen, the
1st name is worth twice the 23rd and ten times the 75th — about how an auction prices a draft. The curve used where
too few trades have been made to fit one (`PriceCurve`)."""

DEPTH_SHARE = 0.5
"""What each player past a side's best adds of his own price: two quarters are not a dollar, and the side taking
one for two frees a roster spot. Where too few trades have been made to fit it."""

DEFAULT_GAP = 0.3
"""The widest gap in price a manager gives up where the league has no completed trade to read it from: a 25th name
for a 60th in ten teams of thirteen, about the widest a league read here has accepted."""

LEAST_GAP = 0.15
"""The narrowest tolerance a league's trades set: a league of even swaps still takes a name a round or two apart."""

MOST_GAP = 0.45
"""The widest: one lopsided trade — a fire sale, a favour — is not the going rate."""

ODDS_GIVEN = 0.03
"""Their playoff chance lost worth saying beside a lineup that does not gain: three points. Not a step of its own:
the chance a manager hands a rival is what a simulation sees, not what he does."""

TOP_STEP = 10
"""Ranks are said to the next ten up: 'a top-10 name for a top-60'."""

Moves = tuple[tuple[str, ...], tuple[str, ...]]
"""A trade's two sides by player id, each what one team gave."""


FORM_RATIO = 1.5
"""How far his recent form must sit from his name before a manager prices the form, as a ratio of places: 40th
lately for a 60th name, not 45th — a month that tells a different story than the draft and the platform's rank."""

FORM_PULL = 0.25
"""How far a manager moves a name toward its form once it is that far off, on a log scale of places: a quarter —
reputation still counts, and most at the top, where a star in a cold month is still a star."""

YOUNG = 23
"""The age to and under which a riser is bought on what he is becoming."""

OLD = 32
"""The age from which a veteran is sold on what he was."""

AGE_PULL = 0.15
"""How far age moves a name: a young riser 15% of his place up the pool, an ageing veteran as far down."""

LEAST_AVAILABLE = 0.25
"""The least of his price an injured name keeps, however long he is out: he still comes back for the playoffs."""

NEED_CREDIT = 0.05
"""What a gap in names shrinks by for each of their weak margins a player they get fills, a category or a
position: a manager pays for a fit."""

MOST_NEEDS = 2
"""The most needs credited: a player does not fill a whole roster."""


INJURY_CUT = 1.0
"""How much of an injured name's price the weeks he is out cut, as a share of the weeks left: all of it, a name out
half the weeks left priced at half."""


@dataclass(frozen=True)
class FactorWeights:
    """How far a manager moves a name for what he weighs beside it: form, age, an injury, a need filled. Fitted on the
    trades managers made and turned down (`application.weighting.fit_weights`) where that predicts held-out trades
    better than the hand-set values; the hand-set values otherwise."""

    form_pull: float = FORM_PULL
    """How far a name moves toward its form, once that is `FORM_RATIO` off, on a log scale of places."""

    age_pull: float = AGE_PULL
    """How far age moves a name, as a share of his place: up for the young, down for the old."""

    injury: float = INJURY_CUT
    """How much of his price the weeks he is out cut, as a share of the weeks left (`LEAST_AVAILABLE` the floor)."""

    need_credit: float = NEED_CREDIT
    """What a gap shrinks by for each of their weak margins filled."""

    trades: int = 0
    """The completed trades the fit read, across every league and season."""

    refused: int = 0
    """The offers it read that were turned down or let expire."""

    fitted: bool = False
    """Whether the fit beat the hand-set values on held-out trades, and so stands."""

    held_out: float | None = None
    """How the fitted weights scored on trades each left out of its fit: the share of plausible alternatives each
    real trade reads more even than, and of refused offers read as past what they take. None where nothing was fit."""

    by_hand: float | None = None
    """How the hand-set values scored on the same trades."""

    held_out_range: tuple[float, float] | None = None
    """How far `held_out` could move on other draws of the same evidence, low then high: the middle nine tenths of a
    bootstrap (`application.weighting.interval`). None where nothing was fit."""

    by_hand_range: tuple[float, float] | None = None
    """The same of `by_hand`, over the same draws."""

    @property
    def reason(self) -> str:
        """Where the weights came from, for the tooltip's last line: fitted and how they beat the hand-set ones, or
        why the hand-set ones stand; each score with its range, and the trades and offers it rests on."""
        if self.held_out is not None and self.by_hand is not None:
            fit, hand = _scored(self.held_out, self.held_out_range), _scored(self.by_hand, self.by_hand_range)
            offers = f" and {self.refused} offers" if self.refused else ""
            scored = f"{fit} vs {hand} by hand, held out on {self.trades} trades{offers}"
            return f"weights fit: {scored}" if self.fitted else f"weights set by hand: a fit scored {scored}"
        if not self.trades and not self.refused:
            return "weights set by hand: no trades to fit them on"
        return f"weights set by hand: {self.trades} trades too few to fit"


def _scored(score: float, spread: tuple[float, float] | None) -> str:
    """'55% (41–68%)': a held-out score with its range, where one was drawn."""
    return f"{score:.0%} ({spread[0]:.0%}–{spread[1]:.0%})" if spread else f"{score:.0%}"


DEFAULT_WEIGHTS = FactorWeights()


@dataclass(frozen=True)
class PriceCurve:
    """How a name's price falls down the pool, and what depth adds to a side: fitted on the trades managers made
    (`application.pricing.fit_curve`), or the hand-set default where too few were made to fit it on."""

    spread: float = PRICE_SPREAD
    """How fast a price falls: by e every 1/`spread` of the players rostered."""

    depth: float = DEPTH_SHARE
    """What each player past a side's best adds of his own price."""

    trades: int = 0
    """The completed trades it was read from, across every league that prices names."""

    leagues: int = 0
    """The leagues those trades were made in."""

    fitted: bool = False
    """Whether the trades were enough to fit it; else the hand-set default stands."""

    weights: FactorWeights = DEFAULT_WEIGHTS
    """How far a manager moves a name for what he weighs beside it, fitted alongside the curve."""

    @property
    def reason(self) -> str:
        """Where the curve came from, for the tooltip: what it was fit on, or why it was not."""
        if self.fitted:
            return f"prices fit on {self.trades} trades in {self.leagues} league{'s' if self.leagues != 1 else ''}"
        if not self.trades:
            return "prices set by hand: no trades to fit them on"
        return f"prices set by hand: {self.trades} trades too few to fit"


DEFAULT_CURVE = PriceCurve()


@dataclass(frozen=True)
class NameFactors:
    """What a manager weighs beside a player's name — why he would take a smaller one for a bigger: the bigger out
    hurt, past his best, or cold; the smaller young, hot, or what his roster is short of."""

    name: str = ""
    """His short name, for saying why."""

    out_weeks: float = 0.0
    """The weeks left he is expected to miss: by the return the injury report gives, or every week left where he
    sits in an injured slot with none."""

    inferred: bool = False
    """Whether `out_weeks` is inferred from the games he missed while his club played, not read off any report: what
    a past day can still say of an injury nobody kept."""

    form_rank: float | None = None
    """Where his recent form places him in the pool, 1 the first; None without enough of it."""

    age: int | None = None

    fills: frozenset[str] = frozenset()
    """The margins — categories, or positions in a points league — he gives well above the pool's average in."""


def side_price(ranks: Sequence[float], rostered: int, curve: PriceCurve = DEFAULT_CURVE) -> float:
    """A side's price from its players' perceived ranks: its best player's, and `curve.depth` of each other's, each
    falling by e every `curve.spread`th of the players rostered."""
    return combined([math.exp(-curve.spread * max(r - 1.0, 0.0) / max(rostered, 1)) for r in ranks], curve.depth)


def name_price(rank: float, found: NameFactors, *, rostered: int, weeks_left: int, curve: PriceCurve) -> float:
    """What a name ranked `rank` is worth to a manager: 1 for the first in the pool, falling by e every
    `curve.spread`th of the players rostered, moved toward his form and for his age, and cut for the weeks of
    `weeks_left` he is out, each as far as `curve.weights` says."""
    weights = curve.weights
    if found.form_rank is not None and _off_form(found, rank):
        rank = math.exp(math.log(rank) + weights.form_pull * (math.log(found.form_rank) - math.log(rank)))
    if found.age is not None and found.age <= YOUNG:
        rank *= 1 - weights.age_pull
    elif found.age is not None and found.age >= OLD:
        rank *= 1 + weights.age_pull
    share = 1.0
    if weeks_left and found.out_weeks > 0:
        share = max(1 - weights.injury * found.out_weeks / weeks_left, LEAST_AVAILABLE)
    return share * math.exp(-curve.spread * max(rank - 1.0, 0.0) / max(rostered, 1))


def combined(prices: Sequence[float], depth: float) -> float:
    """A side's price from its players' own: the best, and `depth` of each other's."""
    ordered = sorted(prices, reverse=True)
    return ordered[0] + depth * sum(ordered[1:]) if ordered else 0.0


Refusal = Literal["declined", "countered", "withdrawn", "expired", "vetoed", "unknown"]
"""How an offer went without going through: turned down; answered with another; taken back by the team offering
it; lapsed — the deadline passed, or a player in it moved elsewhere; approved by its two managers and vetoed by the
league; or gone without the platform saying which of the first three."""

REFUSAL_WEIGHT: Mapping[Refusal, float] = {
    "declined": 1.0,
    "countered": 0.5,
    "unknown": 0.5,
    "withdrawn": 0.0,
    "expired": 0.0,
    "vetoed": 0.0,
}
"""How much each kind of offer gone counts against the gap it crossed, a trade made counting 1:

- declined, fully: the side offered it said what it costs is too much.
- countered, half: it said no to these terms, but wants a trade near them — the gap was close to what it takes.
- unknown, half: declined or withdrawn, the platform does not say which; a withdrawal says nothing of the price.
- withdrawn, expired and vetoed, not at all: nobody refused the price; the side offering changed its mind, time
  or a roster move ran out, or both managers took it and the league did not.
"""


@dataclass(frozen=True)
class PastTrade:
    """A trade the league's managers made or turned down, as it stood on its day: what the weights a manager moves a
    name by are fit on (`application.weighting`)."""

    sides: Moves
    """Each side as one team gave it, or offered to."""

    teams: tuple[str, str]
    """The team giving each side; for an offer turned down, the one that made it first."""

    ranks: Mapping[str, float]
    """Each player's perceived rank that day, both rosters' where they were read, by id."""

    factors: Mapping[str, NameFactors] = field(default_factory=dict)
    """What a manager weighed beside each name that day; a player missing has his name alone."""

    rosters: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())
    """Both teams' rosters that day, in the order of `teams`: the trades they could have made instead. Empty where
    they were not read, and the trade then counts only toward the curve."""

    weeks_left: int = 0
    """The weeks left to play that day."""

    needs: Mapping[str, frozenset[str]] = field(default_factory=dict)
    """Each of the two teams' weakest margins, by team id."""

    accepted: bool = True
    """Whether it went through; False for an offer that went without going through (`refusal` says how)."""

    refusal: Refusal | None = None
    """How an offer that did not go through went, where it did not; None for a trade made."""

    @property
    def weight(self) -> float:
        """How much it counts in the weights' fit: a trade made fully, an offer by how plainly it was refused
        (`REFUSAL_WEIGHT`)."""
        return 1.0 if self.refusal is None else REFUSAL_WEIGHT[self.refusal]


@dataclass(frozen=True)
class PerceivedMarket:
    """How a league's managers see its players: each one's perceived rank, and the trades they have accepted."""

    ranks: Mapping[str, float]
    """Each player's perceived rank across the whole player pool, by id, 1 the most wanted: what the platform's
    public signals — draft position, its own ranking, the season's rank — make of him. A player missing reads as
    the last one rostered."""

    rostered: int
    """Players rostered across the league: how deep a rank still carries a price."""

    completed: tuple[Moves, ...] = field(default=())
    """The league's completed trades, each side by id: what its managers have accepted."""

    completed_ranks: tuple[Mapping[str, float], ...] = field(default=())
    """Each completed trade's players' perceived ranks as of its day, in the order of `completed`: what its
    managers saw when they took it. Empty, or missing for a trade, reads it on today's `ranks`."""

    draft_prices: tuple[float, ...] = field(default=())
    """What each player cost in the league's own draft, where an auction priced it: a price managers set
    themselves, which the curve is fit to. Empty for a snake draft, which prices nobody."""

    curve: PriceCurve = field(default=DEFAULT_CURVE)
    """How a rank becomes a price: fitted across leagues by the application, the hand-set default until then."""

    factors: Mapping[str, NameFactors] = field(default_factory=dict)
    """What a manager weighs beside each player's name today, by id (`NameFactors`); a player missing has his name
    alone."""

    weeks_left: int = 0
    """The weeks left to play, playoffs included: what an injury is weighed against."""

    needs: Mapping[str, frozenset[str]] = field(default_factory=dict)
    """Each team's weakest margins, by team id: categories, or positions in a points league."""

    history: tuple[PastTrade, ...] = field(default=())
    """The league's trades as they stood on their days, and the offers its managers turned down: what the weights
    beside a name are fit on."""

    earlier: tuple[PerceivedMarket, ...] = field(default=())
    """The same league's seasons before this one, each as its managers saw it: more trades to fit on."""

    def price(self, player_id: str) -> float:
        """What his name is worth to a manager today: 1 for the first in the pool, falling by e every
        `curve.spread`th of the players rostered, moved for his form and age and cut for the weeks he is out."""
        return name_price(
            self._rank(player_id, self.ranks),
            self._factors(player_id),
            rostered=self.rostered,
            weeks_left=self.weeks_left,
            curve=self.curve,
        )

    def side(self, player_ids: Sequence[str]) -> float:
        """A side's price: its best player's, and `curve.depth` of each other's."""
        return combined([self.price(pid) for pid in player_ids], self.curve.depth)

    def gap(self, given: Sequence[str], got: Sequence[str], team: str = "") -> float:
        """What a side gives up in price beyond what they get, less a credit for each of `team`'s needs what they
        get fills; below nought where it gets the bigger names."""
        return self.side(given) - self.side(got) - self.curve.weights.need_credit * len(self.filled(got, team))

    def filled(self, got: Sequence[str], team: str) -> list[str]:
        """Which of `team`'s weak margins the players it gets fill, at most `MOST_NEEDS` of them."""
        weak = self.needs.get(team, frozenset())
        return sorted({margin for pid in got for margin in self._factors(pid).fills if margin in weak})[:MOST_NEEDS]

    def why(self, given: Sequence[str], got: Sequence[str], team: str = "") -> list[str]:
        """What moved the price beyond names, said: '<name> out ~3 wks', '<name> top-40 lately', '<name> 22',
        'fills their BLK, REB'. Nothing where names alone priced it."""
        said = []
        weights = self.curve.weights
        for pid in [*given, *got]:
            found = self._factors(pid)
            who = found.name or pid
            if found.out_weeks >= 1 and self.weeks_left and weights.injury:
                weeks = round(found.out_weeks)
                guessed = ", inferred" if found.inferred else ""
                said.append(f"{who} out ~{weeks} wk{'s' if weeks != 1 else ''}{guessed}")
            rank = self.ranks.get(pid)
            if rank is not None and found.form_rank is not None and _off_form(found, rank) and weights.form_pull:
                said.append(f"{who} {_top(found.form_rank)} lately")
            if found.age is not None and (found.age <= YOUNG or found.age >= OLD) and weights.age_pull:
                said.append(f"{who} {found.age}")
        if weights.need_credit and (filled := self.filled(got, team)):
            said.append(f"fills their {', '.join(filled)}")
        return said

    def _factors(self, player_id: str) -> NameFactors:
        return self.factors.get(player_id, NameFactors())

    def trade_ranks(self) -> list[tuple[list[float], list[float]]]:
        """Each completed trade with a name known on both sides, as its two sides' perceived ranks on its day."""
        found = []
        for i, (first, second) in enumerate(self.completed):
            dated = self.completed_ranks[i] if i < len(self.completed_ranks) and self.completed_ranks[i] else None
            ranks = dated if dated is not None else self.ranks
            if any(pid in ranks for pid in first) and any(pid in ranks for pid in second):
                found.append(([self._rank(pid, ranks) for pid in first], [self._rank(pid, ranks) for pid in second]))
        return found

    @cached_property
    def accepted(self) -> list[float]:
        """The gap each of the league's completed trades crossed, either way, priced on its own day's ranks."""
        return [
            abs(side_price(first, self.rostered, self.curve) - side_price(second, self.rostered, self.curve))
            for first, second in self.trade_ranks()
        ]

    @property
    def tolerated(self) -> float:
        """The widest gap a manager gives up: the widest the league's completed trades crossed, within `LEAST_GAP`
        and `MOST_GAP`; `DEFAULT_GAP` where it has completed none with a name known on both sides."""
        return min(max(max(self.accepted), LEAST_GAP), MOST_GAP) if self.accepted else DEFAULT_GAP

    def _rank(self, player_id: str, ranks: Mapping[str, float]) -> float:
        return ranks.get(player_id, float(self.rostered))

    def top(self, player_ids: Sequence[str]) -> str:
        """The side's best name, said to the next ten up: 'top-10'; 'unranked' where none is known."""
        ranks = [self.ranks[pid] for pid in player_ids if pid in self.ranks]
        if not ranks:
            return "unranked"
        return _top(min(ranks))


def _off_form(found: NameFactors, rank: float) -> bool:
    """Whether his recent form sits `FORM_RATIO` or more from his name either way."""
    if found.form_rank is None or rank <= 0 or found.form_rank <= 0:
        return False
    return max(found.form_rank / rank, rank / found.form_rank) >= FORM_RATIO


def _top(rank: float) -> str:
    """A rank said to the next ten up: 'top-10'."""
    return f"top-{max(TOP_STEP, math.ceil(rank / TOP_STEP) * TOP_STEP)}"


def blended(signals: Sequence[float]) -> float | None:
    """A perceived rank from a platform's several public ones — draft position, its own ranking, the season's —
    as their median: one hot month or one injured season moves it no further than the others allow."""
    return statistics.median(signals) if signals else None


class Acceptance(BaseModel):
    """Whether the other side would take a trade, and why: carried in a word, not a colour."""

    likelihood: Likelihood
    reasons: list[str] = Field(
        default_factory=list,
        description="Why, the deciding reason first: 'they give a top-10 name for a top-60', 'their lineup loses "
        "0.07 categories a week'.",
    )
    gap: float | None = Field(
        default=None,
        description="What they give up in perceived price beyond what they get, 1 being the pool's first name; "
        "null where the platform publishes no signal to price names on.",
    )
    tolerated: float | None = Field(
        default=None, description="The widest gap the league's managers take, from its completed trades where any."
    )


def judge(
    perceived: PerceivedMarket | None,
    *,
    they_give: Sequence[str],
    they_get: Sequence[str],
    their_points: float,
    their_least: float,
    their_playoffs_change: float,
    out_of_it: bool,
    unit: str,
    team: str = "",
) -> Acceptance:
    """Whether the other side takes a trade giving `they_give` for `they_get`: the worse of names and weeks.

    Args:
        their_points: what their lineup gains a week over every week left, in `unit`.
        their_least: what it must gain to be a reason to say yes.
        their_playoffs_change: their playoff chance with it, less without; nought where not yet played out.
        out_of_it: they have no playoff place left to chase, so only names count.
        team: theirs, by id, whose needs what they get may fill (`PerceivedMarket.needs`).
    """
    names, said = _names(perceived, they_give, they_get, team)
    weeks, told = _weeks(
        their_points=their_points,
        their_least=their_least,
        their_playoffs_change=their_playoffs_change,
        out_of_it=out_of_it,
        unit=unit,
    )
    step = max(names, weeks)
    reasons = [*said, *told] if names >= weeks else [*told, *said]
    if perceived is not None and perceived.ranks:
        reasons.extend((perceived.curve.reason, perceived.curve.weights.reason))
    return Acceptance(
        likelihood=LIKELIHOODS[step],
        reasons=reasons,
        gap=perceived.gap(they_give, they_get, team) if perceived is not None and perceived.ranks else None,
        tolerated=perceived.tolerated if perceived is not None and perceived.ranks else None,
    )


def by_names(
    perceived: PerceivedMarket | None, they_give: Sequence[str], they_get: Sequence[str], team: str = ""
) -> Likelihood:
    """How likely on names alone: what can be read before a trade is played out, to leave a long shot unpriced."""
    return LIKELIHOODS[_names(perceived, they_give, they_get, team)[0]]


def _names(
    perceived: PerceivedMarket | None, they_give: Sequence[str], they_get: Sequence[str], team: str = ""
) -> tuple[int, list[str]]:
    """The step names alone put a trade at, and why: the gap in names, then what moved it beyond them — an injury,
    form, age, a need filled (`PerceivedMarket.why`)."""
    if perceived is None or not perceived.ranks:
        return 0, []
    gap, tolerated = perceived.gap(they_give, they_get, team), perceived.tolerated
    said = [f"they give a {perceived.top(they_give)} name for a {perceived.top(they_get)}"]
    moved = perceived.why(they_give, they_get, team)
    if gap <= tolerated / 2:
        return 0, [*said, *moved]
    if gap <= tolerated:
        return 1, [*said, *moved]
    beyond = "past any trade this league has made" if perceived.accepted else "past what managers take"
    return 2, [*said, beyond, *moved]


def _weeks(
    *, their_points: float, their_least: float, their_playoffs_change: float, out_of_it: bool, unit: str
) -> tuple[int, list[str]]:
    if out_of_it:
        return 0, ["out of the race: only names count"]
    moved = "gains" if their_points >= 0 else "loses"
    told = [f"their lineup {moved} {abs(their_points):.2f} {unit} a week"]
    step = 0 if their_points >= their_least else 1 if their_points > -their_least else 2
    # A lineup that gains is what a manager sees; the chance he hands a rival, only a simulation does.
    if their_playoffs_change <= -ODDS_GIVEN and step:
        told.append(f"their playoff chance {their_playoffs_change * 100:+.0f} pts")
    return step, told
