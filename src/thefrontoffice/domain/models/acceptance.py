"""Whether the other side would take a trade: what its manager sees, not only what a simulation says.

A simulation prices a trade by what it does to two lineups' weeks; a manager
prices it by names — where each player went in drafts, how the platform ranks
him, how his season reads — and says no to giving a bigger name for a smaller
one whatever his weeks gain. So a trade's acceptance is read two ways, and is
the worse of them:

- **Names.** Each player's perceived rank (`PerceivedMarket.ranks`) becomes a
  price that falls by the same share every so many places down the pool. A side
  is its best player's price and a share of the rest's: two lesser players are
  not a star. What they give up beyond what they get is weighed against the
  widest gap the league's own completed trades crossed.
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
1st name is worth twice the 23rd and ten times the 75th — about how an auction prices a draft."""

DEPTH_SHARE = 0.5
"""What each player past a side's best adds of his own price: two quarters are not a dollar, and the side taking
one for two frees a roster spot."""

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

    def price(self, player_id: str) -> float:
        """What his name is worth to a manager: 1 for the first in the pool, falling by e every `PRICE_SPREAD`th
        of the players rostered."""
        rank = self.ranks.get(player_id, float(self.rostered))
        return math.exp(-PRICE_SPREAD * max(rank - 1.0, 0.0) / max(self.rostered, 1))

    def side(self, player_ids: Sequence[str]) -> float:
        """A side's price: its best player's, and `DEPTH_SHARE` of each other's."""
        prices = sorted((self.price(pid) for pid in player_ids), reverse=True)
        return prices[0] + DEPTH_SHARE * sum(prices[1:]) if prices else 0.0

    def gap(self, given: Sequence[str], got: Sequence[str]) -> float:
        """What a side gives up in price beyond what it gets; below nought where it gets the bigger names."""
        return self.side(given) - self.side(got)

    @cached_property
    def accepted(self) -> list[float]:
        """The gap each of the league's completed trades crossed, either way, where a name is known on both sides."""
        known = [(first, second) for first, second in self.completed if self._known(first) and self._known(second)]
        return [abs(self.gap(first, second)) for first, second in known]

    @property
    def tolerated(self) -> float:
        """The widest gap a manager gives up: the widest the league's completed trades crossed, within `LEAST_GAP`
        and `MOST_GAP`; `DEFAULT_GAP` where it has completed none with a name known on both sides."""
        return min(max(max(self.accepted), LEAST_GAP), MOST_GAP) if self.accepted else DEFAULT_GAP

    def _known(self, player_ids: Sequence[str]) -> bool:
        return any(pid in self.ranks for pid in player_ids)

    def top(self, player_ids: Sequence[str]) -> str:
        """The side's best name, said to the next ten up: 'top-10'; 'unranked' where none is known."""
        ranks = [self.ranks[pid] for pid in player_ids if pid in self.ranks]
        if not ranks:
            return "unranked"
        return f"top-{max(TOP_STEP, math.ceil(min(ranks) / TOP_STEP) * TOP_STEP)}"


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
) -> Acceptance:
    """Whether the other side takes a trade giving `they_give` for `they_get`: the worse of names and weeks.

    Args:
        their_points: what their lineup gains a week over every week left, in `unit`.
        their_least: what it must gain to be a reason to say yes.
        their_playoffs_change: their playoff chance with it, less without; nought where not yet played out.
        out_of_it: they have no playoff place left to chase, so only names count.
    """
    names, said = _names(perceived, they_give, they_get)
    weeks, told = _weeks(
        their_points=their_points,
        their_least=their_least,
        their_playoffs_change=their_playoffs_change,
        out_of_it=out_of_it,
        unit=unit,
    )
    step = max(names, weeks)
    reasons = [*said, *told] if names >= weeks else [*told, *said]
    return Acceptance(
        likelihood=LIKELIHOODS[step],
        reasons=reasons,
        gap=perceived.gap(they_give, they_get) if perceived is not None and perceived.ranks else None,
        tolerated=perceived.tolerated if perceived is not None and perceived.ranks else None,
    )


def by_names(perceived: PerceivedMarket | None, they_give: Sequence[str], they_get: Sequence[str]) -> Likelihood:
    """How likely on names alone: what can be read before a trade is played out, to leave a long shot unpriced."""
    return LIKELIHOODS[_names(perceived, they_give, they_get)[0]]


def _names(
    perceived: PerceivedMarket | None, they_give: Sequence[str], they_get: Sequence[str]
) -> tuple[int, list[str]]:
    if perceived is None or not perceived.ranks:
        return 0, []
    gap, tolerated = perceived.gap(they_give, they_get), perceived.tolerated
    said = f"they give a {perceived.top(they_give)} name for a {perceived.top(they_get)}"
    if gap <= tolerated / 2:
        return 0, [said]
    if gap <= tolerated:
        return 1, [said]
    beyond = "past any trade this league has made" if perceived.accepted else "past what managers take"
    return 2, [said, beyond]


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
