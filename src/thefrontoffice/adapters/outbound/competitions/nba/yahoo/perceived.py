"""How a Yahoo basketball league's managers see its players (`PerceivedMarket`), today and on each trade's day.

Today, each player's perceived rank is the median of Yahoo's own rank (O-rank),
his season's rank and where the league's own draft took him — the pick a manager
spent on him, which says more of this league than Yahoo's average pick across
all of them, read only for a player this draft passed over.

A completed trade is priced on the ranks of its own day: those kept that day
(`perceived.RankLog`) where any were, else what can still be read of it — his
season's line up to the last week over before it, placed among the rosters'
lines now at the same pace, and the draft, which never moves. Yahoo publishes no
O-rank of a past day, so that trade's median goes without one. A player's weeks
out that day are ESPN's report as kept that day (`perceived.reported_on`); ESPN
keeps no past report, so a trade from before the app began keeping it has no
ESPN read, and an injured slot that week stands for an IL stint instead.

Beside each name today (`Beside`): the weeks he is out by ESPN's return, where
his last month places him, his age by Sleeper's catalog, and the categories or
positions he gives well above the pool in — read against each team's needs.
"""

import logging
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from thefrontoffice.adapters.outbound.competitions import needs as shared_needs
from thefrontoffice.adapters.outbound.competitions.names import surname
from thefrontoffice.adapters.outbound.competitions.nba import league as nba_league
from thefrontoffice.adapters.outbound.competitions.nba import worth as nba_worth
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    CATEGORIES,
    INJURED_SLOTS,
    PACIFIC,
    POSITIONS,
    Line,
    amount,
    eligible,
    printed_line,
)
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import reads
from thefrontoffice.adapters.outbound.competitions.perceived import (
    FORGETFUL,
    UNRECORDED,
    Offered,
    OfferLog,
    RankLog,
    Reported,
    kept_on,
    ranked_against,
    reported_on,
    settle,
    weeks_out,
)
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    MatchupSide,
    Pairing,
    StatCategory,
    YahooLeague,
    YahooPlayer,
    YahooSignals,
)
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import NameFactors, PastTrade, PerceivedMarket, TeamNeeds, blended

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
    offers: OfferLog = UNRECORDED,
    ages: Callable[[str], int | None] = lambda _: None,
) -> PerceivedMarket | None:
    """How the league's managers see its players today, with what they weigh `beside` the names, and saw them on
    each completed trade's day — both rosters with them, and the offers your team saw turned down (`refused`), for
    the weights' fit; today's signals kept for the trades still to come. None where Yahoo's ranks would not load: a
    trade is then read on weeks alone."""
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
    kept = [kept_on(log, league.league_key, trade.day) for trade in trades]
    days = trade_days(
        yahoo,
        league,
        trades,
        weights=weights,
        teams=list(rosters),
        today=today,
        ages=ages,
        wanted=not all(kept),
        log=log,
    )
    drawn = {key: pick for key, standing in found.items() if (pick := standing.average_pick)} | picks
    dated = [_dated(trade.keys, signals, day, drawn) for trade, signals, day in zip(trades, kept, days, strict=True)]
    needs = beside.needs if beside else {}
    return PerceivedMarket(
        ranks=ranks,
        rostered=roster_size * len(rosters) or held,
        completed=tuple(trade.sides for trade in trades),
        completed_ranks=tuple(dated),
        draft_prices=prices,
        factors=beside.factors if beside else {},
        weeks_left=beside.weeks_left if beside else 0,
        needs=needs,
        history=(
            *_history(trades, kept, days, drawn),
            *refused(yahoo, league, trades, offers=offers, log=log, ranks=ranks, today=today),
        ),
    )


def earlier(
    yahoo: YahooSource, league: YahooLeague, *, ages: Callable[[str], int | None], today: date
) -> PerceivedMarket | None:
    """A season of the league before this one, as its managers saw it: its completed trades, each priced on its own
    day — the season up to it and the draft, since nothing of Yahoo's ranks was kept then — with both rosters that
    day for the weights' fit. None where it completed no trade, or its teams or settings would not load."""
    trades = completed(yahoo)
    if not trades:
        return None
    try:
        teams = [team.team_key for team in yahoo.teams()]
        roster_size = yahoo.settings().roster_size
    except FrontOfficeError as e:
        logger.warning(f"Fitting without {league.league_key}'s trades, whose league would not load: {e}")
        return None
    picks, prices = drafted(yahoo)
    weights = reads.weights(league, yahoo)
    days = trade_days(yahoo, league, trades, weights=weights, teams=teams, today=today, ages=ages)
    dated = [_dated(trade.keys, {}, day, picks) for trade, day in zip(trades, days, strict=True)]
    return PerceivedMarket(
        ranks={},
        rostered=roster_size * len(teams),
        completed=tuple(trade.sides for trade in trades),
        completed_ranks=tuple(dated),
        draft_prices=prices,
        history=tuple(_history(trades, [{} for _ in trades], days, picks)),
    )


def refused(
    yahoo: YahooSource,
    league: YahooLeague,
    trades: Sequence[Traded],
    *,
    offers: OfferLog,
    log: RankLog,
    ranks: Mapping[str, float],
    today: date,
) -> list[PastTrade]:
    """The offers your team made or was made that went without going through (`observe`), each priced on the ranks
    kept on the day it was first seen, else today's: none where the offers waiting or the league's moves would not
    load."""
    try:
        gone = observe(yahoo, league, trades, offers=offers, today=today)
    except FrontOfficeError as e:
        logger.warning(f"Reading no offer as turned down, your offers or the league's moves would not load: {e}")
        return []
    found = []
    for offer in gone:
        kept = kept_on(log, league.league_key, offer.day)
        day = {key: rank for key, signals in kept.items() if (rank := blended(signals)) is not None} or ranks
        found.append(PastTrade(sides=offer.sides, teams=offer.teams, ranks=day, accepted=False, refusal=offer.refusal))
    return found


def observe(
    yahoo: YahooSource, league: YahooLeague, trades: Sequence[Traded], *, offers: OfferLog, today: date
) -> list[Offered]:
    """Record the offers waiting on your team now and settle each kept that no longer waits (`perceived.settle`):
    every offer gone without going through so far, each with how it went — countered, lapsed (the deadline, or a
    player moved elsewhere since), vetoed, or unknown, Yahoo saying nothing of a declined or withdrawn one. Read in the
    background too (`OfferWatchProvider`), so an offer is seen while it waits whether or not the app is opened.

    Raises:
        PlatformError: your team, its offers or the league's moves would not load.
    """
    mine = yahoo.get_user_team().team_key
    waiting = yahoo.pending(mine)
    moves = yahoo.transactions()
    deadline = yahoo.settings().trade_end
    seen = [
        Offered(move.key, (gives, asks), (offering, offered), today, stage=move.stage)
        for move in waiting
        if (found := move.offered) is not None
        for (offering, gives), (offered, asks) in [found]
    ]
    moved: dict[str, date] = {}
    for move in sorted(moves, key=lambda move: move.timestamp):
        for player in move.players:
            moved[player.player_key] = datetime.fromtimestamp(move.timestamp, PACIFIC).date()
    return settle(
        offers, league.league_key, seen, [trade.sides for trade in trades], today=today, moved=moved, deadline=deadline
    )


def _dated(
    keys: Sequence[str], signals: Mapping[str, Sequence[float]], day: TradeDay, drawn: Mapping[str, float]
) -> dict[str, float]:
    """Each of `keys`' perceived rank on a trade's day: as kept that day, else his season up to it and the draft."""
    ranks = {}
    for key in keys:
        found = signals.get(key, []) if signals else [rank for rank in (day.season.get(key), drawn.get(key)) if rank]
        if (rank := blended(found)) is not None:
            ranks[key] = rank
    return ranks


def _history(
    trades: Sequence[Traded],
    kept: Sequence[Mapping[str, Sequence[float]]],
    days: Sequence[TradeDay],
    drawn: Mapping[str, float],
) -> list[PastTrade]:
    """Each trade whose day's rosters were read, as it stood that day: every player on both rosters ranked, what a
    manager weighed beside each, and both teams' needs then (`TradeDay.needs`)."""
    found = []
    for trade, signals, day in zip(trades, kept, days, strict=True):
        if not all(day.rosters):
            continue
        everyone = [*day.rosters[0], *day.rosters[1], *trade.keys]
        found.append(
            PastTrade(
                sides=trade.sides,
                teams=trade.teams,
                ranks=_dated(everyone, signals, day, drawn),
                factors=day.factors,
                rosters=day.rosters,
                weeks_left=day.weeks_left,
                needs=day.needs,
            )
        )
    return found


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


def today_signals(standing: YahooSignals, pick: float | None) -> list[float]:
    """His signals today: Yahoo's rank, his season's, and the league's own pick of him — Yahoo's average pick for a
    player its draft passed over."""
    drawn = pick if pick is not None else standing.average_pick
    return [float(found) for found in (standing.original_rank, standing.season_rank, drawn) if found]


FORM_WEEKS = 4
"""The weeks before a trade its players' form is read over: the month a manager has in mind."""


@dataclass(frozen=True)
class TradeDay:
    """A trade's day as the weeks over before it read: each player on either team's season rank and what a manager
    weighed beside his name, and both rosters as they ended the last of those weeks."""

    season: Mapping[str, float] = field(default_factory=dict)
    """Each player's season rank up to that day, by key."""

    factors: Mapping[str, NameFactors] = field(default_factory=dict)
    """His form over the `FORM_WEEKS` before it, his age then, an injured slot, what he filled."""

    rosters: tuple[tuple[str, ...], tuple[str, ...]] = ((), ())
    """Both teams' rosters as the last week over before it ended, in the order of the trade's teams."""

    weeks_left: int = 0

    needs: Mapping[str, frozenset[str]] = field(default_factory=dict)
    """Both teams' weakest margins that day, by key (`needs_then`)."""


def trade_days(
    yahoo: YahooSource,
    league: YahooLeague,
    trades: Sequence[Traded],
    *,
    weights: Mapping[str, float] | None,
    teams: Sequence[str],
    today: date,
    ages: Callable[[str], int | None],
    wanted: bool = True,
    log: RankLog = FORGETFUL,
) -> list[TradeDay]:
    """Each trade's day as the weeks over before it read (`TradeDay`), in the order of `trades`: each player's line
    over them on the team that traded him or kept him (`paths.played_roster`) — his season, and his last
    `FORM_WEEKS` for his form — a day at a time, placed among the rosters' season lines now at the same pace, in the
    league's own scoring; the weeks he was out as ESPN's report kept in `log` that day said, where one was kept. An
    empty day where the weeks or lines would not load, no week was over before it, or nothing is `wanted` of it."""
    empty = [TradeDay() for _ in trades]
    if not trades or not wanted:
        return empty
    try:
        last_week = league.current_week or league.end_week or league.first_week
        drawn = yahoo.matchups(list(range(league.first_week, last_week + 1)))
        weeks = nba_league.week_dates(drawn)
        before = [paths.weeks_before(trade.day, weeks) for trade in trades]
        held: dict[int, set[str]] = {}
        for trade, over in zip(trades, before, strict=True):
            for week in over:
                held.setdefault(week, set()).update(team for team in trade.teams if team)
            if over and weights:
                # A points league's needs are its positions that day: every roster as the last week ended, each
                # player on his season to then, read off every roster each week.
                for week in over:
                    held[week].update(teams)
        categories = yahoo.settings().categories
        if not held:
            return empty
        played = {week: yahoo.played_rosters(sorted(keys), week) for week, keys in held.items()}
        pool = yahoo.roster_totals(list(teams))
    except FrontOfficeError as e:
        logger.warning(f"Pricing past trades without their season so far, which would not load: {e}")
        return empty
    # A past season is paced over the whole of it, the season being played up to today.
    days = (min(today, weeks[max(weeks)][1] + timedelta(days=1)) - weeks[min(weeks)][0]).days
    if days <= 0:
        return empty
    pool_lines = [paced(line.stats, days) for line in pool.values()]
    value, scales = reads.valuer(yahoo, weights, pool_lines)
    pool_values = [found for line in pool_lines if (found := value(line)) is not None]
    reading = _Pool(value, scales, pool_values, weights is not None)
    end = league.end_week or max(weeks)
    return [
        replace(
            _day(
                trade,
                over,
                weeks,
                played,
                reading,
                ages=ages,
                today=today,
                end=end,
                espn=reported_on(log, league.league_key, trade.day),
            ),
            needs=needs_then(trade.teams, over, drawn, played, reading, categories, weeks),
        )
        if over
        else TradeDay()
        for trade, over in zip(trades, before, strict=True)
    ]


def needs_then(
    teams: Sequence[str],
    over: Sequence[int],
    drawn: Mapping[int, Sequence[Pairing]],
    played: Mapping[int, Mapping[str, Sequence[YahooPlayer]]],
    pool: _Pool,
    categories: Sequence[StatCategory],
    weeks: Mapping[int, tuple[date, date]],
) -> dict[str, frozenset[str]]:
    """`teams`' weakest margins as the weeks `over` left them, read as the live needs are (`competitions.needs`):
    in a category league each team's rate a game in each category over those weeks, summed off every week's
    scoreboard (`worth.team_rates`); in a points league each roster as the last of them ended, its players outside an
    injured slot on their season to then a day — every week of it on whichever roster he ended it on — at each
    position they play (`needs.by_position`)."""
    if pool.points:
        lines: dict[str, list[tuple[int, YahooPlayer]]] = {}
        for week in over:
            for roster in played.get(week, {}).values():
                for p in roster:
                    lines.setdefault(p.player_key, []).append((week, p))
        figures = {
            team: shared_needs.by_position(
                (positions, worth)
                for p in roster
                if p.slot not in INJURED_SLOTS
                and (positions := [pos for pos in POSITIONS if pos in eligible(p.position)])
                and (line := _line(lines.get(p.player_key, []), weeks))
                and (worth := pool.value(line)) is not None
            )
            for team, roster in played.get(over[-1], {}).items()
        }
        stands = shared_needs.standing(figures)
    else:
        seasons: dict[str, list[MatchupSide]] = {}
        for week in over:
            for pairing in drawn.get(week, []):
                for side in (pairing.mine, pairing.opponent):
                    seasons.setdefault(side.team_key, []).append(side)
        figures = {}
        for team, sides in seasons.items():
            games = sum(side.games for side in sides)
            rates = nba_worth.team_rates(_summed_sides(sides, games), games)
            figures[team] = {c.name: rates[c.stat_id] for c in categories if c.stat_id in rates}
        stands = shared_needs.standing(figures, {c.name for c in categories if c.fewer_wins})
    return {team: frozenset(shared_needs.weak(stands.get(team, {}))[:WEAK]) for team in teams if team in stands}


def _summed_sides(sides: Sequence[MatchupSide], games: int) -> dict[str, str]:
    """A team's weeks summed as the standings print a season: each count added, each percentage the mean of its
    weeks' weighed by the games in each (by the weeks where none were counted)."""
    found: dict[str, float] = {}
    for stat in {stat for side in sides for stat in side.stats}:
        category = nba_worth.BY_STAT.get(stat)
        figures = [(amount(side.stats[stat]), side.games) for side in sides if stat in side.stats]
        if category is not None and category.is_percentage:
            spread = sum(weight for _, weight in figures) if games else 0
            found[stat] = (
                sum(value * weight for value, weight in figures) / spread
                if spread
                else statistics.fmean(value for value, _ in figures)
            )
        else:
            found[stat] = sum(value for value, _ in figures)
    return {stat: f"{figure:g}" for stat, figure in found.items()}


@dataclass(frozen=True)
class _Pool:
    """What a past line is read against: the league's valuer, its category scales, and the rosters' season values."""

    value: Callable[[Line], float | None]
    scales: Mapping[str, nba_worth.Scale]
    values: Sequence[float]
    points: bool

    @property
    def middle(self) -> float | None:
        return statistics.median(self.values) if self.values else None

    def fills(self, line: Line | None, worth: float | None, position: str) -> frozenset[str]:
        """What a line over a month fills: in a points league the positions he plays while worth more than the
        pool's middle, else the categories it sits `STANDS_OUT` above the pool in."""
        if line is None:
            return frozenset()
        if self.points:
            middle = self.middle
            return eligible(position) if worth is not None and middle is not None and worth > middle else frozenset()
        return frozenset(
            scale.scored.name
            for scale in self.scales.values()
            if (above := scale.against_pool(line)) is not None and above >= STANDS_OUT
        )


def _day(
    trade: Traded,
    over: Sequence[int],
    weeks: Mapping[int, tuple[date, date]],
    played: Mapping[int, Mapping[str, Sequence[YahooPlayer]]],
    pool: _Pool,
    *,
    ages: Callable[[str], int | None],
    today: date,
    end: int,
    espn: Mapping[str, Reported] | None = None,
) -> TradeDay:
    last = over[-1]
    reported = espn or {}
    rosters = (
        tuple(p.player_key for p in played[last].get(trade.teams[0], [])),
        tuple(p.player_key for p in played[last].get(trade.teams[1], [])),
    )
    weeks_left = max(end - last, 0)
    held = {key: team for team, roster in zip(trade.teams, rosters, strict=True) for key in roster} | trade.held_by
    season, factors = {}, {}
    for key, team in held.items():
        # His weeks on that team: a week he was elsewhere is left out, not counted as nothing.
        lines = [(week, p) for week in over for p in played.get(week, {}).get(team, []) if p.player_key == key]
        if not lines:
            continue
        line = _line(lines, weeks)
        if line is not None and (worth := pool.value(line)) is not None:
            season[key] = ranked_against(worth, pool.values)
        recent = _line([(week, p) for week, p in lines if week in over[-FORM_WEEKS:]], weeks)
        form = pool.value(recent) if recent is not None else None
        latest_week, latest = lines[-1]
        age = ages(latest.name)
        said = weeks_out(reported.get(key), trade.day, OUT_UNSAID)
        slotted = OUT_UNSAID if latest_week == last and latest.slot in INJURED_SLOTS else 0.0
        factors[key] = NameFactors(
            name=surname(latest.name),
            out_weeks=min(said if said is not None else slotted, float(weeks_left)),
            form_rank=ranked_against(form, pool.values) if form is not None else None,
            age=age - (today - trade.day).days // 365 if age else None,
            fills=pool.fills(recent, form, latest.position),
        )
    return TradeDay(season=season, factors=factors, rosters=rosters, weeks_left=weeks_left)


def _line(lines: Sequence[tuple[int, YahooPlayer]], weeks: Mapping[int, tuple[date, date]]) -> Line | None:
    """Weekly lines summed and paced a day at a time over those weeks; None for none, or nothing in them."""
    days = sum((weeks[week][1] - weeks[week][0]).days + 1 for week, _ in lines)
    total = summed([p.stats for _, p in lines])
    return paced(total, days) if total and days else None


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
