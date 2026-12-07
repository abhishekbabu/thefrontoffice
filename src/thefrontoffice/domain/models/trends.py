"""Usage and opportunity trends: whose role is growing before his box score says so.

Points follow playing time and touches. A player handed more of the game — minutes, snaps, targets — scores more
soon after, and the wire prices him on what he did before. A trend is each of those shares over his last few games
beside his season, which way it moved, and why where that is known.

Which shares a sport counts is its provider's; how a move reads, and what makes a breakout, is this module's, so a
rising role means the same thing in every league.
"""

from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, Field

from thefrontoffice.domain.models.roles import RoleDependence

TrendWay = Literal["up", "down", "flat"]
"""Which way a share moved, recent against season."""

Holder = Literal["mine", "rival", "free"]
"""Who holds him: your roster, another team's, or nobody's — on the wire, or in a game where every player can be
bought, anyone not in your squad."""

RISE = 0.15
"""The least a share must move, as a part of his season figure, to count as moving: a sixth more minutes is a role,
a twentieth is a rotation's noise."""

BREAKOUT_MEASURES = 2
"""Shares that must rise together, none falling, for a breakout: one alone is as often a blowout or a game script."""

BREAKOUT_GAMES = 2
"""Fewest recent games a breakout rests on: one game is a night, not a role."""

GATE_SLACK = 0.05
"""How far his playing time — the first share, minutes or snaps — may slip against his season and his role still
count as growing: a twentieth, which is a blowout's worth. Past it, more shots or targets in less time is a hot
stretch, however far they rose."""

StartSource = Literal["reported", "inferred"]
"""Where his starts came from: the platform named its starters, or they were read off his playing time — some of a
basketball game's first quarter, a football game's snaps — because it named none."""

STARTER_BEFORE = 2
"""Fewest earlier games a new starter must have come off the bench in, so a debut is not called a promotion."""


class Opportunity(BaseModel):
    """One share of the game, over his last few games beside his season."""

    label: str = Field(description="What it counts, short: 'Min', 'Snap %', 'xGI/90'.")
    recent: float
    season: float
    way: TrendWay
    percent: bool = Field(default=False, description="Whether the figures are shares of one, shown as percentages.")
    run: list[float] = Field(
        default_factory=list, description="Each recent game's figure, oldest first: the row's sparkline."
    )


def opportunity(
    label: str,
    recent: float,
    season: float,
    *,
    step: float,
    least: float = 0.0,
    run: Sequence[float] = (),
    percent: bool = False,
) -> Opportunity:
    """A share and which way it moved: up or down where the move is at least `step` (the least that matters for this
    measure, in its own units) and at least `RISE` of his season figure; flat otherwise. A rise counts only where it
    reaches `least`, the least of it that is a role: a third-string back going from 2% of the snaps to 12% has more
    of nothing."""
    change = recent - season
    moved = abs(change) >= step and abs(change) >= RISE * abs(season) and (change < 0 or recent >= least)
    way: TrendWay = "flat" if not moved else "up" if change > 0 else "down"
    return Opportunity(label=label, recent=recent, season=season, way=way, percent=percent, run=list(run))


def gated(measures: Sequence[Opportunity]) -> bool:
    """Whether his playing time — the first share, the opportunity every other one is made in — held: not under his
    season's by more than `GATE_SLACK`. None to read is no gate."""
    if not measures:
        return True
    time = measures[0]
    return time.recent >= time.season * (1 - GATE_SLACK)


def rising(measures: Sequence[Opportunity]) -> bool:
    """A role growing: a share up, none down, and his playing time held (`gated`). More shots in fewer minutes is a
    hot stretch, not more of the game."""
    return gated(measures) and any(m.way == "up" for m in measures) and not any(m.way == "down" for m in measures)


def breakout(measures: Sequence[Opportunity], games: int) -> bool:
    """A role breaking out: rising (`rising`), with at least `BREAKOUT_MEASURES` shares up, over at least
    `BREAKOUT_GAMES`."""
    return games >= BREAKOUT_GAMES and rising(measures) and sum(m.way == "up" for m in measures) >= BREAKOUT_MEASURES


def new_starter(starts: Sequence[bool], recent: int) -> bool:
    """Whether he started every one of his last `recent` games (`starts`, oldest first) having started under half of
    the ones before, of which there are at least `STARTER_BEFORE`: a promotion, the other reason a role grows."""
    before, last = starts[:-recent] if recent else starts, starts[-recent:] if recent else ()
    return (
        bool(last)
        and len(last) == recent
        and all(last)
        and len(before) >= STARTER_BEFORE
        and sum(before) < len(before) / 2
    )


LIFT_CAP = 2.0
"""The most one share's change counts toward a lift, as a multiple of his season figure: a share tripled from almost
nothing would otherwise outrank a starter's real jump."""


def lift(measures: Sequence[Opportunity]) -> float:
    """How far his shares moved together, as the mean of each one's change against his season, each capped at
    `LIFT_CAP`: what a board is ordered by. A season of nothing reads a recent figure as the cap."""
    if not measures:
        return 0.0

    def change(m: Opportunity) -> float:
        if not m.season:
            return LIFT_CAP if m.recent else 0.0
        return max(-LIFT_CAP, min(LIFT_CAP, (m.recent - m.season) / m.season))

    return sum(change(m) for m in measures) / len(measures)


class UsageTrend(BaseModel):
    """One player's shares of the game, which way each moved, and why where it is known."""

    player_id: str = Field(description="His id on the league's platform: what Add and Watch act on.")
    name: str
    position: str = ""
    team: str = ""
    status: str = Field(default="", description="His injury status in the platform's words; empty when fit.")
    held: Holder
    games: int = Field(description="The recent games the figures rest on.")
    measures: list[Opportunity] = Field(description="His shares, the one that matters most first.")
    rising: bool = Field(description="Whether his role is growing, if not yet breaking out (`rising`).")
    breakout: bool = Field(description="Whether his role is breaking out (`breakout`).")
    lift: float = Field(description="How far his shares moved together (`lift`): the board's order.")
    reason: RoleDependence | None = Field(
        default=None, description="The teammate whose absence his role grew in, where one is out; null otherwise."
    )
    new_starter: bool = Field(
        default=False, description="Whether he started each of his recent games after coming off the bench before."
    )
    start_source: StartSource | None = Field(
        default=None,
        description="Where his starts were read from (`new_starter`): reported by a box score or the game, or inferred "
        "from his playing time where none named its starters; null where no starts were read.",
    )


def trend(
    *,
    player_id: str,
    name: str,
    held: Holder,
    games: int,
    measures: Sequence[Opportunity],
    position: str = "",
    team: str = "",
    status: str = "",
    reason: RoleDependence | None = None,
    starts: Sequence[bool] = (),
    start_source: StartSource = "reported",
) -> UsageTrend:
    """A player's trend with its breakout and lift read off its measures, by this module's one rule; `starts` says
    which of his games he started, oldest first, where the platform says (`new_starter`), and `start_source` whether
    it said or they were inferred."""
    return UsageTrend(
        player_id=player_id,
        name=name,
        position=position,
        team=team,
        status=status,
        held=held,
        games=games,
        measures=list(measures),
        rising=rising(measures),
        breakout=breakout(measures, games),
        lift=lift(measures),
        reason=reason,
        new_starter=new_starter(starts, games),
        start_source=start_source if starts else None,
    )


class UsageTrends(BaseModel):
    """A league's board of usage trends: yours, the rising roles on the wire, and the league's."""

    recent: str = Field(description="What the recent figures cover: 'last 5 games', 'last 3 weeks'.")
    season: str = Field(description="What they are set beside: 'season', 'last 6 wks'.")
    trends: list[UsageTrend] = Field(default_factory=list, description="Biggest lift first.")
    wire_rising: int = Field(
        default=0, description="Every rising role nobody holds, the board's cap aside: what the page opens on."
    )
    wire_breakouts: int = Field(default=0, description="How many of `wire_rising` are breaking out.")
    watchable: bool = Field(
        default=False,
        description="Whether a free agent can be starred, so the to-do list names an add once his role opens.",
    )
