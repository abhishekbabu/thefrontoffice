"""The week weighed: each player's reading over a matchup week, the pool a category league is scaled
across, and the to-do list read off them.
"""

import logging
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta

from thefrontoffice.adapters.outbound.competitions import market_reads
from thefrontoffice.adapters.outbound.competitions.injuries import PlayerInjuries
from thefrontoffice.adapters.outbound.competitions.nba import actions, playoff_streams, views
from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba import lineup as nba_lineup
from thefrontoffice.adapters.outbound.competitions.nba import news as nba_news
from thefrontoffice.adapters.outbound.competitions.nba import worth as nba_worth
from thefrontoffice.adapters.outbound.competitions.nba.form import FORM_WEEKS, Rest, availability, nine_cat
from thefrontoffice.adapters.outbound.competitions.nba.model import Player, PrintedLine
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    INJURED_SLOTS,
    PACIFIC,
    Line,
    line,
)
from thefrontoffice.adapters.outbound.competitions.nba.teammates import taking
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import reads
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.feeds import Feeds
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.playoffs import playoff_runs
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBASeason
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource, once
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Pairing,
    YahooLeague,
)
from thefrontoffice.domain.errors import (
    FrontOfficeError,
)
from thefrontoffice.domain.models import (
    Action,
    PlayerCard,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Decided:
    """The week weighed: every shown player's reading by Yahoo's key, and the to-do list read off them."""

    readings: dict[str, Reading]
    actions: list[Action]
    volume: tuple[int, int] | None = None
    """The games each side's lineups can start over the rest of the week: yours, then your opponent's."""
    streams: int = 0
    """The starts your opponent's adds left could still stream into its open slots."""
    streamed: dict[str, tuple[tuple[Player, int], ...]] = field(default_factory=dict)
    """Each streamer on the list, by its key, as the games it moves this week: the pickup's starts added, the
    drop's taken off (`streamed_games`), for the forecast to price category by category."""


def decide(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    roster: Sequence[Player],
    theirs: Sequence[Player],
    start: date,
    end: date,
    adds_left: int,
    also: Sequence[Player] | None = None,
    shown: Mapping[str, PrintedLine] | None = None,
    chances: Mapping[str, float] | None = None,
    their_adds: int = 0,
    claimed: Collection[str] = (),
    untouchable: Collection[str] = (),
    win: float | None = None,
    days: nba_day.DayLog | None = None,
) -> Decided:
    """Every shown player's week, and the to-do list weighed on it.

    Read over your roster, your opponent's and the wire, which is also the
    pool a category league's values are scaled across — the same pool for
    the page and the prompt, so both read one list. `also` are read on
    that same scale without joining the pool: the prompt's free agents.
    `shown` is Yahoo's averages for the rostered players, which every row and
    item shows of them; the wire carries its own.

    `chances` is the forecast's chance of winning each category, by the
    league's name for it: a category league's pickups and drops are then
    weighed on the categories still in play (`worth.Targeting`). `their_adds`
    is your opponent's adds left this week, which it could stream with. `win`
    is the forecast's chance of winning the week: one all but decided spends
    its adds on the season (`actions.Plan.decided`).

    The wire is enrichment here: one that will not load (a sync that has not
    carried it) leaves the week's rows and starts standing, with nothing to stream.
    Nobody you already have a claim waiting on (`claimed`, by Yahoo key) is suggested again,
    and nobody `untouchable` is offered as a drop. Each player's own news says who is in trade talk
    (`news.talked`), which a keeper, and a slumping drop, are weighed against; enrichment, like every feed.
    """
    try:
        free_agents = reads.wire(yahoo, reads.STREAM_DEPTH)
    except FrontOfficeError as e:
        logger.warning(f"Weighing the week without the wire, which would not load: {e}")
        free_agents = []
    weights = reads.weights(league, yahoo)
    averages = {**(shown or {}), **reads.carried(free_agents)}
    readings = read_week(
        feeds, yahoo, weights, [*roster, *theirs, *free_agents], start, end, also or [], averages, days=days
    )
    today = feeds.today(start, end)
    plan = plan_for(
        feeds,
        yahoo,
        (roster, theirs),
        free_agents,
        readings,
        weights,
        start,
        end,
        chances,
        their_adds,
        current_week=league.current_week or 0,
    )
    open_wire = [p for p in free_agents if p.player_key not in claimed]
    talked = [*roster, *open_wire]
    found = feeds.team_news(talked)
    everyone = [r.player.name for r in readings.values()]
    # Every rostered player's own news, read in full: whom the list could let go, and whom to tell of.
    readings = _talked(readings, nba_news.talked(found, talked, feeds.player_news(roster), everyone))
    plan = replace(plan, untouchable=frozenset(untouchable), win=win)
    later = _playoffs(feeds, yahoo, league, roster, open_wire, readings, weights)
    items = actions.build(roster, open_wire, readings, adds_left, weights is not None, today, plan, later)
    # A keeper's own news, read in full, for the few the list names: a story his club's feed cut short can still
    # put him in trade talk, and the list is weighed again where one does.
    named = [p for p in open_wire if p.player_key in _keepers(items) and not readings[p.player_key].talk]
    if told := nba_news.talked(found, named, feeds.player_news(named), everyone):
        readings = _talked(readings, told)
        items = actions.build(roster, open_wire, readings, adds_left, weights is not None, today, plan, later)
    return Decided(readings, items, plan.volume, plan.streams, streamed_games(items, roster, readings, plan))


def streamed_games(
    items: Sequence[Action], roster: Sequence[Player], readings: Mapping[str, Reading], plan: actions.Plan
) -> dict[str, tuple[tuple[Player, int], ...]]:
    """Each streamer on the list (`actions.STREAM`), by key, as the games it moves this week: the nights the
    pickup would start in the drop's place (`lineup.open_nights`) added, the nights the lineup would seat nobody
    else in the drop's (`lineup.needed_nights`) taken off. Without a week to place them, each one's games left."""
    backs = {key: r.back for key, r in readings.items()}
    week = plan.week
    found: dict[str, tuple[tuple[Player, int], ...]] = {}
    for item in items:
        pickup = readings.get(item.player_id)
        if item.pickup != "streamer" or not item.key.startswith(actions.STREAM) or pickup is None:
            continue
        drop = readings.get(item.drop) if item.drop else None
        rest = [p for p in roster if p.player_key != item.drop]
        added = len(nba_lineup.open_nights(pickup.player, rest, week, backs)) if week else pickup.games or 0
        lost = 0
        if drop is not None:
            lost = len(nba_lineup.needed_nights(drop.player, roster, week, backs)) if week else drop.games or 0
        found[item.key] = ((pickup.player, added), *([(drop.player, -lost)] if drop is not None and lost else []))
    return found


def read_week(
    feeds: Feeds,
    yahoo: YahooSource,
    weights: Mapping[str, float] | None,
    players: Sequence[Player],
    start: date,
    end: date,
    also: Sequence[Player] | None = None,
    averages: Mapping[str, PrintedLine] | None = None,
    days: nba_day.DayLog | None = None,
    punted: frozenset[str] = frozenset(),
) -> dict[str, Reading]:
    """Each of `players`' week between `start` and `end`, by Yahoo's key (`worth.read`), and `also`'s.

    Each carries Yahoo's average over his last month from `averages`, which
    is shown beside the week and never weighed in it.

    His games are his club's left, none while he is ruled out, or those from
    the day ESPN expects him back — none for a player out several games whose
    return the report leaves open (`reads.doubts`). A category league values a game across
    the categories it scores, less any your build `punted`, scaled over `players` alone.

    With the day log (`days`), each injury ESPN's report gives is kept as it is seen (`day.record_injuries`), so a
    keeper's history keeps its body part once the report drops it, and a missed night his record calls rest is no
    absence (`day.rest_of`).
    """
    pool = {p.player_key for p in players}
    unique = list({p.player_key: p for p in [*players, *(also or [])]}.values())
    projections = feeds.projections(start, end)
    clubs = feeds.games.get_remaining_games_bulk([p.team for p in unique], start, end)
    reports = feeds.reports()
    hurt = reads.injuries(unique, reports)
    scores = feeds.scores()
    doubted = reads.doubts(unique, reports, scores)
    returns = {key: back for key, back in reads.returns(unique, reports).items() if key not in doubted}
    provisional = bool(feeds.games.unscheduled(start, end))
    stats = {p.player_key: feeds.form.get_player_stats(p.name) for p in unique}
    projected = {
        p.player_key: projections.find(p.name, p.team, stats[p.player_key]) if projections else None for p in unique
    }
    per_game = (
        nba_worth.per_game(stats[p.player_key], projected[p.player_key]) for p in unique if p.player_key in pool
    )
    value, found = reads.valuer(yahoo, weights, [line for line in per_game if line], punted)
    readings = (
        nba_worth.read(
            p,
            stats[p.player_key],
            projected[p.player_key],
            value,
            counted(feeds.playable(p, clubs, returns.get(p.player_key), end), p.player_key in doubted),
            provisional,
            returns.get(p.player_key),
            healthy=not p.status and hurt.of(p.player_key) is None,
        )
        for p in unique
    )
    shown = averages or {}
    kept, rests = history(days, unique, hurt, start)
    return {
        r.player.player_key: replace(
            r,
            weak=tuple(nba_worth.weakest(r.line, found)),
            average=shown.get(r.player.player_key),
            streak=nba_worth.swings(r.streak, found),
            shooting=nba_worth.shooting(stats[r.player.player_key], projected[r.player.player_key], found),
            missed=doubted.get(r.player.player_key, 0),
            availability=availability(scores, r.player.name, rests.get(r.player.player_key)),
            injury=report.injury if (report := hurt.of(r.player.player_key)) else remembered(kept, r.player),
            taking=taking(scores, r.player),
        )
        for r in readings
    }


def _talked(readings: Mapping[str, Reading], talk: Mapping[str, str]) -> dict[str, Reading]:
    """`readings` with each one's trade talk (`news.talked`) where it has some."""
    return {key: replace(r, talk=talk[key]) if key in talk else r for key, r in readings.items()}


def _keepers(items: Sequence[Action]) -> set[str]:
    """The keepers a to-do list names, by Yahoo key, each item's runner-up among them."""
    return {p.player_id for item in items if item.pickup == "keeper" for p in item.players or [] if p.side == "in"}


HISTORY = timedelta(weeks=FORM_WEEKS)
"""How far back kept statuses are read for a rest night: the box scores' window."""


def history(
    days: nba_day.DayLog | None, players: Sequence[Player], hurt: PlayerInjuries, start: date
) -> tuple[dict[str, list[nba_day.Hurt]], dict[str, Rest]]:
    """Each player's kept injuries, today's report kept among them, and what calls a missed night of his a rest
    (`day.rest_of`); none of either without the day log."""
    if days is None:
        return {}, {}
    today = datetime.now(PACIFIC).date()
    seen = {p.player_key: (report.injury, report.comment) for p in players if (report := hurt.of(p.player_key))}
    kept = nba_day.record_injuries(days, today, seen)
    logged = {day: nba_day.recorded(days, day) for day in nba_day.days(min(start, today) - HISTORY, today)}
    rests = {
        p.player_key: nba_day.rest_of(
            kept.get(p.player_key, []),
            {day: found[p.player_key] for day, found in logged.items() if p.player_key in found},
        )
        for p in players
    }
    return kept, rests


def remembered(kept: Mapping[str, Sequence[nba_day.Hurt]], player: Player) -> str:
    """The injury last kept for him that was no rest night: his history's body part, once ESPN drops the report."""
    return next((h.injury for h in reversed(kept.get(player.player_key, [])) if not h.rest), "")


def counted(games: int | None, doubted: bool) -> int | None:
    """His games, or none where his return is in doubt (`reads.doubts`); None where the schedule would not load."""
    return 0 if doubted and games is not None else games


def plan_for(
    feeds: Feeds,
    yahoo: YahooSource,
    sides: tuple[Sequence[Player], Sequence[Player]],
    free_agents: Sequence[Player],
    readings: Mapping[str, Reading],
    weights: Mapping[str, float] | None,
    start: date,
    end: date,
    chances: Mapping[str, float] | None = None,
    their_adds: int = 0,
    current_week: int = 0,
) -> actions.Plan:
    """What weighs a pickup beyond the readings (`actions.Plan`): the nights left and the lineup's slots,
    teammates due back — whose splits are valued on the readings' own scale — and the games each side can start.

    No week where the settings list no lineup slots, lineups are set for the
    week, or the schedule will not load: pickups are then weighed on every
    game their clubs have left. A category league with `chances` weighs each
    category by how winnable it is this week, on the readings' own scales.
    The race in games counts what your opponent's `their_adds` could still
    stream in from the same wire (`lineup.streamed`). A keeper is weighed on
    what your roster is short of (`worth.needs`) — against the league's teams
    through `current_week` (`season_standing`) — and the settings' roster
    and injured slots say which are open now.
    """
    roster, theirs = sides
    pool = [*roster, *theirs, *free_agents]
    lines = [r.line for p in pool if (r := readings.get(p.player_key)) and r.line]
    value, found = reads.valuer(yahoo, weights, lines)
    returning = feeds.leaning(free_agents, pool, weights, value)
    targeting = nba_worth.Targeting.of(found, chances) if found and chances else None
    active = [p for p in roster if p.slot not in INJURED_SLOTS]
    standing = season_standing(yahoo, found, current_week) or nba_worth.pool_standing(
        found, [r.line for p in active if (r := readings.get(p.player_key))]
    )
    needs = nba_worth.needs(found, standing) if found else None
    rules = yahoo.settings()
    plain = actions.Plan(
        returning=returning,
        targeting=targeting,
        needs=needs,
        priority=yahoo.get_user_team().waiver_priority,
        open_spots=max(0, rules.roster_size - len(active)) if rules.roster_size else 0,
        reserve=open_reserve(rules.slots, roster),
    )
    slots = nba_lineup.slots(rules.slots)
    if not slots or rules.weekly_lineups:
        return plain
    try:
        left = feeds.games.games_left(start, end)
    except FrontOfficeError as e:
        logger.warning(f"Weighing pickups on games left, without the nights: {e}")
        return plain
    week = nba_lineup.Week(left, slots, datetime.now(PACIFIC).date(), end)
    backs = {key: r.back for key, r in readings.items()}
    volume = (nba_lineup.starts(roster, week, backs), nba_lineup.starts(theirs, week, backs))
    owned = {p.player_key for p in [*roster, *theirs]}
    wire = [p for p in free_agents if p.player_key not in owned]
    streams = nba_lineup.streamed(theirs, wire, week, backs, their_adds)
    return replace(plain, week=week, volume=volume, streams=streams)


def _playoffs(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    roster: Sequence[Player],
    wire: Sequence[Player],
    readings: Mapping[str, Reading],
    weights: Mapping[str, float] | None,
) -> actions.Later | None:
    """The playoff adds (`playoff_streams`), read on each player's run over the playoff weeks left; None before the
    playoffs are near, in a league without them, or where the settings will not load (enrichment)."""
    try:
        season = playoff_streams.Season(yahoo.settings().playoff_start_week, league.current_week or 0)
    except FrontOfficeError as e:
        logger.warning(f"Weighing the week without playoff adds, the settings would not load: {e}")
        return None
    if not season.near:
        return None
    runs = playoff_runs(feeds, yahoo, league, [*roster, *wire], weights)
    free = [r for p in wire if (r := readings.get(p.player_key))]

    def later(after: Sequence[Player], room: int, spots: int, keep: set[str]) -> list[Action]:
        return playoff_streams.to_do(after, free, readings, runs, room, keep, weights is not None, season, spots)

    return later


def season_standing(yahoo: YahooSource, found: Mapping[str, nba_worth.Scale], week: int) -> dict[str, float]:
    """Where your season stands in each category against the league's other teams (`worth.league_standing`), from
    the standings' season totals a game played (`worth.team_rates`).

    The standings count every game to date, this week's too, so the games are
    each team's `completed_games` summed over the scoreboards of weeks 1 to
    `week`. Where those will not load, every team is read on its totals as
    printed: a few games apart, a team's counts differ by a few percent.

    Enrichment: empty where the standings will not load or carry no totals, and the roster is then read against
    the week's pool instead.
    """
    if not found:
        return {}
    try:
        teams = yahoo.standings()
    except FrontOfficeError as e:
        logger.warning(f"Reading the roster's needs against the pool, without the standings: {e}")
        return {}
    mine = next((t for t in teams if t.is_mine), None)
    if mine is None:
        return {}
    played = games_played(yahoo, week)
    rates = {t.team_key: nba_worth.team_rates(t.season, played.get(t.team_key, 0)) for t in teams}
    return nba_worth.league_standing(found, rates[mine.team_key], [rates[t.team_key] for t in teams if t is not mine])


def games_played(yahoo: YahooSource, week: int) -> dict[str, int]:
    """Each team's games played this season to date, by key: its `completed_games` over weeks 1 to `week`.

    Enrichment: empty where any scoreboard will not load, or before the season's first week: no team is then
    read a game at a time.
    """
    if week < 1:
        return {}
    try:
        weeks = yahoo.matchups(list(range(1, week + 1)))
    except FrontOfficeError as e:
        logger.warning(f"Reading the standings on season totals, without games played: {e}")
        return {}
    played: dict[str, int] = {}
    for pairings in weeks.values():
        for pairing in pairings:
            for side in (pairing.mine, pairing.opponent):
                played[side.team_key] = played.get(side.team_key, 0) + side.games
    return played


def open_reserve(slots: Mapping[str, int], roster: Sequence[Player]) -> tuple[str, ...]:
    """The injured slots the settings give a team that nobody on `roster` holds, once per place: ('IL',)."""
    held = Counter(p.slot for p in roster)
    return tuple(slot for slot in sorted(INJURED_SLOTS) for _ in range(max(0, slots.get(slot, 0) - held[slot])))


def valued(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    players: Sequence[Player],
    weights: Mapping[str, float] | None,
    punted: frozenset[str] = frozenset(),
) -> dict[str, Reading]:
    """Each of `players`' week, a category league's read on the week's own scale: the pool the to-do list weighs,
    so a value reads alike — less the categories your build `punted`.

    That pool is both rosters of this week's matchup and the top of the wire
    (`decide`); `players` are read on it without joining it. A points league's
    fantasy points need no scale, so `players` are their own pool. Enrichment:
    none between seasons, in a week without a matchup, or where a read fails —
    the table stands, its values dashed and in its own order.
    """
    week = league.current_week
    if not week:
        return {}
    try:
        team = yahoo.get_user_team()
        found = yahoo.pairing(team.team_key, week)
        if found is None:
            return {}
        if weights:
            return read_week(feeds, yahoo, weights, players, found.start, found.end, punted=punted)
        pool = [
            *yahoo.roster(team.team_key),
            *yahoo.roster(found.opponent.team_key),
            *reads.wire(yahoo, reads.STREAM_DEPTH),
        ]
        return read_week(feeds, yahoo, None, pool, found.start, found.end, players, punted=punted)
    except FrontOfficeError as e:
        logger.warning(f"Showing players without their value a game: {e}")
        return {}


def week_valuer(
    feeds: Feeds, yahoo: YahooSource, weights: Mapping[str, float] | None, found: Pairing
) -> tuple[nba_worth.Valuer, dict[str, nba_worth.Scale]] | None:
    """What a game is worth on the week's scale — fantasy points, or a category league's value across the pool —
    and each category's scale over it (none in a points league).

    The pool is the to-do list's (`decide`): both rosters of this week's
    matchup and the top of the wire, most of it read already by the page
    the drawer opened from. None where it will not load.
    """
    if weights:
        return nba_worth.points_value(weights), {}
    try:
        pool = [
            *yahoo.roster(found.mine.team_key),
            *yahoo.roster(found.opponent.team_key),
            *reads.wire(yahoo, reads.STREAM_DEPTH),
        ]
        projections = feeds.projections(found.start, found.end)
        lines: list[Line] = []
        for p in once(pool):
            stats = feeds.form.get_player_stats(p.name)
            projected = projections.find(p.name, p.team, stats) if projections else None
            if line := nba_worth.per_game(stats, projected):
                lines.append(line)
        return reads.valuer(yahoo, None, lines)
    except FrontOfficeError as e:
        logger.warning(f"Showing the drawer without a value a game: {e}")
        return None


MARKET_RECENT = 5
"""The games a player's recent run is read over for his price: his last five, a week and a half of his club's."""

MARKET_SEASON = 10
"""The fewest games a season — this one or the last — is read from for his price: fewer is a run, not a season."""

MARKET_MARGIN = 1.0
"""How far, in a category league's value a game, a run must sit over or under his season to be a price to sell or
buy: one category's spread, all of it in one category or spread across several."""


@dataclass(frozen=True)
class Market:
    """What each player gave a game for his price, by key, in what measure, and the margin it is read by: none in
    a points league, which is read by share."""

    figures: dict[str, market_reads.Figures]
    measure: str
    margin: float | None


def market_figures(
    feeds: Feeds,
    yahoo: YahooSource,
    players: Sequence[Player],
    weights: Mapping[str, float] | None,
    punted: frozenset[str] = frozenset(),
) -> Market | None:
    """Each player's last few games, this season and last, a game in the league's scoring — fantasy points, or a
    category league's value scaled across `players`' seasons, less the categories your build `punted`; none for one
    with too few games.

    None where the seasons will not load.
    """
    try:
        seasons = {p.player_key: list(feeds.seasons(p).values()) for p in players}
    except FrontOfficeError as e:
        logger.warning(f"Reading no player's price: {e}")
        return None

    def per_game(found: NBASeason | None) -> Line | None:
        return line(found.totals, games=found.games) if found is not None and found.games >= MARKET_SEASON else None

    now = {key: per_game(found[0]) if found else None for key, found in seasons.items()}
    before = {key: per_game(found[1]) if len(found) > 1 else None for key, found in seasons.items()}
    if weights:
        value, measure, margin = nba_worth.points_value(weights), "pts", None
    else:
        scored = reads.kept(yahoo.settings().categories, punted)
        value, measure, margin = (
            nba_worth.category_value(scored, [found for found in now.values() if found]),
            "value",
            MARKET_MARGIN,
        )
    figures = {}
    for player in players:
        games = feeds.recent(player)[:MARKET_RECENT]
        season = now[player.player_key]
        if season is None or len(games) < MARKET_RECENT:
            continue
        prior = before[player.player_key]
        figures[player.player_key] = market_reads.Figures(
            recent=value(nine_cat(games)), season=value(season), prior=value(prior) if prior else None
        )
    return Market(figures, measure, margin)


def with_market(
    feeds: Feeds,
    yahoo: YahooSource,
    rows: Sequence[PlayerCard],
    players: Sequence[Player],
    weights: Mapping[str, float] | None,
    punted: frozenset[str] = frozenset(),
) -> list[PlayerCard]:
    """Each row with the call on his price (`market_reads`) from his figures (`market_figures`), under your build.

    Enrichment: rows unchanged where the seasons will not load.
    """
    found = market_figures(feeds, yahoo, players, weights, punted)
    if found is None:
        return list(rows)
    anchor = views.FANTASY_POINTS if weights else views.VALUE
    return market_reads.with_reads(rows, found.figures, found.measure, found.margin, anchor)
