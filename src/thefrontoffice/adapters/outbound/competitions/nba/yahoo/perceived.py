"""How a Yahoo basketball league's managers see its players (`PerceivedMarket`), today and on each trade's day.

Today, each player's perceived rank is the median of Yahoo's own rank (O-rank),
his season's rank and where the league's own draft took him — the pick a manager
spent on him, which says more of this league than Yahoo's average pick across
all of them, read only for a player this draft passed over.

A completed trade is priced on the ranks of its own day: those kept that day
(`perceived.RankLog`) where any were, else what can still be read of it — his
season's line up to the last week over before it, placed among the rosters'
lines now at the same pace, and the draft, which never moves. Yahoo publishes no
O-rank of a past day, so that trade's median goes without one.

Beside each name today (`Beside`): the weeks he is out by ESPN's return, where
his last month places him, his age by Sleeper's catalog, and the categories or
positions he gives well above the pool in — read against each team's needs.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from thefrontoffice.adapters.outbound.competitions.nba import league as nba_league
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    CATEGORIES,
    INJURED_SLOTS,
    PACIFIC,
    Line,
    amount,
    eligible,
    printed_line,
)
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import reads
from thefrontoffice.adapters.outbound.competitions.perceived import RankLog, kept_on, ranked_against
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague, YahooPlayer, YahooSignals
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import NameFactors, PerceivedMarket, TeamNeeds, blended

logger = logging.getLogger(__name__)

RATES = frozenset(c.label for c in CATEGORIES if c.is_percentage)
"""The figures of a line that are rates, not counts: what pacing a line leaves alone."""

OUT_UNSAID = 3.0
"""The weeks a player in an injured slot is counted out where the report gives no return: an IL stint."""

STANDS_OUT = 1.0
"""How far above the pool's average, in its spread, a player's last month must be in a category to fill it."""

WEAK = 3
"""The weakest margins of a team a player can fill: its three worst."""


@dataclass(frozen=True)
class Beside:
    """What a manager weighs beside the names today (`NameFactors`, by key), the weeks left, and each team's needs."""

    factors: Mapping[str, NameFactors] = field(default_factory=dict)
    weeks_left: int = 0
    needs: Mapping[str, frozenset[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class Traded:
    """One completed trade: its two sides by key, each as one team gave it, the teams that gave them, and the day it
    went through."""

    sides: tuple[tuple[str, ...], tuple[str, ...]]
    day: date
    teams: tuple[str, str] = ("", "")

    @property
    def held_by(self) -> dict[str, str]:
        """Each player's team before the trade, by key: the one that gave him."""
        return {key: team for team, side in zip(self.teams, self.sides, strict=True) for key in side}

    @property
    def keys(self) -> list[str]:
        return [*self.sides[0], *self.sides[1]]


def perceived(
    yahoo: YahooSource,
    league: YahooLeague,
    rosters: Mapping[str, Sequence[YahooPlayer]],
    roster_size: int,
    *,
    log: RankLog,
    weights: Mapping[str, float] | None,
    today: date,
    beside: Beside | None = None,
) -> PerceivedMarket | None:
    """How the league's managers see its players today, with what they weigh `beside` the names, and saw them on
    each completed trade's day; today's signals kept for the trades still to come. None where Yahoo's ranks would
    not load: a trade is then read on weeks alone."""
    trades = completed(yahoo)
    picks, prices = drafted(yahoo)
    rostered = [[p.player_key for p in roster] for roster in rosters.values()]
    try:
        found = yahoo.signals(paths.signal_groups(rostered, [trade.keys for trade in trades]))
    except FrontOfficeError as e:
        logger.warning(f"Reading trades on weeks alone, without Yahoo's ranks, which would not load: {e}")
        return None
    signals = {key: today_signals(standing, picks.get(key)) for key, standing in found.items()}
    log.keep(league.league_key, today, signals)
    ranks = {key: rank for key, found_signals in signals.items() if (rank := blended(found_signals)) is not None}
    held = sum(len(roster) for roster in rosters.values())
    return PerceivedMarket(
        ranks=ranks,
        rostered=roster_size * len(rosters) or held,
        completed=tuple(trade.sides for trade in trades),
        completed_ranks=tuple(
            dated_ranks(yahoo, league, trades, found, picks, log=log, weights=weights, teams=list(rosters), today=today)
        ),
        draft_prices=prices,
        factors=beside.factors if beside else {},
        weeks_left=beside.weeks_left if beside else 0,
        needs=beside.needs if beside else {},
    )


def weighed(
    yahoo: YahooSource,
    rosters: Mapping[str, Sequence[YahooPlayer]],
    *,
    weights: Mapping[str, float] | None,
    returns: Mapping[str, date],
    ages: Callable[[str], int | None],
    needs: Sequence[TeamNeeds],
    weeks_left: int,
    today: date,
) -> Beside:
    """What a manager weighs beside each rostered player's name today: the weeks he is out (ESPN's return, or an
    IL stint where it gives none and he sits in an injured slot), where his last month places him among every
    rostered player's, his age, and what he fills — the categories his last month sits well above the pool in, or
    in a points league the positions he plays while worth more than the pool's middle. Each team's three weakest
    margins beside. Form is left out where the month's averages would not load."""
    players = [p for roster in rosters.values() for p in roster]
    try:
        lines = {
            key: printed_line(line.stats)
            for team in rosters
            for key, line in yahoo.roster_averages(team, paths.RECENT_AVERAGE).items()
        }
    except FrontOfficeError as e:
        logger.warning(f"Pricing names without their form, the month's averages would not load: {e}")
        lines = {}
    value, scales = reads.valuer(yahoo, weights, list(lines.values())) if lines else (None, {})
    values = {key: found for key, line in lines.items() if value is not None and (found := value(line)) is not None}
    middle = sorted(values.values())[len(values) // 2] if values else None
    factors = {}
    for p in players:
        back = returns.get(p.player_key)
        out = max((back - today).days / 7, 0.0) if back else OUT_UNSAID if p.slot in INJURED_SLOTS else 0.0
        worth = values.get(p.player_key)
        line = lines.get(p.player_key)
        if weights:
            fills = eligible(p.position) if worth is not None and middle is not None and worth > middle else frozenset()
        else:
            fills = frozenset(
                scale.scored.name
                for scale in scales.values()
                if line is not None and (above := scale.against_pool(line)) is not None and above >= STANDS_OUT
            )
        factors[p.player_key] = NameFactors(
            name=surname(p.name),
            out_weeks=min(out, float(weeks_left)),
            form_rank=ranked_against(worth, values.values()) if worth is not None else None,
            age=ages(p.name),
            fills=fills,
        )
    return Beside(
        factors=factors,
        weeks_left=weeks_left,
        needs={need.team_id: frozenset(need.weak[:WEAK]) for need in needs},
    )


def completed(yahoo: YahooSource) -> list[Traded]:
    """The league's completed trades, newest first, each side as one team gave it; none where they would not load."""
    try:
        moves = yahoo.transactions()
    except FrontOfficeError as e:
        logger.warning(f"Reading what managers accept without the league's trades, which would not load: {e}")
        return []
    return [
        Traded((gave, got), datetime.fromtimestamp(move.timestamp, PACIFIC).date(), (first, second))
        for move in moves
        if (traded := move.traded) is not None
        for (first, gave), (second, got) in [traded]
    ]


def drafted(yahoo: YahooSource) -> tuple[dict[str, float], tuple[float, ...]]:
    """Where the league's own draft took each player, by key, and what each cost where it was an auction; nothing
    where the draft would not load."""
    try:
        picks = yahoo.draft()
    except FrontOfficeError as e:
        logger.warning(f"Reading draft position from Yahoo's average pick, the league's draft would not load: {e}")
        return {}, ()
    return {p.player_key: float(p.pick) for p in picks}, tuple(p.cost for p in picks if p.cost)


SUFFIXES = frozenset({"jr", "jr.", "sr", "sr.", "ii", "iii", "iv"})


def surname(name: str) -> str:
    """His surname, for saying why: 'Porter' of 'Michael Porter Jr.'."""
    words = name.split()
    while len(words) > 1 and words[-1].casefold() in SUFFIXES:
        words.pop()
    return words[-1] if words else ""


def today_signals(standing: YahooSignals, pick: float | None) -> list[float]:
    """His signals today: Yahoo's rank, his season's, and the league's own pick of him — Yahoo's average pick for a
    player its draft passed over."""
    drawn = pick if pick is not None else standing.average_pick
    return [float(found) for found in (standing.original_rank, standing.season_rank, drawn) if found]


def dated_ranks(
    yahoo: YahooSource,
    league: YahooLeague,
    trades: Sequence[Traded],
    found: Mapping[str, YahooSignals],
    picks: Mapping[str, float],
    *,
    log: RankLog,
    weights: Mapping[str, float] | None,
    teams: Sequence[str],
    today: date,
) -> list[dict[str, float]]:
    """Each trade's players' perceived ranks on its day, in the order of `trades`: as kept that day, else his season
    up to it and the draft; nobody for a trade nothing of its day can be read for."""
    kept = [kept_on(log, league.league_key, trade.day) for trade in trades]
    unkept = [trade for trade, signals in zip(trades, kept, strict=True) if not signals]
    seasons = season_ranks(yahoo, league, unkept, weights=weights, teams=teams, today=today) if unkept else {}
    dated = []
    for trade, signals in zip(trades, kept, strict=True):
        ranks: dict[str, float] = {}
        for key in trade.keys:
            if signals:
                day = signals.get(key, [])
            else:
                drawn = picks.get(key) or (found[key].average_pick if key in found else None)
                day = [rank for rank in (seasons.get((trade.day, key)), drawn) if rank]
            if (rank := blended(day)) is not None:
                ranks[key] = rank
        dated.append(ranks)
    return dated


def season_ranks(
    yahoo: YahooSource,
    league: YahooLeague,
    trades: Sequence[Traded],
    *,
    weights: Mapping[str, float] | None,
    teams: Sequence[str],
    today: date,
) -> dict[tuple[date, str], float]:
    """Each trade's players' season rank as of its day, by the day and key: his line over the weeks over before it
    on the team that traded him (`paths.played_roster`), a day at a time, placed among the rosters' season lines now,
    a day at a time, in the league's own scoring. Nobody where the weeks or the lines would not load, or no week was
    over before the trade."""
    try:
        weeks = nba_league.week_dates(yahoo.matchups(list(range(league.first_week, (league.current_week or 1) + 1))))
        before = {trade.day: paths.weeks_before(trade.day, weeks) for trade in trades}
        wanted: dict[int, set[str]] = {}
        for trade in trades:
            for week in before[trade.day]:
                wanted.setdefault(week, set()).update(team for team in trade.teams if team)
        if not wanted:
            return {}
        played_weeks = {week: yahoo.played_rosters(sorted(held), week) for week, held in wanted.items()}
        pool = yahoo.roster_totals(list(teams))
    except FrontOfficeError as e:
        logger.warning(f"Pricing past trades without their season so far, which would not load: {e}")
        return {}
    start = weeks[min(weeks)][0]
    played = (today - start).days
    if played <= 0:
        return {}
    pool_lines = [paced(line.stats, played) for line in pool.values()]
    value, _ = reads.valuer(yahoo, weights, pool_lines)
    pool_values = [found for line in pool_lines if (found := value(line)) is not None]
    ranks: dict[tuple[date, str], float] = {}
    for trade in trades:
        for key, team in trade.held_by.items():
            # His weeks on the team that traded him: a week he was elsewhere is left out, not counted as nothing.
            held = [
                (week, p.stats)
                for week in before[trade.day]
                for p in played_weeks.get(week, {}).get(team, [])
                if p.player_key == key
            ]
            days = sum((weeks[week][1] - weeks[week][0]).days + 1 for week, _ in held)
            season = summed([stats for _, stats in held])
            if season and days and (worth := value(paced(season, days))) is not None:
                ranks[(trade.day, key)] = ranked_against(worth, pool_values)
    return ranks


def summed(weeks: Sequence[Mapping[str, str]]) -> dict[str, str]:
    """Weekly lines as Yahoo prints them, summed into one: each count added, each 'made/attempted' added on both
    sides. A rate Yahoo prints alone is left out, since `printed_line` reads it from its makes and attempts."""
    counts: dict[str, float] = {}
    shots: dict[str, tuple[float, float]] = {}
    for stats in weeks:
        for stat, figure in stats.items():
            if "/" in figure:
                made, _, taken = figure.partition("/")
                was = shots.get(stat, (0.0, 0.0))
                shots[stat] = (was[0] + amount(made), was[1] + amount(taken))
            elif "." not in figure:
                counts[stat] = counts.get(stat, 0.0) + amount(figure)
    return {stat: f"{total:g}" for stat, total in counts.items()} | {
        stat: f"{made:g}/{taken:g}" for stat, (made, taken) in shots.items()
    }


def paced(stats: Mapping[str, str], days: int) -> Line:
    """A season's totals as Yahoo prints them, a day at a time: every count and attempt over `days`, each rate as it
    is. A player who missed games is paced over the days he missed, as the season's rank counts him."""
    totals = printed_line(stats)
    return {label: figure if label in RATES else figure / days for label, figure in totals.items()}
