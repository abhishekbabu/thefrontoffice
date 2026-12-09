"""NBA on Yahoo.

Head-to-head basketball, won on categories or on fantasy points as the league's
settings say: the forward-looking number is games remaining in the matchup
period crossed with recent form — per category, or summed under the league's
weights — and the budget constraint is the league's weekly add limit.

The ports, and the plumbing that finds the league each one reads. What they read is beside it:
`reads.py` (Yahoo), `feeds.py` (Sleeper and ESPN), `weighing.py` (the week weighed), `scouting.py` (the
scout's prompts), `trading.py` (trades) and `drawn.py` (a player's week in the drawer).
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from thefrontoffice.adapters.outbound.competitions import (
    accuracy,
    adds_plan,
    budget,
    claims,
    deadlines,
    injuries,
    market_reads,
    matchups,
    paging,
    pickups,
    places,
    playoffs,
    schedule_grid,
    scored,
)
from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.nba import absences, defense, drawer, history, pregame, views
from thefrontoffice.adapters.outbound.competitions.nba import actions as nba_actions
from thefrontoffice.adapters.outbound.competitions.nba import day as nba_day
from thefrontoffice.adapters.outbound.competitions.nba import forecast as nba_forecast
from thefrontoffice.adapters.outbound.competitions.nba import league as nba_league
from thefrontoffice.adapters.outbound.competitions.nba import lineup as nba_lineup
from thefrontoffice.adapters.outbound.competitions.nba import news as nba_news
from thefrontoffice.adapters.outbound.competitions.nba import outlook as nba_outlook
from thefrontoffice.adapters.outbound.competitions.nba import planner as nba_planner
from thefrontoffice.adapters.outbound.competitions.nba import week as nba_week
from thefrontoffice.adapters.outbound.competitions.nba import worth as nba_worth
from thefrontoffice.adapters.outbound.competitions.nba.clubs import espn_club
from thefrontoffice.adapters.outbound.competitions.nba.form import FormSource
from thefrontoffice.adapters.outbound.competitions.nba.model import Player, PrintedLine
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    PACIFIC,
    POINTS,
    POSITIONS,
    line,
    playable_from,
    position_filters,
)
from thefrontoffice.adapters.outbound.competitions.nba.strength import club_nights
from thefrontoffice.adapters.outbound.competitions.nba.teammates import Teammate
from thefrontoffice.adapters.outbound.competitions.nba.week import ScheduleSource
from thefrontoffice.adapters.outbound.competitions.nba.worth import Reading, kept_value
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import (
    drawn,
    played,
    reads,
    results,
    scouting,
    trading,
    trending,
    weighing,
)
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.feeds import Feeds
from thefrontoffice.adapters.outbound.competitions.nba.yahoo.playoffs import playoff_runs
from thefrontoffice.adapters.outbound.competitions.perceived import UNRECORDED, OfferLog, RankLog
from thefrontoffice.adapters.outbound.competitions.seeds import seed
from thefrontoffice.adapters.outbound.platforms.espn.client import ESPNSource
from thefrontoffice.adapters.outbound.platforms.espn.types import NBA, InjuryReport
from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperProjectionSource
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.adapters.outbound.platforms.yahoo.auth import YahooLeagueSource
from thefrontoffice.adapters.outbound.platforms.yahoo.client import YahooSource
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import DAY_STANDS, RECENT_AVERAGE, SEASONS_BACK
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Average,
    Pairing,
    YahooLeague,
    YahooTeam,
)
from thefrontoffice.domain.errors import (
    FrontOfficeError,
    LeagueNotFoundError,
    NotFoundError,
    TeamNotFoundError,
    UnsupportedError,
)
from thefrontoffice.domain.models import (
    Action,
    Build,
    ClaimWindow,
    CompetitionContext,
    DayRange,
    Forecast,
    Freshness,
    LeagueSchedule,
    MatchupInput,
    MoveBudget,
    MoveLog,
    Offer,
    Outlook,
    PerceivedMarket,
    PlanInputs,
    PlayedMatchup,
    PlayerCard,
    PlayerDetail,
    PlayerPage,
    PlayerQuery,
    PlayerRef,
    PlayoffRun,
    ProjectedGame,
    Race,
    RosterMove,
    ScheduleGrid,
    SeasonInput,
    SeasonResults,
    Slate,
    Stat,
    Summary,
    TeamNeeds,
    TeamRef,
    TradeLog,
    TradeMarket,
    TradeProposal,
    TradeWindow,
    UsageTrends,
    WeekRange,
    pushed,
)
from thefrontoffice.domain.ports import BuildSource, LeagueRef, UntouchableSource

logger = logging.getLogger(__name__)


def _stood(day: date) -> bool:
    """Whether `day`'s games have all stood, on the league's clock (`paths.DAY_STANDS`): nothing in it moves again."""
    return datetime.now(PACIFIC) >= datetime.combine(day + timedelta(days=1), DAY_STANDS, tzinfo=PACIFIC)


@dataclass(frozen=True)
class _Ahead:
    """The weeks after this one, and what the outlook and the planner read them on."""

    windows: list[nba_outlook.Window]
    roster: Sequence[Player]
    wire: Sequence[Player]
    readings: Mapping[str, Reading]
    returns: Mapping[str, date]
    lineup: tuple[str, ...]
    points: bool = False
    """Whether the readings are the league's points rather than its categories' value."""


class YahooNBAProvider:
    """CompetitionProvider for Yahoo head-to-head basketball, by categories or by points."""

    @staticmethod
    def season_year(now: datetime | None = None) -> int:
        """The NBA season a date belongs to (`league.season_year`)."""
        return nba_league.season_year(now)

    def __init__(
        self,
        *,
        auth: YahooLeagueSource,
        yahoo_for: Callable[[YahooLeague], YahooSource],
        form: FormSource,
        games: ScheduleSource,
        sleeper: SleeperProjectionSource,
        espn: ESPNSource,
        fallback_weekly_adds: int,
        forecast: Callable[[MatchupInput], Forecast],
        untouchable: UntouchableSource,
        builds: BuildSource,
        days: nba_day.DayLog,
        projected: pregame.GameProjectionLog,
        freshness: Callable[[str], Freshness],
        ranks: RankLog,
        offers: OfferLog = UNRECORDED,
    ):
        """Every collaborator from bootstrap, which is the one place a real client is built.

        `yahoo_for` rather than one client because a Yahoo client is bound to a
        league, and every call names the league it reads. `fallback_weekly_adds`
        is the add limit for a league whose settings name none. `form` and
        `games` are both read from Sleeper: each player's recent run, and the
        real games inside a matchup week. `forecast` plays a matchup out — the
        same simulation the week's chance comes from — so a category league's
        pickups weigh the categories still in play. `untouchable` is who the manager
        will not let go, which no drop or trade idea names. `builds` is each league's build, whose punted categories a
        value a game — the wire's Value, a roster's, and the call on a player's price — weighs at nought. `days` is the app's own
        record of each day: statuses and minutes that neither platform keeps for long. `projected` is its record of
        each game's projected line as first read before tip-off, which Sleeper does not serve back. `freshness` says how
        current a league's reads are, by its key, from what is kept of Yahoo. `ranks` is its record of each day's
        ranks, which a trade made that day is priced on once it is past; `offers` its record of the trade offers seen
        waiting, so one turned down is known once it is gone.
        """
        self._auth = auth
        self._yahoo_for = yahoo_for
        self.form = form
        self.games = games
        self.sleeper = sleeper
        self.espn = espn
        self.fallback_weekly_adds = fallback_weekly_adds
        self.forecast = forecast
        self.untouchable = untouchable
        self.builds = builds
        self.days = days
        self.ranks = ranks
        self.offers = offers
        self._freshness = freshness
        self.feeds = Feeds(form=form, games=games, sleeper=sleeper, espn=espn, projected=projected)
        self._found: list[YahooLeague] | None = None

    def _leagues(self) -> list[YahooLeague]:
        """This season's leagues, found once per provider: the first is read when a call names none.

        Raises:
            LeagueNotFoundError: the login plays in no NBA league this season.
        """
        if self._found is None:
            self._found = self._auth.find_leagues(reads.YAHOO_GAME.code, self.season_year())
        if not self._found:
            raise LeagueNotFoundError("no Yahoo NBA leagues for this season")
        return self._found

    def list_leagues(self) -> list[LeagueRef]:
        """Every Yahoo NBA league this login is in."""
        return [
            LeagueRef(
                league_id=lg.league_key,
                name=lg.name,
                detail=lg.league_type,
                public=lg.public,
                url=nba_league.league_url(lg.league_key),
            )
            for lg in self._leagues()
        ]

    def _league(self, league_id: str) -> YahooLeague:
        """The league `league_id` names, or the first when it names none."""
        leagues = self._leagues()
        if not league_id:
            return leagues[0]
        for lg in leagues:
            if lg.league_key == league_id:
                return lg
        raise LeagueNotFoundError(f"Yahoo league {league_id} is not one of yours")

    def _yahoo(self, league_id: str) -> YahooSource:
        """A reader for `league_id`, or for the first league when it names none.

        Resolved on every call rather than remembered: a provider that moved
        itself between leagues answered each request from whichever league the
        previous one had asked for.
        """
        return self._yahoo_for(self._league(league_id))

    def refresh(self, league_id: str) -> int:
        """Drop what is kept of the league that a move or a new week changes, the league list with it."""
        return self._yahoo(league_id).forget()

    def freshness(self, league_id: str) -> Freshness:
        """How current the league's pages are; the first league's where none is named, the only case that looks
        the leagues up."""
        return self._freshness(league_id or self._league(league_id).league_key)

    def _add_limit(self, yahoo: YahooSource) -> int:
        """The league's weekly add limit, as its settings name it, or the configured one where they name none."""
        limit = yahoo.settings().max_weekly_adds
        return self.fallback_weekly_adds if limit is None else limit

    @staticmethod
    def _adds_left(yahoo: YahooSource, team_key: str, limit: int) -> int:
        """What is left of a team's weekly adds, by Yahoo's count of those it has made (`YahooTeam.adds_used`).

        Enrichment: none where the league's teams will not load, so its streaming is not counted.
        """
        try:
            team = next((t for t in yahoo.teams() if t.team_key == team_key), None)
        except FrontOfficeError as e:
            logger.warning(f"Counting the race in games without {team_key}'s adds left: {e}")
            return 0
        return max(0, limit - team.adds_used) if team is not None else 0

    def move_budget(self, league_id: str) -> list[MoveBudget]:
        """The week's adds left against the league's limit, by Yahoo's count of those made this week
        (`YahooTeam.adds_used`), then the waiver budget where the league bids and your place in the waiver order."""
        yahoo = self._yahoo(league_id)
        team = yahoo.get_user_team()
        return [
            budget.adds(team.adds_used, self._add_limit(yahoo)),
            *budget.waivers(_dollars(team.faab_balance), team.waiver_priority),
        ]

    def claim_windows(self, league_id: str, player_ids: Sequence[str]) -> list[ClaimWindow]:
        """Each of `player_ids` on waivers in the wire the week is weighed on: the day Yahoo clears him
        (`rules.playable_from`), and his club's games from today until then."""
        wanted = set(player_ids)
        waiting = [p for p in reads.wire(self._yahoo(league_id)) if p.player_key in wanted]
        today = self.feeds.day()
        found = []
        for player in waiting:
            clears = playable_from(player)
            if clears is None:
                continue
            games = self.games.games_between(today, clears) if clears > today else []
            found.append(claims.window(player.player_key, clears, club_nights(player.team, games), today))
        return found

    def summary(self, league_id: str) -> Summary:
        """The week being played: the add budget, the score, both rosters with each player's week, and the to-do list.

        The list is the IL moves, then starts and pickups weighed on each player's
        worth this week (`actions.build`); with nothing on it, there is no list,
        rather than an empty one claiming there is nothing to do.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        my_team = yahoo.get_user_team()
        roster = yahoo.roster(my_team.team_key)
        limit = self._add_limit(yahoo)
        adds = nba_week.adds(my_team.adds_used, limit)
        week = league.current_week
        decided: list[weighing.Decided] = []

        def read(found: Pairing, theirs: Sequence[Player]) -> Mapping[str, Reading]:
            adds_left = max(0, limit - my_team.adds_used)
            claimed = history.claimed(reads.pending(yahoo, my_team.team_key))
            shown = reads.averages(yahoo, found.mine.team_key, found.opponent.team_key)
            played = self._forecast(league, yahoo, week, found, (roster, theirs)) if week else None
            forecast = played[0] if played else None
            weighed = weighing.decide(
                self.feeds,
                yahoo,
                league,
                roster,
                theirs,
                found.start,
                found.end,
                adds_left,
                shown=shown,
                chances=(forecast.categories or None) if forecast and not league.by_points else None,
                win=forecast.win if forecast else None,
                their_adds=self._adds_left(yahoo, found.opponent.team_key, limit),
                claimed=claimed,
                untouchable=self.untouchable.of(league.league_key),
                days=self.days,
            )
            decided.append(
                replace(weighed, actions=self._swung(weighed.actions, played, roster, found, weighed.streamed))
            )
            return decided[0].readings

        board = self._board(yahoo, league, my_team, week, roster, read) if week else Summary()
        # Without a matchup this week there is no week to weigh anybody on: only the IL moves stand.
        items = self._checked(yahoo, league, decided[0].actions) if decided else nba_week.off_il(roster)
        counted = decided[0].volume if decided else None
        volume = nba_week.volume(*counted, decided[0].streams) if decided and counted else []
        board = nba_week.with_starts(board, counted)
        dated = deadlines.at_kickoff(items or None, board.mine, "tip-off")
        return board.model_copy(update={"headline": [*board.headline, *volume, *adds], "actions": dated})

    def _swung(
        self,
        items: list[Action],
        played: tuple[Forecast, MatchupInput] | None,
        roster: Sequence[Player],
        found: Pairing,
        streamed: Mapping[str, Sequence[tuple[Player, int]]],
    ) -> list[Action]:
        """Each start and each streamer on the list with the close categories it pushes your way (`Action.swings`),
        priced alike in the week's own simulation (`Forecast.swung`): one rule for every move.

        The forecast already seats the best each night, so a start is priced by what taking it back would cost
        (`forecast.undone`); a stream, which the forecast's rosters do not hold, by what making it adds
        (`forecast.moved`: the pickup's starts in, his drop's out). Only a category week the forecast ran; the list
        as it was otherwise, and the starts unpriced on a day outside the week being played.
        """
        if played is None or played[1].categories is None:
            return items
        forecast, matchup = played
        categories = played[1].categories
        today = self.feeds.today(found.start, found.end)
        undone = nba_forecast.undone(items, roster, today, self.feeds.recent, categories.stats) if today else ()
        made = nba_forecast.moved(streamed, self.feeds.recent, categories.stats)
        if not undone and not made:
            return items
        moved = self.forecast(replace(matchup, categories=replace(categories, moves=(*undone, *made))))
        swung = moved.swung
        starts = {m.key for m in undone}
        names = {p.player_key: p.name for p in roster}

        def priced(item: Action) -> Action:
            # A start is priced by taking it back, so what it pushes your way is what undoing it would lose.
            made, unmade = (
                (forecast.categories, swung[item.key]) if item.key in starts else (swung[item.key], forecast.categories)
            )
            update: dict[str, object] = {"swings": pushed(unmade, made), "costs": pushed(made, unmade)}
            chase = (
                nba_forecast.chase(item, forecast.categories, swung[item.key], moved.stat_ranges.get(item.key, {}))
                if item.key in starts
                else None
            )
            if chase is not None:
                who, what = names.get(item.player_id, "him"), chase.category
                update |= {"ranges": chase, "reason": f"Behind in {what}: start {who}, higher ceiling in {what}"}
            return item.model_copy(update=update)

        return [priced(a) if a.key in swung else a for a in items]

    def _checked(self, yahoo: YahooSource, league: YahooLeague, items: list[Action]) -> list[Action]:
        """Each keeper the week weighed on value, turned streamer where his role is an injured starter's who is due
        back (`pickups.checked`): read off his teammates' splits (`Feeds.splits`). Enrichment: the list as weighed
        where the box scores will not load."""
        keepers = {a.player_id for a in items if a.pickup == "keeper"}
        if not keepers:
            return items
        today = self.feeds.day()
        try:
            players = [p for p in reads.wire(yahoo) if p.player_key in keepers]
            splits = self.feeds.splits(players, reads.weights(league, yahoo), self.feeds.reports())
            roles = {
                p.player_key: next(
                    (role for split in splits(p) if pickups.returning(role := split.dependence(), today)), None
                )
                for p in players
            }
        except FrontOfficeError as e:
            logger.warning(f"Keeping the week's keepers without their teammates' splits: {e}")
            return items
        return [pickups.checked(a, roles.get(a.player_id), today) for a in items]

    def week_of(self, league_id: str, week: int) -> Summary:
        """Any week of the season: its score as it finished or stands, and no to-do list.

        A week to come shows both rosters as they stand today, against that
        week's opponent; a week played shows both as they ended it, each player
        with his line over it.

        Raises:
            NotFoundError: the season has no such week.
        """
        league = self._league(league_id)
        current = self._within(league, week)
        yahoo = self._yahoo_for(league)
        my_team = yahoo.get_user_team()
        if week < current:
            return self._board(yahoo, league, my_team, week, None, played=True)
        roster = yahoo.roster(my_team.team_key)
        weights = reads.weights(league, yahoo)

        def read(found: Pairing, theirs: Sequence[Player]) -> Mapping[str, Reading]:
            shown = reads.averages(yahoo, found.mine.team_key, found.opponent.team_key)
            return weighing.read_week(
                self.feeds, yahoo, weights, [*roster, *theirs], found.start, found.end, averages=shown
            )

        return self._board(yahoo, league, my_team, week, roster, read)

    def games_of(self, league_id: str, week: int) -> Slate:
        """The real games inside a matchup week, from Sleeper's schedule, with your players and your opponent's in each.

        Yahoo publishes no NBA schedule through this SDK, but it does date each
        matchup week, and Sleeper's schedule fills those dates. A week your
        team has no matchup in carries no dates on Yahoo's scoreboard, so it
        lists no games. Every club plays inside a matchup week, so none has a bye.

        Raises:
            NotFoundError: the season has no such week.
            PlatformError: the schedule would not load.
        """
        league = self._league(league_id)
        self._within(league, week)
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team()
        found = yahoo.pairing(team.team_key, week)
        if found is None:
            return Slate()
        roster = yahoo.roster(team.team_key)
        theirs = yahoo.roster(found.opponent.team_key)
        games = self.games.games_between(found.start, found.end)
        slate = Slate(
            games=[nba_week.match(game, roster, theirs) for game in games],
            note=nba_week.not_final(self.games.unscheduled(found.start, found.end)),
        )
        daily = self._daily(yahoo, found, games, (roster, theirs))
        if daily is None:
            return slate
        played, backs = daily
        days = nba_week.lineup_days(played, roster, theirs, backs, found.start, self._made(yahoo, found, played))
        return slate.model_copy(update={"days": days})

    def schedule_grid(self, league_id: str, week: int | None = None) -> ScheduleGrid:
        """A matchup week's days as a schedule grid: each club's games on each, how soft each opponent is, the starts
        each lineup can make and the positions a pickup could start at each day. Empty where lineups are set for the
        week, which has no day to fill: a column is the period a lineup is set for.

        Raises:
            NotFoundError: the season has no such week.
            PlatformError: the schedule would not load.
        """
        league = self._league(league_id)
        current = self._within(league, week if week is not None else (league.current_week or league.first_week))
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team()
        found = yahoo.pairing(team.team_key, week if week is not None else current)
        grid = ScheduleGrid(period="day")
        if found is None:
            return grid
        games = self.games.games_between(found.start, found.end)
        roster, theirs = yahoo.roster(team.team_key), yahoo.roster(found.opponent.team_key)
        daily = self._daily(yahoo, found, games, (roster, theirs))
        if daily is None:
            return grid
        played, backs = daily
        days = nba_week.lineup_days(played, roster, theirs, backs, found.start, self._made(yahoo, found, played))
        allowed = self._allowed(league, yahoo)
        return nba_week.grid(
            played,
            days,
            nba_week.grid_periods(played, days, roster, backs),
            schedule_grid.matchup_strengths(allowed, matchups.defenses(allowed), POSITIONS),
            (roster, theirs),
        ).model_copy(update={"note": nba_week.not_final(self.games.unscheduled(found.start, found.end))})

    def _starting(
        self,
        yahoo: YahooSource,
        found: Pairing,
        week: nba_forecast.Week,
        roster: Sequence[Player],
        candidates: Sequence[Player],
    ) -> Callable[[Player], int]:
        """How many nights a free agent added to `roster` would start (`lineup.open_nights`): he plays, and its
        lineup seats one more with him. Where lineups are set for the week, or the settings list no slots, every
        game his club has left that he could play (`forecast.games_left`)."""
        daily = self._daily(yahoo, found, week.left, (roster, candidates))
        if daily is None:
            return nba_forecast.games_left(week)
        lineup, backs = daily
        return lambda p: len(nba_lineup.open_nights(p, roster, lineup, backs))

    def _daily(
        self,
        yahoo: YahooSource,
        found: Pairing,
        games: Sequence[ScheduledGame],
        sides: tuple[Sequence[Player], Sequence[Player]],
    ) -> tuple[nba_lineup.Week, nba_lineup.Backs] | None:
        """The week as its daily lineups read it, with ESPN's return dates for who is ruled out; None where lineups
        are set for the week or the settings list no slots: no day to count."""
        rules = yahoo.settings()
        slots = nba_lineup.slots(rules.slots)
        if not slots or rules.weekly_lineups:
            return None
        backs = reads.returns([*sides[0], *sides[1]], self.feeds.reports())
        return nba_lineup.Week(games, slots, self.feeds.day(), found.end), backs

    def _allowed(self, league: YahooLeague, yahoo: YahooSource) -> dict[tuple[str, str], matchups.Matchup]:
        """What every club's defense gives up to every position (`defense.allowed`), in the league's scoring; none
        where the box scores would not load, which leaves the grid without its shading rather than failing it."""
        try:
            return defense.allowed(self.feeds.form.box_scores(), reads.weights(league, yahoo))
        except FrontOfficeError as e:
            logger.warning(f"Showing the week's clubs without their defenses, which would not load: {e}")
            return {}

    def _made(self, yahoo: YahooSource, found: Pairing, week: nba_lineup.Week) -> nba_week.Made:
        """The starts each side made on each day of `week` before today (`nba_week.started`): Yahoo's lineup as it
        stood that day, against who played in the box scores (`_minutes`). A day they do not hold is left to the
        projection, as is every day where the lineups would not load."""
        teams = [found.mine.team_key, found.opponent.team_key]
        made: dict[date, tuple[int, int]] = {}
        for day in sorted({d for g in week.games if (d := parse_day(g.date)) is not None and d < week.today}):
            try:
                rosters = yahoo.day_rosters(teams, day)
            except FrontOfficeError as e:
                logger.warning(f"Counting the days played as projected, their lineups would not load: {e}")
                return {}
            mine, theirs = rosters.get(teams[0], []), rosters.get(teams[1], [])
            minutes = self._minutes([*mine, *theirs], day, "played")
            if not minutes:
                continue
            clubs = {c.upper() for g in week.games if parse_day(g.date) == day for c in (g.home, g.away)}
            made[day] = (nba_week.started(mine, minutes, clubs), nba_week.started(theirs, minutes, clubs))
        return made

    def day_of(self, league_id: str, week: int, day: date | None = None) -> Summary:
        """One day of a week, both sides as Yahoo has them slotted on it, each player with his line from it.

        Today where the week holds it and no `day` is asked for, else the week's
        first. A day still open carries Sleeper's projection for each player with a
        game, and your bench players who would add a start (`day.to_start`).

        Raises:
            NotFoundError: the season has no such week, or the week no such day.
        """
        league = self._league(league_id)
        current = self._within(league, week)
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team()
        weeks = self._weeks(league, week)
        found = yahoo.pairing(team.team_key, week)
        if found is None:
            return Summary(window=f"Week {week}", weeks=weeks)
        today = self.feeds.day()
        on = nba_day.pick(day, found.start, found.end, today)
        stage: nba_week.Stage = "played" if on < today else "playing" if on == today else "to come"
        mine, theirs = team.team_key, found.opponent.team_key
        rosters = yahoo.day_rosters([mine, theirs], on)
        sides = (rosters.get(mine, []), rosters.get(theirs, []))
        rules = yahoo.settings()
        weights = reads.weights(league, yahoo)
        open_day = stage != "played"
        everyone = [*sides[0], *sides[1]]
        shown = nba_day.Day(
            day=on,
            stage=stage,
            games=self._games_on(on),
            tipoff=self.feeds.tipoff(on) if open_day else {},
            projected=self.feeds.projected_on(everyone, on) if open_day else {},
            slots=nba_lineup.slots(rules.slots),
            minutes=self._minutes(everyone, on, stage),
            week=self._week_cells(yahoo, weights, everyone, found, (mine, theirs)),
            statuses=nba_day.recorded(self.days, on) if stage == "played" else {},
        )
        if stage == "playing":
            nba_day.record_statuses(self.days, on, everyone, shown.games)
        if stage != "to come":
            self._backfill(everyone)
        span = DayRange(
            day=on, first=found.start, last=found.end, today=today if found.start <= today <= found.end else None
        )
        records = reads.records_after(yahoo, league, week) if week < current else reads.records(yahoo)
        scored = None if league.by_points else rules.categories
        return nba_day.board(found, weeks, span, records, sides, scored, weights, shown)

    def _minutes(self, players: Sequence[Player], day: date, stage: nba_week.Stage) -> dict[str, float]:
        """Who played how long on `day`, by Yahoo's key: the box scores' while they hold it, and what was kept of
        them once it stood, so a day past Sleeper's window still tells a game sat out from a blank line.
        Asked only once a game can be over."""
        if stage == "to come":
            return {}
        read = self.feeds.minutes_on(players, day)
        if stage == "played" and _stood(day):
            return nba_day.record_minutes(self.days, day, read)
        return read

    def _backfill(self, players: Sequence[Player]) -> None:
        """Keep the minutes `players` played on every day Sleeper's box scores still hold that has stood, for
        anybody not kept yet (`day.record_minutes`): asked only where the box scores are read already, so the
        record runs back as far as their window whichever page was opened."""
        for day, minutes in self.feeds.minutes_by_day(players).items():
            if _stood(day):
                nba_day.record_minutes(self.days, day, minutes)

    def _seen(self, players: Sequence[Player], today: nba_week.Today | None = None) -> None:
        """Keep `players`' statuses as seen today (`day.record_statuses`), the last before each one's game tipped
        off where `today` says which have; from any read already holding the rosters, so a day only the to-do
        list or a roster was opened on is kept too."""
        day = today.day if today is not None else datetime.now(PACIFIC).date()
        nba_day.record_statuses(self.days, day, players, today.games if today is not None else None)

    def _week_cells(
        self,
        yahoo: YahooSource,
        weights: Mapping[str, float] | None,
        players: Sequence[Player],
        found: Pairing,
        teams: tuple[str, str],
    ) -> dict[str, str]:
        """Each player's week as a week's row reads it, by Yahoo's key: games left and Yahoo's averages
        (`views.cell`), so a day's row keeps the week it sits in.

        Enrichment: none where the week cannot be weighed, and the rows then read the day alone.
        """
        try:
            readings = weighing.read_week(
                self.feeds, yahoo, weights, players, found.start, found.end, averages=reads.averages(yahoo, *teams)
            )
        except FrontOfficeError as e:
            logger.warning(f"Showing a day without each player's week, it would not weigh: {e}")
            return {}
        return {key: cell for key, reading in readings.items() if (cell := views.cell(reading, weights is not None))}

    def _games_on(self, day: date) -> list[ScheduledGame] | None:
        """The real games on `day`; None where the schedule would not load, rather than a day nobody plays."""
        try:
            return self.games.games_between(day, day)
        except FrontOfficeError as e:
            logger.warning(f"Showing {day.isoformat()} without its games, the schedule would not load: {e}")
            return None

    @staticmethod
    def _weeks(league: YahooLeague, week: int) -> WeekRange:
        """Where `week` sits in the season, for paging to another."""
        current = league.current_week or week
        return WeekRange(week=week, current=current, first=league.first_week, last=league.last_week(current))

    def _within(self, league: YahooLeague, week: int) -> int:
        """The week being played, once `week` is known to be one of the season's.

        Raises:
            NotFoundError: between seasons, or a week outside this one.
        """
        current = league.current_week
        if not current or not league.first_week <= week <= league.last_week(current):
            raise NotFoundError(f"week {week} of the {league.name} season")
        return current

    def _board(
        self,
        yahoo: YahooSource,
        league: YahooLeague,
        team: YahooTeam,
        week: int,
        roster: Sequence[Player] | None,
        read: Callable[[Pairing, Sequence[Player]], Mapping[str, Reading]] | None = None,
        *,
        played: bool = False,
    ) -> Summary:
        """One week's head-to-head, and where it sits in the season.

        `roster` is yours where rosters are shown, and None where they are not;
        the opponent's is read alongside it. `read` gives each shown player's
        week, from the pairing and the opponent's roster. A week `played` reads
        both rosters as Yahoo kept them for it instead: a basketball lineup is
        set day by day, so today's did not play it.
        """
        current = league.current_week or week
        weeks = self._weeks(league, week)
        found = yahoo.pairing(team.team_key, week)
        if found is None:
            return Summary(window=f"Week {week}", weeks=weeks)
        records = reads.records_after(yahoo, league, week) if played else reads.records(yahoo)
        if played:
            kept = yahoo.played_rosters([team.team_key, found.opponent.team_key], week)
            roster, theirs = kept[team.team_key], kept[found.opponent.team_key]
        else:
            theirs = yahoo.roster(found.opponent.team_key) if roster is not None else None
        readings = read(found, theirs) if read is not None and theirs is not None else None
        scored = None if league.by_points else yahoo.settings().categories
        unscheduled = [] if played else self.games.unscheduled(found.start, found.end)
        # Only while the week shown is the one being played: a week ahead has no today, and one played
        # was set day by day already. None where the schedule would not load, rather than a day of no games.
        today = None if played or week != current else self.feeds.today(found.start, found.end)
        if today is not None and roster is not None:
            today = replace(
                today, played=reads.played_today(yahoo, [team.team_key, found.opponent.team_key], today.day)
            )
        if not played and roster is not None and theirs is not None:
            self._seen([*roster, *theirs], today)
            if readings is not None:
                # The week's readings have read Sleeper's box scores: their days cost nothing more to keep.
                self._backfill([*roster, *theirs])
        return nba_week.board(found, weeks, records, roster, theirs, scored, readings, unscheduled, today)

    def schedule(self, league_id: str) -> LeagueSchedule:
        """The table, your head-to-head season from every week's scoreboard, and the league's moves lately.

        Between seasons there are no weeks to read, so only the table and the
        moves. Yahoo publishes no real-world NBA schedule through this SDK, so
        that section stays empty and renders as nothing.

        Raises:
            YahooCaptureMissingError: read from a browser sync that has not carried the table.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team()
        mine = team.team_key
        standings = nba_league.table(yahoo.standings(), mine)
        row = next((row for row in standings if row.is_mine), None)
        headline = places.season(row.record, row.rank, len(standings)) if row else []
        season = []
        opponent = ""
        current = league.current_week
        if current:
            weeks = list(range(league.first_week, league.last_week(current) + 1))
            records = {row.team_id: row.record for row in standings}
            pairings = yahoo.season(mine, weeks)
            season = nba_league.season(pairings, yahoo.settings(), current, records, points=league.by_points)
            playing = pairings.get(current)
            opponent = playing.opponent.name if playing else ""
        return LeagueSchedule(
            headline=headline, season=season, standings=standings, activity=reads.activity(yahoo, team, opponent)
        )

    def build_context(self, league_id: str = "") -> CompetitionContext:
        """Gather league state and render the scouting prompt."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        return scouting.context(
            self.feeds, yahoo, league, self._add_limit(yahoo), self.untouchable.of(league.league_key)
        )

    # ── the wire ────────────────────────────────────────────────────

    def build_wire_context(self, league_id: str, player_ids: list[str]) -> CompetitionContext:
        """The prompt asking for one call per listed free agent.

        Raises:
            PlayerNotFoundError: an id is rostered in this league, or not on the wire.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        return scouting.wire_context(
            self.feeds, yahoo, league, self._add_limit(yahoo), player_ids, self.untouchable.of(league.league_key)
        )

    # ── the weeks ahead ─────────────────────────────────────────────

    def weeks_ahead(self, league_id: str, team_id: str = "") -> Outlook:
        """The next few matchup weeks of a roster, yours where `team_id` is empty, counted in games (`outlook.build`).

        Raises:
            TeamNotFoundError: no team in the league has that id.
            PlatformError: the schedule would not load.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        if team_id and not any(t.team_key == team_id for t in yahoo.teams()):
            raise TeamNotFoundError(team_id=team_id)
        ahead = self._ahead(league, yahoo, team_id or yahoo.get_user_team().team_key)
        if ahead is None:
            return Outlook(measure="games")
        # Only your own roster carries the marks; another's has none to honour.
        untouchable = frozenset() if team_id else self.untouchable.of(league.league_key)
        return nba_outlook.build(
            ahead.windows,
            ahead.roster,
            ahead.wire,
            ahead.readings,
            ahead.returns,
            self._add_limit(yahoo),
            ahead.lineup,
            untouchable,
        )

    def plan_inputs(self, league_id: str) -> PlanInputs:
        """The outlook's weeks, the wire's best paired with the to-do's drops, each with the games' worth its lineups
        gain in every week, and the league's weekly adds (`nba/planner.py`); no weeks once the season has none left.

        The weeks begin after this one: this week's adds are the to-do list's.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        limit = self._add_limit(yahoo)
        held = self.move_budget(league_id)
        ahead = self._ahead(league, yahoo, yahoo.get_user_team().team_key)
        if ahead is None:
            return adds_plan.nothing(limit, held)
        return nba_planner.inputs(
            ahead.windows,
            ahead.roster,
            ahead.wire,
            ahead.readings,
            ahead.returns,
            ahead.lineup,
            limit=limit,
            budget=held,
            untouchable=self.untouchable.of(league.league_key),
            points=ahead.points,
        )

    def _ahead(self, league: YahooLeague, yahoo: YahooSource, team_key: str) -> _Ahead | None:
        """The next few matchup weeks of `team_key`'s roster, and everything they are read on; None where none is left.

        The weeks' dates are Yahoo's scoreboards; their games Sleeper's schedule.
        """
        current = league.current_week
        if not current:
            return None
        last = min(current + nba_outlook.WEEKS_AHEAD, league.last_week(current))
        pairings = yahoo.season(team_key, list(range(current + 1, last + 1)))
        windows = [
            nba_outlook.Window(
                week,
                found.start,
                found.end,
                self.games.games_between(found.start, found.end),
                self.games.unscheduled(found.start, found.end),
            )
            for week, found in sorted(pairings.items())
            if found is not None
        ]
        if not windows:
            return None
        roster = yahoo.roster(team_key)
        try:
            wire = reads.wire(yahoo, reads.STREAM_DEPTH)
        except FrontOfficeError as e:
            logger.warning(f"Planning the weeks ahead without the wire, which would not load: {e}")
            wire = []
        weights = reads.weights(league, yahoo)
        readings = weighing.read_week(self.feeds, yahoo, weights, [*roster, *wire], windows[0].start, windows[-1].end)
        return _Ahead(
            windows=windows,
            roster=roster,
            wire=wire,
            readings=readings,
            returns=reads.returns([*roster, *wire], self.feeds.reports()),
            lineup=nba_lineup.slots(yahoo.settings().slots),
            points=weights is not None,
        )

    # ── the week, simulated ─────────────────────────────────────────

    def matchup_input(self, league_id: str, candidates: Sequence[str] = ()) -> MatchupInput | None:
        """This week's matchup, ready to simulate (`forecast`): what each side has, and every game still to come.

        None between seasons and in a week without an opponent. The wire is not priced in basketball — a pickup's
        worth here turns on the add budget as much as on this week — so `candidates` are only ranged
        (`MatchupInput.ranged`), each over the nights your lineup would start him (`forecast.wire`).

        Raises:
            UnsupportedError: the league scores something a box score here cannot build.
            PlatformError: the schedule would not load.
        """
        league = self._league(league_id)
        week = league.current_week
        if not week:
            return None
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team()
        found = yahoo.pairing(team.team_key, week)
        if found is None:
            return None
        mine, theirs = yahoo.roster(team.team_key), yahoo.roster(found.opponent.team_key)
        wanted = set(candidates)
        wire = [p for p in reads.wire(yahoo) if p.player_key in wanted] if wanted else []
        return self._matchup(league, yahoo, week, found, (mine, theirs), candidates=wire)

    def day_matchup(self, league_id: str, day: date) -> MatchupInput | None:
        """The week being played as it stood entering `day`: each side's totals through the day before, and every
        game from `day` to the week's end drawn as the forecast draws them. The week's own matchup for today or a
        day to come — the days before it are still to be played — and None for a day outside the week, a points
        week's past day, or a week without an opponent.

        Raises:
            UnsupportedError: the league scores something a box score here cannot build.
            PlatformError: the schedule or a day's rosters would not load.
        """
        league = self._league(league_id)
        week = league.current_week
        if not week:
            return None
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team()
        found = yahoo.pairing(team.team_key, week)
        today = self.feeds.day()
        if found is None or not found.start <= day <= found.end:
            return None
        if day >= today:
            return self.matchup_input(league_id)
        if league.by_points:
            return None
        sides = (yahoo.roster(team.team_key), yahoo.roster(found.opponent.team_key))
        matchup = self._matchup(league, yahoo, week, found, sides, since=day)
        keys = [team.team_key, found.opponent.team_key]
        days = []
        for on in (day + timedelta(days=n) for n in range((today - day).days + 1)):
            rosters = yahoo.day_rosters(keys, on)
            days.append((rosters.get(keys[0], []), rosters.get(keys[1], [])))
        return nba_forecast.entering(matchup, days, yahoo.settings().categories)

    def _matchup(
        self,
        league: YahooLeague,
        yahoo: YahooSource,
        week: int,
        found: Pairing,
        sides: tuple[Sequence[Player], Sequence[Player]],
        since: date | None = None,
        candidates: Sequence[Player] = (),
    ) -> MatchupInput:
        """Week `week`, which `found` pairs, ready to simulate: what each side has, and every game still to come —
        or, `since` a day already begun, every game from that day on, played or not. A category week's games are
        valued on the Value column's scale (`weighing.week_valuer`), and `candidates` ranged as changes of their own.

        Raises:
            UnsupportedError: the league scores something a box score here cannot build.
            PlatformError: the schedule would not load.
        """
        mine, theirs = sides
        rules = yahoo.settings()
        if rules.best_game:
            raise UnsupportedError(league.name, "a forecast where only each player's best game scores")
        week_left = nba_forecast.Week(
            games=self.feeds.recent,
            left=self.games.games_between(since, found.end) if since else self.games.games_left(found.start, found.end),
            returns=reads.returns([*mine, *theirs], self.feeds.reports()),
            weekly=rules.weekly_lineups,
            seed=seed(league.league_key, week),
            lineup=nba_lineup.slots(rules.slots),
        )
        if league.by_points and not rules.weights:
            raise UnsupportedError(league.name, "a forecast without the points its settings would sum")
        score: nba_forecast.Score | None = None
        if league.by_points:
            matchup = nba_forecast.points(found, mine, theirs, week_left, rules.weights)
            score = nba_forecast.points_of(rules.weights)
        else:
            scaled = weighing.week_valuer(self.feeds, yahoo, None, found)
            valued = scaled[0] if scaled else None
            matchup = nba_forecast.categories(found, mine, theirs, week_left, rules.categories, valued)
            score = nba_forecast.values_of(valued) if valued else None
        if candidates and score is not None:
            starts = self._starting(yahoo, found, week_left, mine, candidates)
            error = nba_forecast.FORM_ERROR if league.by_points else 0.0
            matchup = replace(matchup, ranged=nba_forecast.wire(candidates, week_left, starts, score, error))
        # Games the NBA has yet to schedule are games nobody is drawn for: the chance is read off a short week.
        return replace(matchup, provisional=bool(self.games.unscheduled(found.start, found.end)))

    def _forecast(
        self,
        league: YahooLeague,
        yahoo: YahooSource,
        week: int,
        found: Pairing,
        sides: tuple[Sequence[Player], Sequence[Player]],
    ) -> tuple[Forecast, MatchupInput] | None:
        """This week played out, and the matchup it was played from: your chance of winning it, and each category by
        the league's name for it — on the same matchup the page reads, so the page and the to-do list share one
        simulation.

        Enrichment: None where the week cannot be simulated, and the to-do list
        then weighs every category alike and chases the week.
        """
        try:
            matchup = self._matchup(league, yahoo, week, found, sides)
            return self.forecast(matchup), matchup
        except FrontOfficeError as e:
            logger.warning(f"Weighing pickups without a forecast: {e}")
            return None

    def played_weeks(self, league_id: str) -> list[int]:
        """Every week finished but the season's first, which has no games before it to draw a player from; none
        between seasons, or where the league's week cannot be forecast (`_matchup`)."""
        league = self._league(league_id)
        current = league.current_week
        if not current:
            return []
        rules = self._yahoo_for(league).settings()
        if rules.best_game or (league.by_points and not rules.weights):
            return []
        return list(range(league.first_week + 1, current))

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        """Every head-to-head of `week` settled, rebuilt as it stood before it began (`played`), with how it
        ended; yours from your side. A consolation game is left out. `settings` is not read: basketball's ranges
        are fitted on the season's box scores (`tuning.py`), not on a league's weeks.

        Raises:
            UnsupportedError: the league scores something a box score here cannot build.
            PlatformError: the scoreboard, the rosters, the schedule or the season's games would not load.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        rules = yahoo.settings()
        mine = yahoo.get_user_team().team_key
        pairings = [
            played.yours_first(p, mine) for p in yahoo.matchups([week]).get(week, []) if p.settled and not p.consolation
        ]
        if not pairings:
            return []
        start, end = pairings[0].start, pairings[0].end
        rosters = yahoo.day_rosters([key for p in pairings for key in (p.mine.team_key, p.opponent.team_key)], start)
        before = nba_forecast.Week(
            games=lambda p: self.form.games_before(p.name, start),
            left=self.games.games_between(start, end),
            returns={},
            statuses=nba_day.recorded(self.days, start),
            weekly=rules.weekly_lineups,
            lineup=nba_lineup.slots(rules.slots),
        )
        found = []
        for pairing in pairings:
            sides = rosters.get(pairing.mine.team_key, []), rosters.get(pairing.opponent.team_key, [])
            empty = played.unplayed(pairing)
            matchup = (
                nba_forecast.points(empty, *sides, before, rules.weights)
                if league.by_points
                else nba_forecast.categories(empty, *sides, before, rules.categories)
            )
            ours, theirs, categories = played.ended(pairing, rules.categories, league.by_points)
            found.append(
                PlayedMatchup(
                    week=week,
                    matchup=replace(matchup, seed=seed(league.league_key, week, pairing.mine.team_key)),
                    mine=ours,
                    theirs=theirs,
                    yours=pairing.mine.team_key == mine,
                    categories=categories,
                )
            )
        return found

    def race(self, league_id: str) -> Race | None:
        """The playoff race this week (`nba_league.race`): the table, and every head-to-head from this week's to the
        playoffs' from their scoreboards; None between seasons and in the playoffs.

        Raises:
            PlatformError: the table or a week's scoreboard would not load.
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        current = league.current_week or 0
        rules = yahoo.settings()
        if not current or not rules.playoff_start_week or current >= rules.playoff_start_week:
            return None
        return nba_league.race(
            yahoo.standings(),
            yahoo.matchups(list(range(current, rules.playoff_start_week))),
            rules,
            current,
            yahoo.get_user_team().team_key,
            by_points=league.by_points,
            per_week=reads.results_a_week(league, rules),
        )

    def season_input(self, league_id: str) -> SeasonInput | None:
        """The rest of the regular season, ready to simulate to the playoffs (`trading.season_input`); None between
        seasons, in the playoffs, and where a week is not one result the simulation can settle.

        Raises:
            PlatformError: the schedule would not load.
        """
        league = self._league(league_id)
        return trading.season_input(self.feeds, self._yahoo_for(league), league, days=self.days)

    def season_results(self, league_id: str) -> SeasonResults:
        """Every regular-season week settled, each team's score in it, your lineup on each of its days against
        the best one (`results.season_results`) — in starts on categories, in fantasy points on points — and who you
        rostered was out hurt on them.

        Raises:
            PlatformError: the scoreboards would not load.
        """
        league = self._league(league_id)
        injuries = self.days.injuries()

        def hurt(roster: Sequence[Player], on: date, minutes: Mapping[str, float]) -> set[str]:
            games = self.feeds.games.games_between(on, on)
            return absences.out_hurt(roster, games, nba_day.recorded(self.days, on), injuries, on, minutes)

        return results.season_results(
            self._yahoo_for(league),
            league,
            self.feeds.day(),
            lambda roster, on: self._minutes(roster, on, "played"),
            hurt,
        )

    # ── trades ──────────────────────────────────────────────────────

    def build_trade_context(self, league_id: str, proposal: TradeProposal) -> CompetitionContext:
        """Price both sides of a trade against the current roster, in the league's own scoring."""
        league = self._league(league_id)
        return trading.context(
            self.feeds, self._yahoo_for(league), league, proposal, self.untouchable.of(league.league_key)
        )

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        """The rest of the season, and every trade near even in worth that improves your weeks (`market.build`),
        yours counted on the categories `build` keeps.

        Raises:
            UnsupportedError: a league whose table counts every category, scores only a best game, or whose points
                settings carry no weights.
            PlatformError: the schedule would not load.
        """
        league = self._league(league_id)
        return trading.market(
            self.feeds,
            self._yahoo_for(league),
            league,
            self.untouchable.of(league.league_key),
            days=self.days,
            build=build,
            ranks=self.ranks,
            offers=self.offers,
        )

    def perceived_market(self, league_id: str) -> PerceivedMarket | None:
        """How the league's managers see its players today and saw them on each completed trade's day
        (`perceived.perceived`), today's ranks kept for the trades to come; None where Yahoo's ranks would not load.

        Raises:
            PlatformError: the league's settings or rosters would not load.
        """
        league = self._league(league_id)
        earlier = [(self._yahoo_for(past), past) for past in self._earlier(league)]
        return trading.perceived_market(self.feeds, self._yahoo_for(league), league, self.ranks, self.offers, earlier)

    def watch_offers(self, league_id: str) -> int:
        """Record the offers waiting on your team now, settling any gone since (`perceived.observe`); how many still
        wait. Off cached reads: the pending offers held a few minutes, the league's moves an hour.

        Raises:
            PlatformError: the league, your team, its offers or the league's moves would not load.
        """
        league = self._league(league_id)
        return trading.watch_offers(self._yahoo_for(league), league, self.offers)

    def _earlier(self, league: YahooLeague) -> list[YahooLeague]:
        """The seasons the league renews, newest first, up to `SEASONS_BACK`: each found in the login's leagues of its
        season (`YahooLeague.renew`). A season whose leagues will not load, or that does not list it, ends the chain."""
        found: list[YahooLeague] = []
        current, season = league, self.season_year()
        while current.renew and len(found) < SEASONS_BACK:
            season -= 1
            try:
                past = next(
                    (lg for lg in self._auth.find_leagues(reads.YAHOO_GAME.code, season) if current.renews(lg)), None
                )
            except FrontOfficeError as e:
                logger.warning(
                    f"Fitting without {league.league_key}'s seasons from {season}, which would not load: {e}"
                )
                break
            if past is None:
                break
            found.append(past)
            current = past
        return found

    def category_odds(self, league_id: str) -> dict[str, float]:
        """Your chance of taking each category a regular-season week left, by the league's name (`market.odds`);
        none in a points league, or once the league takes no trade.

        Raises:
            UnsupportedError, PlatformError: as `trade_market` raises them.
        """
        league = self._league(league_id)
        return trading.odds(self.feeds, self._yahoo_for(league), league, days=self.days)

    def trade_window(self, league_id: str) -> TradeWindow:
        """Whether the league takes trades now: its settings' deadline, a season under way, the regular season left."""
        league = self._league(league_id)
        return trading.window(self._yahoo_for(league), league)

    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        """Every team's needs: weak and strong categories on its season rates, or positions on fantasy points a game
        in a points league, and IL returns with no spot."""
        league = self._league(league_id)
        return trading.team_needs(self.feeds, self._yahoo_for(league), league)

    def usage_trends(self, league_id: str) -> UsageTrends:
        """Minutes and usage over each player's last five games beside his season: yours, and the biggest rising roles
        on the wire and on every other roster (`trending.board`)."""
        league = self._league(league_id)
        return trending.board(self.feeds, self._yahoo_for(league), league)

    def counter_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        """The rest of the season with the counters to one offer both sides gain on (`market.counter`).

        Raises:
            TeamNotFoundError, PlayerNotFoundError: the offer names a team or a player not where it says.
            UnsupportedError, PlatformError: as `trade_market` raises them.
        """
        league = self._league(league_id)
        marked = self.untouchable.of(league.league_key)
        return trading.counter(
            self.feeds,
            self._yahoo_for(league),
            league,
            offer,
            marked,
            days=self.days,
            build=build,
            ranks=self.ranks,
            offers=self.offers,
        )

    def offer_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        """The rest of the season with one trade offered priced (`market.offer`), by Yahoo keys.

        Raises:
            TeamNotFoundError, PlayerNotFoundError: the offer names a team or a player not where it says.
            UnsupportedError, PlatformError: as `trade_market` raises them.
        """
        league = self._league(league_id)
        return trading.offer(
            self.feeds,
            self._yahoo_for(league),
            league,
            offer,
            days=self.days,
            build=build,
            ranks=self.ranks,
            offers=self.offers,
        )

    def shop_market(
        self, league_id: str, player_id: str, team_id: str | None = None, build: Build | None = None
    ) -> TradeMarket | None:
        """The rest of the season with the trades giving one of your players (`market.shop`), by Yahoo keys.

        Raises:
            TeamNotFoundError, PlayerNotFoundError: `team_id` or `player_id` is not where it says.
            UnsupportedError, PlatformError: as `trade_market` raises them.
        """
        league = self._league(league_id)
        return trading.shop(
            self.feeds,
            self._yahoo_for(league),
            league,
            player_id,
            team_id,
            days=self.days,
            build=build,
            ranks=self.ranks,
            offers=self.offers,
        )

    def scored_since(self, league_id: str, player_ids: Sequence[str], week: int) -> dict[str, Stat]:
        """Each player's games from the start of `week` on, in the league's scoring: fantasy points, or a
        category league's value a game scaled across your roster (`trading.game_value`, as the trade log reads it)."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        dates = nba_league.week_dates(yahoo.matchups([week]))
        if week not in dates or not player_ids:
            return {}
        value, by_points = trading.game_value(self.feeds, yahoo, league, [yahoo.get_user_team().team_key])
        before = dates[week][0] - timedelta(days=1)
        played = {
            p.player_key: [(week, game) for game in trading.games_after(self.feeds, value, p.name, before)]
            for p in yahoo.players(list(player_ids))
        }
        return scored.since(played, week, "game", measure="pts" if by_points else "value")

    def move_log(self, league_id: str) -> MoveLog:
        """Every completed move in the league this season, from the one response Yahoo carries them all in."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        mine = yahoo.get_user_team().name
        current = league.current_week or league.first_week
        return MoveLog(
            moves=history.season(yahoo.transactions(), mine),
            weeks=max(1, current - league.first_week + 1),
            teams=[TeamRef(team_id=team.team_key, name=team.name, is_mine=team.is_mine) for team in yahoo.teams()],
        )

    def trades_made(self, league_id: str) -> TradeLog:
        """Every trade your team made this season, each side's games since in the league's scoring (`trading.log`)."""
        league = self._league(league_id)
        return trading.log(self.feeds, self._yahoo_for(league), league)

    # ── players and teams ───────────────────────────────────────────

    def roster(self, league_id: str = "") -> list[PlayerCard]:
        """The user's roster, each player with Yahoo's averages over the last month."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        team = yahoo.get_user_team().team_key
        players = yahoo.roster(team)
        self._seen(players)
        return self._cards(yahoo, league, players, reads.roster_averages(yahoo, team))

    def projected_games(self, league_id: str) -> tuple[str, list[ProjectedGame]]:
        """Your players' games in the form window beside the line kept for each before tip-off: a points league's
        valued in its fantasy points, a category league's in category value scaled across those same games
        (`worth.category_value`). The game logs are the window's one shared read, not one a player."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        players = yahoo.roster(yahoo.get_user_team().team_key)
        games = {p.player_key: self.form.games(p.name) for p in players}
        weights = reads.weights(league, yahoo)
        value = (
            nba_worth.points_value(weights)
            if weights
            else nba_worth.category_value(
                yahoo.settings().categories, [line(g.stats) for logs in games.values() for g in logs]
            )
        )
        roster = [(p.player_key, p.name, p.position, games[p.player_key]) for p in players]
        return pregame.SOURCE, pregame.projected_games(self.feeds.projected, roster, value)

    def teams(self, league_id: str) -> list[TeamRef]:
        """Everyone in the league, yours first."""
        yahoo = self._yahoo(league_id)
        records = reads.records(yahoo)
        refs = [
            TeamRef(
                team_id=team.team_key,
                name=team.name,
                detail=records.get(team.team_key, ""),
                url=nba_league.team_url(team.team_key),
                is_mine=team.is_mine,
            )
            for team in yahoo.teams()
        ]
        return sorted([r for r in refs if r.team_id], key=lambda ref: (not ref.is_mine, ref.name.lower()))

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        """Another manager's roster, in the same columns as your own."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        if not any(t.team_key == team_id for t in yahoo.teams()):
            raise TeamNotFoundError(team_id=team_id)
        players = yahoo.roster(team_id)
        self._seen(players)
        return self._cards(yahoo, league, players, reads.roster_averages(yahoo, team_id))

    def roster_move(self) -> RosterMove:
        """An add, or a claim while he is on waivers."""
        return "waiver"

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        """The best players nobody in the league holds, the most worth picking up this week first (`views.by_worth`).

        Drawn from Yahoo's own ranks rather than a category's — season and last
        week in turn (`reads.wire`): a wire browsed one stat at a time is the scout's
        job, and this is the list you read when you just want to see who is out
        there. Where his week cannot be read, a player keeps Yahoo's order after
        those whose can.
        """
        paging.view(query, ())  # no other lists: one asked for is refused, not ignored
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        wire = reads.wire(yahoo)
        # Each page of the wire carries its players' averages, so the table costs no read beyond the list.
        cards = self._cards(yahoo, league, wire, reads.carried(wire), wire=True)
        page = paging.page(cards, query, position_filters(wire, yahoo.settings().positions))
        return page.model_copy(update={"hints": {views.ROSTERED_COLUMN: views.ROSTERED_HINT}, "watchable": True})

    def search_players(self, league_id: str, text: str, limit: int = 10) -> list[PlayerRef]:
        """Anyone in the league whose name holds `text`, rostered or not, in Yahoo's order: each with his
        position, club and status cell — 'W 25 Nov' while he sits on waivers (`views.status`).

        Read from a browser sync, only the players it carried — every roster and the wire it read.
        """
        if len(text.strip()) < 2:
            return []
        found = self._yahoo(league_id).search_players(text.strip())
        return [
            PlayerRef(
                player_id=p.player_key,
                name=p.name,
                detail=" · ".join(part for part in (p.position, p.team, views.status(p)) if part),
            )
            for p in found[:limit]
        ]

    def _cards(
        self,
        yahoo: YahooSource,
        league: YahooLeague,
        players: Sequence[Player],
        recent: Mapping[str, PrintedLine],
        wire: bool = False,
    ) -> list[PlayerCard]:
        """One table shape for every list of players this sport shows (`views.cards`); the wire's with teammate splits.

        Every list reads each player's week (`weighing.valued`): his games left, in either kind of league, and in a
        category league his value a game. The wire is ordered by what he is worth this week (`views.by_worth`).
        """
        reports = self.feeds.reports()
        weights = reads.weights(league, yahoo)
        splits = self._splits(players, weights, reports, wire)
        scored = [] if weights else yahoo.settings().categories
        punted = self._punted(league)
        readings = weighing.valued(self.feeds, yahoo, league, players, weights, punted)
        hurt = reads.injuries(players, reports)
        rows = views.cards(
            players, recent, reads.returns(players, reports), weights is not None, splits, scored, readings, wire=wire
        )
        rows = playoffs.with_runs(rows, playoff_runs(self.feeds, yahoo, league, players, weights), brief=True)
        if not wire:
            # Read as Yahoo lists a roster: starters slot by slot in the league's own order, then bench, then IL.
            rows = views.in_lineup(rows, list(yahoo.settings().slots))
            rows = views.standing(rows, readings, scored)
            rows = weighing.with_market(self.feeds, yahoo, rows, players, weights, punted)
        else:
            rows = views.standing(self._termed(yahoo, league, rows, readings, weights), readings, scored)
        return injuries.with_returns(views.by_worth(rows, readings) if wire else rows, hurt.expected)

    def _punted(self, league: YahooLeague) -> frozenset[str]:
        """The categories the league's build gives up, by the league's name: none in a points league."""
        return frozenset(self.builds.of(league.league_key).punted)

    def _termed(
        self,
        yahoo: YahooSource,
        league: YahooLeague,
        rows: list[PlayerCard],
        readings: Mapping[str, Reading],
        weights: Mapping[str, float] | None,
    ) -> list[PlayerCard]:
        """Each wire row marked streamer or keeper (`pickups.on_wire`) by the to-do list's own keeper test
        (`actions.keeps`): his value a game for the season against the weakest player you could drop
        (`actions.droppable`), his form and his role. Enrichment: unmarked where your roster cannot be read."""
        try:
            roster = yahoo.roster(yahoo.get_user_team().team_key)
            mine = weighing.valued(self.feeds, yahoo, league, roster, weights, self._punted(league))
        except FrontOfficeError as e:
            logger.warning(f"Showing the wire without streamer or keeper calls: {e}")
            return rows
        drops = nba_actions.droppable(roster, mine, set(self.untouchable.of(league.league_key)))
        floor = min((kept_value(r) or 0.0 for r in drops), default=0.0)
        today = self.feeds.day()

        def holds(pid: str) -> bool | None:
            reading = readings.get(pid)
            if reading is None or kept_value(reading) is None:
                return None
            return nba_actions.keeps(reading, floor, today)

        return pickups.on_wire(rows, holds, today)

    def _splits(
        self,
        players: Sequence[Player],
        weights: Mapping[str, float] | None,
        reports: Sequence[InjuryReport],
        wire: bool,
    ) -> Callable[[Player], list[Teammate]] | None:
        """Each player's teammates worth weighing (`Feeds.splits`). The wire's column needs them; a roster's rows
        are only enriched by them, so there they are left out where the box scores will not load."""
        if wire:
            return self.feeds.splits(players, weights, reports)
        try:
            return self.feeds.splits(players, weights, reports)
        except FrontOfficeError as e:
            logger.warning(f"Showing the roster without teammates' splits: {e}")
            return None

    def playoff_runs(self, league_id: str, player_ids: Sequence[str]) -> dict[str, PlayoffRun]:
        """Each player's games over the league's fantasy playoff weeks left, each weighed by its opponent's
        softness at his position (`nba/playoffs.py`)."""
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        players = [reads.player(yahoo, pid) for pid in player_ids]
        return playoff_runs(self.feeds, yahoo, league, players, reads.weights(league, yahoo))

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        """Any player in the league — yours, a rival's or a free agent — with his week, his averages and his games.

        Yahoo's averages over his season and his last month, read together, as
        every table shows them; Sleeper's box scores game by game, its
        projection and its catalog; his week weighed as the to-do list weighs
        it. Seasons, history and news are read only when their tab is opened
        (`player_tab`).
        """
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        player = reads.player(yahoo, player_id)
        try:
            spans = yahoo.averages([player_id], (Average.SEASON, RECENT_AVERAGE))
        except FrontOfficeError as e:
            logger.warning(f"Showing {player.name} without Yahoo's averages: {e}")
            spans = {}
        weights = reads.weights(league, yahoo)
        reports = self.feeds.reports()
        profile = self.form.profile(player.name)
        week = drawn.week_of(self.feeds, yahoo, league, player, reports, weights, profile)
        games = self.form.games(player.name)
        hurt = reads.injuries([player], reports)
        shown = drawer.detail(
            drawer.Drawer(
                player=player,
                season=spans.get(Average.SEASON, {}).get(player_id),
                recent=spans.get(RECENT_AVERAGE, {}).get(player_id),
                scored=yahoo.settings().categories,
                weights=weights,
                reported=hurt.stats(player_id),
                splits=self.feeds.splits([player], weights, reports)(player),
                week=week[0] if week else None,
                games=games,
                venues=self.feeds.venues(player, games),
                value=week[1] if week else reads.points_valuer(weights),
                profile=profile,
                priority=yahoo.get_user_team().waiver_priority if player.waiver_date else 0,
            )
        )
        run = playoff_runs(self.feeds, yahoo, league, [player], weights).get(player_id)
        shown = self._with_call(yahoo, shown, player, weights, self._punted(league))
        # Sleeper's record on him: a points league's fantasy points, a category league's points, against the line
        # kept before each game.
        value = nba_worth.points_value(weights) if weights else lambda line: line.get(POINTS.label)
        record = accuracy.records(pregame.SOURCE, pregame.pairs(self.feeds.projected, games, value))
        return shown.model_copy(
            update={"expected_return": hurt.expected(player_id), "playoff_run": run, "track_record": record}
        )

    def _with_call(
        self,
        yahoo: YahooSource,
        detail: PlayerDetail,
        player: Player,
        weights: Mapping[str, float] | None,
        punted: frozenset[str],
    ) -> PlayerDetail:
        """His drawer with the call his roster row makes (`weighing.market_figures`): a category league's value
        scaled across his owner's roster, as that row's is. Enrichment: unchanged where it will not load."""
        if detail.available:
            return detail
        try:
            if weights:
                pool: Sequence[Player] = [player]
            elif (team := next((t for t in yahoo.teams() if t.name == player.owner), None)) is not None:
                pool = yahoo.roster(team.team_key)
            else:
                return detail
        except FrontOfficeError as e:
            logger.warning(f"Showing {player.name} without a price: {e}")
            return detail
        found = weighing.market_figures(self.feeds, yahoo, pool, weights, punted)
        if found is None:
            return detail
        return market_reads.with_call(detail, found.figures.get(player.player_key), found.measure, found.margin)

    def player_tab(self, league_id: str, player_id: str, tab: str) -> PlayerDetail:
        """One of his drawer's tabs read only when opened (`drawer.DEFERRED`), each a request of its own.

        Seasons are Sleeper's, this one and the two before it, a request each
        and shared by every player; history is the league's moves on Yahoo, one
        request for the season's; news is ESPN's feed for his club.

        Raises:
            PlayerNotFoundError: nothing in this league has that identifier.
            NotFoundError: the drawer defers no tab of that name.
            FrontOfficeError: the tab's one source would not load.
        """
        if tab not in drawer.DEFERRED:
            raise NotFoundError(f"a drawer tab named {tab!r}")
        league = self._league(league_id)
        yahoo = self._yahoo_for(league)
        player = reads.player(yahoo, player_id)
        if tab == drawer.SEASONS_TAB:
            table = drawer.seasons(self.feeds.seasons(player), reads.weights(league, yahoo))
            return drawer.deferred_tab(player, tables=[table] if table else [])
        if tab == drawer.HISTORY_TAB:
            mine = yahoo.get_user_team().name
            return drawer.deferred_tab(player, moves=history.moves(yahoo.transactions(), player_id, mine))
        club = espn_club(player.team)
        feeds = self.espn.get_team_news(NBA, [club])
        found = nba_news.attach(feeds, [player], self.feeds.regulars(), datetime.now(UTC))
        team = [story.stat() for story in found.team(player_id, limit=drawer.NEWS_IN_DRAWER)]
        return drawer.deferred_tab(
            player,
            groups=drawer.news(found.stats(player_id, limit=drawer.NEWS_IN_DRAWER), team),
            latest=found.headline(player_id),
        )


def _dollars(printed: str) -> int | None:
    """A waiver budget as Yahoo prints it, '37', in whole dollars; None in a league without one."""
    try:
        return int(float(printed)) if printed else None
    except ValueError:
        logger.warning(f"Reading no waiver budget from {printed!r}")
        return None
