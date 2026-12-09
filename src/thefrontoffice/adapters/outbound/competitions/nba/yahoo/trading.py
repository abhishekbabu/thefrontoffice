"""Trades in NBA on Yahoo: one proposal priced for the scout, and the season's market of trades near even.

Each reads the league through the provider's readers (`feeds`, a league's
`yahoo`); the market searches on the rosters' week (`weighing.read_week`) and
every week left (`market.build`), each player priced on his season's reading (`strength.profile`), a return in
doubt counted from a week later (`doubted`), and each trade's players' pricing and trade talk said on it.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from thefrontoffice.adapters.outbound.competitions import needs as shared_needs
from thefrontoffice.adapters.outbound.competitions import untouchables
from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba import forecast as nba_forecast
from thefrontoffice.adapters.outbound.competitions.nba import league as nba_league
from thefrontoffice.adapters.outbound.competitions.nba import lineup as nba_lineup
from thefrontoffice.adapters.outbound.competitions.nba import market as nba_market
from thefrontoffice.adapters.outbound.competitions.nba import news as nba_news
from thefrontoffice.adapters.outbound.competitions.nba import prompt, views
from thefrontoffice.adapters.outbound.competitions.nba import strength as nba_strength
from thefrontoffice.adapters.outbound.competitions.nba import worth as nba_worth
from thefrontoffice.adapters.outbound.competitions.nba.context import PlayerContextBuilder
from thefrontoffice.adapters.outbound.competitions.nba.form import nine_cat
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import INJURED_SLOTS, PACIFIC, POSITIONS, amount, eligible
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import perceived as nba_perceived
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import reads, weighing
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.feeds import Feeds
from thefrontoffice.adapters.outbound.competitions.perceived import (
    FORGETFUL,
    PENDING,
    UNRECORDED,
    OfferLog,
    RankLog,
    keep_reports,
)
from thefrontoffice.adapters.outbound.competitions.seeds import seed
from thefrontoffice.adapters.outbound.competitions.trade_log import Made, logged
from thefrontoffice.adapters.outbound.competitions.trades import resolve_sides
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource, once
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague, YahooPlayer
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import (
    Build,
    CompetitionContext,
    Offer,
    PerceivedMarket,
    SeasonInput,
    TeamNeeds,
    TeamRecord,
    TradeLog,
    TradeMarket,
    TradeProposal,
    TradeWindow,
)

logger = logging.getLogger(__name__)


def context(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    proposal: TradeProposal,
    untouchable: frozenset[str] = frozenset(),
) -> CompetitionContext:
    """Price both sides of a trade against the current roster, in the league's own scoring.

    A player given away that the manager marked `untouchable`, by Yahoo key, is named to the model and on the
    context, never refused: the manager proposed it.
    """
    weights = reads.weights(league, yahoo)
    builder = PlayerContextBuilder(feeds.form, feeds.games, weights)
    giving, receiving = resolve_sides(proposal, lambda name: reads.find_player(yahoo, name))

    my_team = yahoo.get_user_team()
    week = yahoo.get_matchup(my_team.team_key)

    # Not enrichment: a trade is judged against the roster it changes, and
    # one judged without it is an answer to a different question.
    rostered = yahoo.roster(my_team.team_key)
    returns = reads.returns([*rostered, *giving, *receiving], feeds.reports())
    found = feeds.team_news([*rostered, *giving, *receiving])
    roster = nba_news.lines_with_team_news(
        builder.build_player_lines(rostered, week.start if week else None, week.end if week else None, returns=returns),
        rostered,
        found,
    )
    team_news = nba_news.block(found, [*giving, *receiving, *rostered])

    kept = frozenset(p.name for p in giving if p.player_key in untouchable)
    text = prompt.trade(
        giving=builder.build_context_for_players(giving, returns=returns)
        + "".join(f"- NOTE: {line}\n" for line in untouchables.given(kept)),
        receiving=builder.build_context_for_players(receiving, returns=returns),
        week=week,
        roster="".join(roster.values()),
        weights=weights,
        team_news=team_news,
    )
    return CompetitionContext(
        prompt=text, situation=prompt.matchup(week, weights) + team_news, roster_lines=roster, untouchable=kept
    )


def market(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    untouchable: frozenset[str] = frozenset(),
    days: nba_day.DayLog | None = None,
    build: Build | None = None,
    ranks: RankLog = FORGETFUL,
    offers: OfferLog = UNRECORDED,
) -> TradeMarket | None:
    """The rest of the season, and every trade near even in worth that improves your weeks (`market.build`), yours
    counted on the categories `build` keeps.

    None between seasons, once the regular season is over, and past the
    trade deadline the league's settings name. A category league is
    searched where a week counts as one win (Yahoo's "H2H Cat One"), which
    is what its table and the season's simulation count.

    Raises:
        UnsupportedError: a league whose table counts every category, scores only a best game, or whose points
            settings carry no weights.
        PlatformError: the schedule would not load.
    """
    found = _league(feeds, yahoo, league, untouchable, days, build, ranks=ranks, offers=offers)
    return nba_market.build(found) if found is not None else None


def odds(feeds: Feeds, yahoo: YahooSource, league: YahooLeague, days: nba_day.DayLog | None = None) -> dict[str, float]:
    """Your chance of taking each category a regular-season week left, by the league's name (`market.odds`), from the
    same week simulation the trades are priced on — read past the trade deadline too, and in a league whose table
    counts every category, neither of which changes a week's chances; none in a points league, between seasons or
    once the regular season is over.

    Raises:
        UnsupportedError: a league scoring only a best game.
        PlatformError: the schedule would not load.
    """
    found = _league(feeds, yahoo, league, frozenset(), days, pricing=False)
    if found is None:
        return {}
    names = [category.name for category in yahoo.settings().categories]
    chances = nba_market.odds(found)
    return dict(zip(names, chances, strict=True)) if chances else {}


def offer(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    offered: Offer,
    days: nba_day.DayLog | None = None,
    build: Build | None = None,
    ranks: RankLog = FORGETFUL,
    offers: OfferLog = UNRECORDED,
) -> TradeMarket | None:
    """The rest of the season with one trade offered priced (`market.offer`); None when `market` is.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: the offer names a team or a player not where it says.
        UnsupportedError, PlatformError: as `market` raises them.
    """
    found = _league(feeds, yahoo, league, frozenset(), days, build, ranks=ranks, offers=offers)
    return nba_market.offer(found, offered) if found is not None else None


def counter(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    offered: Offer,
    untouchable: frozenset[str],
    days: nba_day.DayLog | None = None,
    build: Build | None = None,
    ranks: RankLog = FORGETFUL,
    offers: OfferLog = UNRECORDED,
) -> TradeMarket | None:
    """The rest of the season with the counters to one offer (`market.counter`), none giving an untouchable; None
    when `market` is.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: the offer names a team or a player not where it says.
        UnsupportedError, PlatformError: as `market` raises them.
    """
    found = _league(feeds, yahoo, league, untouchable, days, build, ranks=ranks, offers=offers)
    return nba_market.counter(found, offered) if found is not None else None


def shop(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    player_id: str,
    team_id: str | None,
    days: nba_day.DayLog | None = None,
    build: Build | None = None,
    ranks: RankLog = FORGETFUL,
    offers: OfferLog = UNRECORDED,
) -> TradeMarket | None:
    """The rest of the season with the trades giving one of your players (`market.shop`); None when `market` is.

    Raises:
        TeamNotFoundError, PlayerNotFoundError: `team_id` or `player_id` is not where it says.
        UnsupportedError, PlatformError: as `market` raises them.
    """
    found = _league(feeds, yahoo, league, frozenset(), days, build, ranks=ranks, offers=offers)
    return nba_market.shop(found, player_id, team_id) if found is not None else None


def season_input(
    feeds: Feeds, yahoo: YahooSource, league: YahooLeague, days: nba_day.DayLog | None = None
) -> SeasonInput | None:
    """The rest of the regular season the trades are priced on (`market.season`), read past the deadline too; None
    between seasons, once the regular season is over, and where a week is not one result — every category counted in
    the table, or only a best game scored.

    Raises:
        PlatformError: the schedule would not load.
    """
    rules = yahoo.settings()
    if rules.best_game or reads.results_a_week(league, rules) != 1:
        return None
    found = _league(feeds, yahoo, league, frozenset(), days, pricing=False)
    return nba_market.season(found) if found is not None else None


def window(yahoo: YahooSource, league: YahooLeague) -> TradeWindow:
    """Whether the league takes trades today (Pacific, as the league schedules): its deadline from its settings, a
    season under way, and a regular season still to play."""
    current = league.current_week
    rules = yahoo.settings()
    deadline = rules.trade_end
    return TradeWindow.reading(
        deadline=deadline,
        deadline_passed=deadline is not None and datetime.now(PACIFIC).date() > deadline,
        season_under_way=bool(current),
        regular_season_over=not rules.playoff_start_week or (current or 0) >= rules.playoff_start_week,
    )


def _league(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    untouchable: frozenset[str],
    days: nba_day.DayLog | None,
    build: Build | None = None,
    *,
    pricing: bool = True,
    ranks: RankLog = FORGETFUL,
    offers: OfferLog = UNRECORDED,
) -> nba_market.League | None:
    """Everything a trade is measured against, read once, your weeks on the categories `build` keeps; None where
    the league takes no trade now. Not `pricing` a trade — reading a week's chances only — the deadline and a
    table counting every category do not matter, and only the regular season being over does."""
    if pricing and not window(yahoo, league).open:
        return None
    current = league.current_week or 0
    rules = yahoo.settings()
    if not current or not rules.playoff_start_week or current >= rules.playoff_start_week:
        return None
    categories = reads.judged_on(league, rules) if pricing else reads.weighed_on(league, rules)
    mine = yahoo.get_user_team().team_key
    standings = yahoo.standings()
    drawn = yahoo.matchups(list(range(current, league.last_week(current) + 1)))
    dates = nba_league.week_dates(drawn)
    if current not in dates:
        return None
    rosters = yahoo.rosters([team.team_key for team in standings])
    try:
        wire = reads.wire(yahoo, reads.STREAM_DEPTH)
    except FrontOfficeError as e:
        logger.warning(f"Pricing trades without the wire, which would not load: {e}")
        wire = []
    players = once(p for roster in [*rosters.values(), wire] for p in roster)
    weights = reads.weights(league, yahoo)
    start, end = dates[current]
    readings = weighing.read_week(feeds, yahoo, weights, players, start, end, days=days)
    returns = doubted(reads.returns(players, feeds.reports()), readings, datetime.now(PACIFIC).date())
    talk = nba_news.talked(feeds.team_news(players), players, others=[p.name for p in players])
    weeks = [
        nba_market.Week(
            week=week,
            days={p.player_key: frozenset(nba_strength.nights(p, games, returns.get(p.player_key))) for p in players},
            pairs=[(found.mine.team_key, found.opponent.team_key) for found in drawn.get(week, [])],
        )
        for week, (first, last) in sorted(dates.items())
        for games in [
            feeds.games.games_left(first, last) if week == current else feeds.games.games_between(first, last)
        ]
    ]
    this_week = {
        side.team_key: nba_strength.banked(side, categories, points=weights is not None)
        for found in drawn.get(current, [])
        for side in (found.mine, found.opponent)
    }
    return nba_market.League(
        mine=mine,
        teams=[
            TeamRecord(t.team_key, t.name, s.wins, s.losses, s.ties, amount(s.points_for))
            for t in standings
            if (s := t.standing) is not None
        ],
        rosters=rosters,
        profiles={
            key: nba_strength.profile(reading, feeds.recent(reading.player), weights)
            for key, reading in readings.items()
        },
        weeks=weeks,
        playoff_start=rules.playoff_start_week,
        spots=rules.playoff_teams,
        slots=rules.starting or nba_forecast.active_slots(*rosters.values()),
        lineup=nba_lineup.slots(rules.slots),
        roster_size=rules.roster_size,
        categories=categories,
        banked=this_week,
        wire=wire,
        weekly=rules.weekly_lineups,
        deadline=rules.trade_end,
        seed=seed(league.league_key, current),
        untouchable=untouchable,
        form={key: found for key, reading in readings.items() if (found := views.priced(reading, weights is not None))},
        talk=talk,
        punted=frozenset(
            scored.label
            for category, scored in zip(rules.categories, categories, strict=False)
            if build is not None and category.name in build.punted
        ),
        perceived=(
            _perceived(feeds, yahoo, league, rosters, ranks, offers, returns=returns, weeks_left=len(dates))
            if pricing
            else None
        ),
    )


def watch_offers(yahoo: YahooSource, league: YahooLeague, offers: OfferLog) -> int:
    """Record the offers waiting on your team now and settle any gone since (`perceived.observe`); how many still wait.

    Raises:
        PlatformError: your team, its offers or the league's moves would not load.
    """
    nba_perceived.observe(
        yahoo, league, nba_perceived.completed(yahoo), offers=offers, today=datetime.now(PACIFIC).date()
    )
    return sum(1 for offer in offers.offers(league.league_key) if offer.status == PENDING)


def perceived_market(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    ranks: RankLog,
    offers: OfferLog = UNRECORDED,
    earlier: Sequence[tuple[YahooSource, YahooLeague]] = (),
) -> PerceivedMarket | None:
    """How the league's managers see its players today, and saw them on each completed trade's day
    (`perceived.perceived`), today's signals kept in `ranks` and the offers seen waiting in `offers`; with each of the
    league's `earlier` seasons as its managers saw it (`perceived.earlier`). None where Yahoo's ranks would not load.

    Raises:
        PlatformError: the league's teams or rosters would not load.
    """
    rosters = yahoo.rosters([team.team_key for team in yahoo.teams()])
    players = [p for roster in rosters.values() for p in roster]
    current = league.current_week or 0
    weeks_left = league.last_week(current) - current + 1 if current else 0
    found = _perceived(
        feeds,
        yahoo,
        league,
        rosters,
        ranks,
        offers,
        returns=reads.returns(players, feeds.reports()),
        weeks_left=weeks_left,
    )
    if found is None:
        return None
    today = datetime.now(PACIFIC).date()
    seasons = (
        nba_perceived.earlier(source, past, ages=lambda name: _age(feeds, name), today=today)
        for source, past in earlier
    )
    return replace(found, earlier=tuple(season for season in seasons if season is not None))


def _perceived(
    feeds: Feeds,
    yahoo: YahooSource,
    league: YahooLeague,
    rosters: Mapping[str, Sequence[YahooPlayer]],
    ranks: RankLog,
    offers: OfferLog,
    *,
    returns: Mapping[str, date],
    weeks_left: int,
) -> PerceivedMarket | None:
    """The league's perceived market, with what a manager weighs beside each name today (`perceived.weighed`):
    each team's needs where they load, every rostered player's form, age and return. ESPN's report on every rostered
    player is kept for today (`perceived.keep_reports`): the only record of it a trade made today can read later."""
    weights = reads.weights(league, yahoo)
    today = datetime.now(PACIFIC).date()
    rostered = [p for roster in rosters.values() for p in roster]
    keep_reports(ranks, league.league_key, today, reads.injuries(rostered, feeds.reports()).by_player)
    try:
        needs = team_needs(feeds, yahoo, league)
    except FrontOfficeError as e:
        logger.warning(f"Pricing names without each team's needs, which would not load: {e}")
        needs = []
    beside = nba_perceived.weighed(
        yahoo,
        rosters,
        weights=weights,
        returns=returns,
        ages=lambda name: _age(feeds, name),
        needs=needs,
        weeks_left=weeks_left,
        today=today,
    )
    return nba_perceived.perceived(
        yahoo,
        league,
        rosters,
        yahoo.settings().roster_size,
        log=ranks,
        weights=weights,
        today=today,
        beside=beside,
        offers=offers,
        ages=lambda name: _age(feeds, name),
    )


def _age(feeds: Feeds, name: str) -> int | None:
    """His age by Sleeper's catalog; None where it places nobody, gives none, or will not load."""
    try:
        found = feeds.form.profile(name)
    except FrontOfficeError:
        return None
    return found.age if found is not None and found.age else None


DOUBT_DELAY = timedelta(days=7)
"""How far past what the report estimates — or past today, with no estimate — a return in doubt (`Reading.missed`)
is counted from: a matchup week, the span `teammates.RETURN_SOON` reads a return as soon within."""


def doubted(returns: Mapping[str, date], readings: Mapping[str, Reading], today: date) -> dict[str, date]:
    """Each player's return, a doubted one's `DOUBT_DELAY` later: a season is priced from a return he may not make,
    rather than from none, which would price him at nothing."""
    later = {key: (returns.get(key) or today) + DOUBT_DELAY for key, reading in readings.items() if reading.missed}
    return {**returns, **later}


def log(feeds: Feeds, yahoo: YahooSource, league: YahooLeague) -> TradeLog:
    """Every trade your team made this season, each side's games since in the league's scoring.

    A points league counts their fantasy points; a category league their value
    a game (`worth.category_value`), scaled across your roster and each partner's
    as a page's value is across the rosters it reads. A game on the day a trade
    went through, Pacific, is left out: he played it for the side he left.
    """
    # Yahoo names the teams a move went between by their names, not their keys.
    me = yahoo.get_user_team()
    made: list[Made] = []
    names: dict[str, str] = {}
    trades = [move for move in yahoo.transactions() if move.kind == "trade"]
    keys = {team.name: team.team_key for team in yahoo.standings()} if trades else {}
    for move in trades:
        moved = [p for p in move.players if me.name in (p.source, p.destination)]
        partner = next((t for p in moved for t in (p.source, p.destination) if t and t != me.name), None)
        if partner is None:
            continue
        names |= {p.player_key: p.name for p in moved}
        made.append(
            Made(
                when=datetime.fromtimestamp(move.timestamp, UTC),
                team_id=keys.get(partner, partner),
                gave=tuple(p.player_key for p in moved if p.source == me.name),
                got=tuple(p.player_key for p in moved if p.destination == me.name),
            )
        )
    value, by_points = game_value(feeds, yahoo, league, [me.team_key, *(t.team_id for t in made)] if made else [])

    def scored(player_key: str, trade: Made) -> tuple[float, int]:
        games = games_after(feeds, value, names[player_key], trade.when.astimezone(PACIFIC).date())
        return sum(games), len(games)

    teams = {key: name for name, key in keys.items()}
    return logged(
        made,
        measure="points" if by_points else "value",
        team=lambda key: teams.get(key, key),
        name=lambda key: names.get(key, key),
        scored=scored,
    )


def game_value(
    feeds: Feeds, yahoo: YahooSource, league: YahooLeague, teams: Sequence[str]
) -> tuple[nba_worth.Valuer | None, bool]:
    """What a game is worth in the league's scoring, and whether that is fantasy points.

    A points league needs nothing more; a category league's value is scaled across `teams`' rosters, as a
    page's value is across the rosters it reads. None in a category league with no team to scale across.
    """
    weights = reads.weights(league, yahoo)
    value = reads.points_valuer(weights)
    if value is None and teams:
        pool = [p for team in dict.fromkeys(teams) for p in yahoo.roster(team)]
        lines = [line for p in once(pool) if (line := nba_worth.per_game(feeds.form.get_player_stats(p.name), None))]
        value, _ = reads.valuer(yahoo, None, lines)
    return value, bool(weights)


def games_after(feeds: Feeds, value: nba_worth.Valuer | None, name: str, day: date) -> list[float]:
    """Each game `name` played after `day` (Pacific), worth what `value` makes of it; nought where nothing prices it."""
    worth = value or (lambda _: 0.0)
    after = day.isoformat()
    return [worth(nine_cat([game])) or 0.0 for game in feeds.form.games(name) if game.date > after]


def team_needs(feeds: Feeds, yahoo: YahooSource, league: YahooLeague) -> list[TeamNeeds]:
    """Every team's needs, yours first (`competitions.needs`), and the players due back from an IL slot with no open
    spot, by ESPN's return.

    A category league reads the categories its season rates a game sit
    furthest under or over the league's in (`worth.team_rates`). A points
    league reads its positions instead: the fantasy points a game its players
    outside an IL slot give at each (`needs.by_position`), on their season's
    line, a player eligible at several split across them.
    """
    rules = yahoo.settings()
    teams = yahoo.standings()
    mine = yahoo.get_user_team().team_key
    weights = reads.weights(league, yahoo)
    rosters = yahoo.rosters([team.team_key for team in teams])
    fewer = set() if weights else {c.name for c in rules.categories if c.fewer_wins}
    if weights:
        stands = shared_needs.standing(
            {key: _points_by_position(feeds, weights, players) for key, players in rosters.items()}
        )
    else:
        played = weighing.games_played(yahoo, league.current_week or 0)
        figures = {}
        for team in teams:
            rates = nba_worth.team_rates(team.season, played.get(team.team_key, 0))
            figures[team.team_key] = {c.name: rates[c.stat_id] for c in rules.categories if c.stat_id in rates}
        stands = shared_needs.standing(figures, fewer)
    returns = reads.returns([p for players in rosters.values() for p in players], feeds.reports())
    today = datetime.now(PACIFIC).date()
    found = []
    for team in teams:
        players = rosters.get(team.team_key, [])
        hurt = [p for p in players if p.slot in INJURED_SLOTS]
        room = rules.roster_size - (len(players) - len(hurt)) if rules.roster_size else len(hurt)
        returning = [shared_needs.Returning(p.player_key, p.name, returns.get(p.player_key)) for p in hurt]
        found.append(
            shared_needs.needs(
                team.team_key,
                team.name,
                stands.get(team.team_key, {}),
                format="points" if weights else "categories",
                is_mine=team.team_key == mine,
                crunched=shared_needs.crunch(returning, room, today),
                fewer_wins=fewer,
            )
        )
    return sorted(found, key=lambda needs: not needs.is_mine)


def _points_by_position(feeds: Feeds, weights: Mapping[str, float], players: Sequence[Player]) -> dict[str, float]:
    """A roster's fantasy points a game at each position (`needs.by_position`): its players outside an IL slot, each
    on his season's line, split across the positions he is eligible at. One with no games yet counts nowhere."""
    value = nba_worth.points_value(weights)
    held = []
    for player in players:
        if player.slot in INJURED_SLOTS:
            continue
        line = nba_worth.per_game(feeds.form.get_player_stats(player.name), None)
        points = value(line) if line else None
        positions = [p for p in POSITIONS if p in eligible(player.position)]
        if points is not None and positions:
            held.append((positions, points))
    return shared_needs.by_position(held)
