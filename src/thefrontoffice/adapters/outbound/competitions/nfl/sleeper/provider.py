"""NFL on Sleeper.

Points-scoring football: the forward-looking number is Sleeper's own weekly
projection in the league's scoring currency, and the binding constraints are the
starting lineup slots rather than a transaction budget.

Unlike the Yahoo path there is no OAuth — Sleeper's API is public, so a username
is the only configuration.

The port, and the gathering of a week: everything else is a role beside it —
`week.py` (state, the live scoreboard), `views.py` (how a player reads), `drawer.py` (the player drawer),
`actions.py` and `stash.py` (the to-do list), `teammates.py` (a hurt teammate's
absence), `forecast.py` (the matchup simulated),
`league.py` (the season), `outlook.py` and `market.py` (the weeks ahead and
the trades), `prompt.py` (what a model reads).

What a week is gathered from is `gather.py`; the rosters as a week saw them, `rostered.py`.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime

from thefrontoffice.adapters.outbound.competitions import (
    budget,
    claims,
    deadlines,
    freshness,
    market_reads,
    paging,
    pickups,
    scored,
    untouchables,
)
from thefrontoffice.adapters.outbound.competitions.accuracy import ProjectionLog
from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.names import NameIndex, normalize_name
from thefrontoffice.adapters.outbound.competitions.news import PlayerNews
from thefrontoffice.adapters.outbound.competitions.nfl import (
    actions,
    bracket,
    drawer,
    evidence,
    grid,
    history,
    injuries,
    league,
    market,
    outlook,
    perceived,
    planner,
    playoff_stash,
    pregame,
    prompt,
    reserves,
    results,
    stash,
    trends,
    tuning,
    views,
)
from thefrontoffice.adapters.outbound.competitions.nfl.forecast import Forecasts
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import current_lineup
from thefrontoffice.adapters.outbound.competitions.nfl.model import (
    FREE_AGENT,
    Game,
    Phase,
    PlayerInfo,
    Projection,
    Team,
    active,
    by_club,
    fielded,
    kicked_off,
    open_spots,
)
from thefrontoffice.adapters.outbound.competitions.nfl.reserves import ReserveLog
from thefrontoffice.adapters.outbound.competitions.nfl.rules import (
    EASTERN,
    FANTASY_POSITIONS,
    SEASON_WEEKS,
    playoff_round,
    scoring_name,
    season_end,
)
from thefrontoffice.adapters.outbound.competitions.nfl.sleeper import gather, rostered, rules
from thefrontoffice.adapters.outbound.competitions.nfl.starters import StarterLog
from thefrontoffice.adapters.outbound.competitions.nfl.week import (
    Live,
    Scoreboard,
    Week,
    counted,
    opponent_of,
    projections_for,
    team_name,
    week_dates,
    weeks_played,
    zero_projection,
)
from thefrontoffice.adapters.outbound.competitions.nfl.worth import lineup_value
from thefrontoffice.adapters.outbound.competitions.perceived import FORGETFUL, RankLog
from thefrontoffice.adapters.outbound.competitions.seeds import seed
from thefrontoffice.adapters.outbound.competitions.teammates import surname
from thefrontoffice.adapters.outbound.competitions.trades import resolve_sides
from thefrontoffice.adapters.outbound.platforms.espn.client import ESPNSource
from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperNFLSource
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    SleeperLeague,
    SleeperRoster,
    Transaction,
)
from thefrontoffice.domain.errors import (
    LeagueNotFoundError,
    NotFoundError,
    PlayerNotFoundError,
    TeamNotFoundError,
)
from thefrontoffice.domain.models import (
    Action,
    Build,
    ClaimWindow,
    CompetitionContext,
    Freshness,
    LeagueSchedule,
    MatchupInput,
    MoveBudget,
    MoveLog,
    Offer,
    Outcomes,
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
    RangeSearch,
    RosterMove,
    ScheduleGrid,
    SeasonInput,
    SeasonResults,
    Side,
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
    urgency_rank,
)
from thefrontoffice.domain.ports import LeagueRef, UntouchableSource

logger = logging.getLogger(__name__)

# Where the moves are actually made. Sleeper routes on these — an invented
# path 404s — so they are addresses rather than guesses.
LEAGUE_URL = "https://sleeper.com/leagues/{league_id}"
PLAYER_URL = "https://sleeper.com/players/nfl/{player_id}"

# Sleeper serves portraits off its own CDN, keyed by the same player_id the
# rest of the API uses, with no key and no lookup.
PORTRAIT_URL = "https://sleepercdn.com/content/nfl/players/{player_id}.jpg"
# Lowercase or it 404s, where a club's abbreviation is upper everywhere else.
TEAM_LOGO_URL = "https://sleepercdn.com/images/team_logos/nfl/{team}.png"


TRENDING, INJURED = "Trending", "IR"
VIEWS = (TRENDING, INJURED)
"""The free-agent lists beside the whole pool, as Sleeper's app offers them; asked for in any case."""

TRENDING_HOURS, TRENDING_LIMIT = 24, 50
"""Sleeper's trending window and how many of its most-added players to read."""

ADDS_COLUMN = "Adds"
"""How many leagues added a trending player in the window."""


class SleeperNFLProvider:
    """CompetitionProvider for Sleeper points-league football."""

    def __init__(
        self,
        username: str,
        *,
        client: SleeperNFLSource,
        espn: ESPNSource,
        untouchable: UntouchableSource,
        starters: StarterLog,
        pregame: ProjectionLog,
        reserves: ReserveLog,
        ranks: RankLog = FORGETFUL,
    ):
        """Every collaborator from bootstrap, which is the one place a real client is built.

        The username is required: whether one is set, and what to set when it
        is not, is the registry entry's to say before this is ever built. `ranks` keeps each day's ADP, which a trade
        made that day is priced on once it is past.
        """
        self.username = username
        self.client = client
        self.espn = espn
        self.untouchable = untouchable
        self.starters = starters
        self.pregame = pregame
        self.reserves = reserves
        self.ranks = ranks
        self.scoreboard = Scoreboard(client, espn)
        self.forecasts = Forecasts(client)
        self._user_id: str | None = None
        # One request's week, kept for that request: the summary and the
        # forecast beside it both need it, and gathering it is most of the wait.
        self._weeks: dict[tuple[str, int | None], Week] = {}

    # ── leagues ─────────────────────────────────────────────────────

    def _resolve_user_id(self) -> str:
        if self._user_id:
            return self._user_id
        self._user_id = self.client.get_user(self.username).user_id
        return self._user_id

    def list_leagues(self) -> list[LeagueRef]:
        leagues = self.client.get_leagues(self._resolve_user_id(), self.client.get_nfl_state().season)
        return [
            LeagueRef(
                league_id=lg.league_id,
                name=lg.name,
                detail=f"{lg.total_rosters}-team · {scoring_name(lg.scoring_format)}",
                url=LEAGUE_URL.format(league_id=lg.league_id),
            )
            for lg in leagues
        ]

    def scored_since(self, league_id: str, player_ids: Sequence[str], week: int) -> dict[str, Stat]:
        """Each player's points, in this league's scoring, in every game from `week` on that he played."""
        appearances = self._week(league_id).evidence.appearances
        played = {pid: [(game.week, game.points) for game in appearances.get(pid, ())] for pid in player_ids}
        return scored.since(played, week, "game")

    def binding(self, league_id: str, marks: frozenset[str]) -> frozenset[str]:
        """Which of `marks` bind a drop in the week being played (`Week.binding`): none in a redraft league's
        playoffs. Read off the league and the week alone, not the week's whole gathering."""
        phase = self.client.get_nfl_state()
        week = gather.current_week(phase)
        if self._played_out(phase, week):
            week += 1
        league = self._league(league_id, phase.season)
        return untouchables.binding(marks, playoffs=bool(playoff_round(league, week)), keeps=league.keeps)

    def freshness(self, league_id: str) -> Freshness:
        """Current: every page asks the platform, keeping a copy only as long as it holds."""
        return freshness.live()

    def refresh(self, league_id: str) -> int:
        """Drop what is cached of the league and of the week being played."""
        self._weeks.clear()
        return self.client.forget_league(league_id)

    def _league(self, league_id: str, season: str) -> SleeperLeague:
        for lg in self.client.get_leagues(self._resolve_user_id(), season):
            if lg.league_id == league_id:
                return lg
        raise LeagueNotFoundError(f"league {league_id} is not one of yours this season")

    def _this_season(self, league_id: str) -> SleeperLeague:
        return self._league(league_id, self.client.get_nfl_state().season)

    def _mine(self, rosters: Sequence[SleeperRoster], league_id: str) -> SleeperRoster:
        user_id = self._resolve_user_id()
        for roster in rosters:
            if roster.owner_id == user_id:
                return roster
        raise LeagueNotFoundError(f"you do not own a roster in league {league_id}")

    def move_budget(self, league_id: str) -> list[MoveBudget]:
        """What is left of the season's waiver budget where the league bids for claims, and your place in the
        waiver order: read off the rosters, so no week is gathered for it."""
        league = self._this_season(league_id)
        mine = self._mine(self.client.get_rosters(league_id), league_id)
        faab = league.waiver_budget - mine.waiver_budget_used if league.waiver_budget else None
        return budget.waivers(faab, mine.waiver_position)

    def claim_windows(self, league_id: str, player_ids: Sequence[str]) -> list[ClaimWindow]:
        """Each of `player_ids` on waivers, with the day his claim clears (`rules.clears`) and his club's games
        before it: dropped within the league's clear days, or locked since his game kicked off until the next run.

        The run day is the league's `waiver_day_of_week`, else the weekday its claims last went through this week
        or last; a player whose window needs one the league does not give gets none rather than a guess.
        """
        state = self.client.get_nfl_state()
        weeks = [w for w in (state.week - 1, state.week) if w > 0]
        found = self.client.get_transactions_bulk(league_id, weeks).values.values()
        moves = sorted((t for each in found for t in each), key=lambda t: t.when)
        waivers = _waivers(self._this_season(league_id), moves)
        latest = {pid: t for t in moves for pid in (*t.adds, *t.drops)}
        dropped = {pid: _eastern_day(t.when) for pid, t in latest.items() if pid in t.drops}
        today = datetime.now(UTC).astimezone(EASTERN).date()
        catalog = self.client.get_nfl_players()
        kicked = _kicked(self.scoreboard, state.season, state.week)
        schedule = [g for week in self.scoreboard.schedule(state.season).values() for g in week]
        windows = []
        for pid in player_ids:
            club = catalog[pid].team if pid in catalog else ""
            mine = [(d, g) for g in schedule if club and club in (g.home, g.away) and (d := parse_day(g.date))]
            played = [d for d, g in mine if d < today or (d == today and kicked(g))]
            ahead = [d for d, g in mine if d > today or (d == today and not kicked(g))]
            day = rules.clears(waivers, dropped=dropped.get(pid), played=played, games=ahead, today=today)
            if day is not None:
                windows.append(claims.window(pid, day, ahead, today))
        return windows

    @staticmethod
    def _signable(state: Week) -> Callable[[str], bool]:
        """Whether a player could be added at all, by id — the wire's own rule, for those who look ahead."""
        return lambda pid: (meta := state.players.get(pid)) is not None and views.is_signing(meta)

    # ── players ─────────────────────────────────────────────────────

    def roster(self, league_id: str) -> list[PlayerCard]:
        """The full roster, with the depth and experience a week view leaves out."""
        state = self._week(league_id)
        cards = views.cards(
            state, views.lineup_order(state, state.roster), state.starter_ids, reserve=views.held(state.roster)
        )
        return self._with_market(views.with_playoffs(cards, state, self.scoreboard.schedule(state.season)), state)

    def roster_move(self) -> RosterMove:
        """A waiver claim, or an add once he has cleared waivers."""
        return "waiver"

    def teams(self, league_id: str) -> list[TeamRef]:
        """Everyone in the league, yours first. Records only, so no week is gathered for it."""
        self._this_season(league_id)
        rosters = self.client.get_rosters(league_id)
        mine = self._mine(rosters, league_id)
        names = self.client.get_league_users(league_id)
        refs = [
            TeamRef(
                team_id=str(r.roster_id),
                name=team_name(names, r),
                detail=f"{r.record} · {r.points_for:.2f} pts",
                is_mine=r.roster_id == mine.roster_id,
            )
            for r in rosters
        ]
        return sorted(refs, key=lambda ref: (not ref.is_mine, ref.name.lower()))

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        """Somebody else's squad, in the same columns as your own."""
        state = self._week(league_id)
        roster = self._team(state, team_id)
        cards = views.cards(
            state, views.lineup_order(state, roster), set(roster.starter_ids), reserve=views.held(roster)
        )
        return self._with_market(views.with_playoffs(cards, state, self.scoreboard.schedule(state.season)), state)

    def _with_market(self, cards: list[PlayerCard], state: Week) -> list[PlayerCard]:
        """Each card with the call on his price (`views.with_market`), against last season's games where they load."""
        return views.with_market(cards, state, self.forecasts.last_season(state.season, state.league))

    @staticmethod
    def _team(state: Week, team_id: str) -> Team:
        """The league's team with that id.

        Raises:
            TeamNotFoundError: none has it.
        """
        roster = next((r for r in state.rosters if str(r.roster_id) == team_id), None)
        if roster is None:
            raise TeamNotFoundError(team_id=team_id)
        return roster

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        """Everyone nobody in the league holds, the best fit for your lineup first (`views.by_fit`).

        The catalog is twelve thousand players and all but a couple of hundred
        are free, so the pool is cut to the positions a fantasy league actually
        scores — the rest is practice-squad depth nobody is deciding about.
        That still leaves four thousand, which is why this is a page.

        Raises:
            InvalidRequestError: a `query.view` that is not one of `VIEWS`.
        """
        view = paging.view(query, VIEWS)
        state = self._week(league_id)
        available = [
            (state.projections.get(pid), pid, meta)
            for pid, meta in state.players.items()
            if pid not in state.owned and views.is_signing(meta)
        ]
        # Ranked on the projection, and among the unprojected on depth chart —
        # a starter with no projection yet is worth more than a fourth-stringer.
        available.sort(key=lambda row: (-(row[0].points if row[0] else 0.0), row[2].depth_chart_order or 99))
        ids = [pid for _, pid, _ in available]
        adds: dict[str, int] = {}
        if view == TRENDING:
            # Sleeper's own trending adds, most added first, as its app lists them.
            adds = {t.player_id: t.count for t in self.client.get_trending("add", TRENDING_HOURS, TRENDING_LIMIT)}
            ids = sorted((pid for pid in ids if pid in adds), key=lambda pid: -adds[pid])
        elif view == INJURED:
            # Soonest back first, as projected among the same day; no estimate last.
            ids = sorted(
                (pid for pid in ids if state.players[pid].injury_status.upper() == "IR"),
                key=lambda pid: state.injuries.returns(pid) or date.max,
            )
        ranked = views.cards(state, ids, starters=set(), wire=True, ahead=outlook.rest_of_season(self.client, state))
        # The bar a keeper must clear: the bench player an add would cost, as the to-do list picks him.
        drop = (
            actions.drop_candidate(state, state.bench, set()) if open_spots(state.league, state.roster) <= 0 else None
        )
        today = datetime.now(EASTERN).date()
        against = state.ahead.get(drop.player_id) if drop else None
        ranked = pickups.on_wire(ranked, pickups.holds_value(state.ahead, against), today)
        if not view:
            ranked = views.by_fit(state, ranked)
        schedule = self.scoreboard.schedule(state.season)
        ranked = views.with_playoffs(ranked, state, schedule)
        if view == INJURED:
            ranked = views.with_returns(ranked, state, schedule)
        if adds:
            ranked = [
                card.model_copy(update={"columns": {**card.columns, ADDS_COLUMN: str(adds[card.player_id])}})
                for card in ranked
            ]
        return paging.page(ranked, query).model_copy(update={"views": list(VIEWS), "watchable": True})

    def search_players(self, league_id: str, text: str, limit: int = 10) -> list[PlayerRef]:
        """Anyone on an NFL roster at a fantasy position whose name holds `text`, the best projected first."""
        state = self._week(league_id)
        wanted = normalize_name(text)
        if not wanted:
            return []
        found = [
            (pid, meta)
            for pid, meta in state.players.items()
            if views.is_signing(meta) and wanted in normalize_name(meta.name)
        ]
        found.sort(key=lambda row: -(state.projections[row[0]].points if row[0] in state.projections else 0.0))
        return [
            PlayerRef(
                player_id=pid,
                name=meta.name,
                detail=" · ".join(part for part in (meta.position, meta.team, history.owner(state, pid)) if part),
            )
            for pid, meta in found[:limit]
        ]

    def playoff_runs(self, league_id: str, player_ids: Sequence[str]) -> dict[str, PlayoffRun]:
        """Each player's run over the league's fantasy playoff weeks left (`views.playoff_runs`)."""
        state = self._week(league_id)
        return views.playoff_runs(state, self.scoreboard.schedule(state.season), player_ids)

    def projected_games(self, league_id: str) -> tuple[str, list[ProjectedGame]]:
        """Your players' games this season beside Sleeper's projection of each (`drawer.projected_games`)."""
        return drawer.SOURCE, drawer.projected_games(self._week(league_id))

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        """One player: the week, what makes the projection, and who they are."""
        state = self._week(league_id)
        schedule = self.scoreboard.schedule(state.season)
        detail = drawer.detail(self.client, state, player_id, schedule)
        if not detail.available:
            figures = views.market_figures([player_id], state, self.forecasts.last_season(state.season, state.league))
            detail = market_reads.with_call(detail, figures.get(player_id), "pts")
        return detail.model_copy(
            update={
                "playoff_run": views.playoff_runs(state, schedule, [player_id]).get(player_id),
                "url": PLAYER_URL.format(player_id=player_id),
                "team_logo_url": TEAM_LOGO_URL.format(team=detail.team.lower()) if detail.team != FREE_AGENT else "",
                # A team defense has no headshot — the CDN 404s on its abbreviation —
                # and the crest beside the club name already says who it is.
                "image_url": "" if detail.position == "DEF" else PORTRAIT_URL.format(player_id=player_id),
            }
        )

    # ── trades ──────────────────────────────────────────────────────

    def build_trade_context(self, league_id: str, proposal: TradeProposal) -> CompetitionContext:
        """Price both sides of a trade against the current roster, on the same week every other view reads."""
        state = self._week(league_id)
        index = self._name_index(state.projections, state.players)
        giving, receiving = resolve_sides(proposal, index.lookup)

        return prompt.trade(state, giving, receiving)

    # ── the wire ────────────────────────────────────────────────────

    def build_wire_context(self, league_id: str, player_ids: list[str]) -> CompetitionContext:
        """The prompt asking for one call per listed free agent.

        Each candidate carries what every player line carries — projection,
        role, matchup, news — plus how he fits this lineup, and the id the
        call has to name. The roster beside them is who could make way.

        Raises:
            PlayerNotFoundError: an id is rostered in this league, or unknown.
        """
        state = self._week(league_id)
        unavailable = [pid for pid in player_ids if pid in state.owned or pid not in state.players]
        if unavailable:
            raise PlayerNotFoundError(unavailable)

        candidates = {p.player_id: p for p in projections_for(player_ids, state.projections, state.players)}
        fits = {pid: fit.text() for pid, p in candidates.items() if (fit := views.fit(state, p))}
        return prompt.wire(state, candidates, fits)

    @staticmethod
    def _name_index(projections: Mapping[str, Projection], players: Mapping[str, PlayerInfo]) -> NameIndex[Projection]:
        """Every projectable player, looked up by the name a user would type."""
        index: NameIndex[Projection] = NameIndex()
        for projection in projections.values():
            index.add(projection.name, projection)
        # Players with no projection are still tradeable — a bye, or a stash.
        for player_id, meta in players.items():
            if player_id not in projections and meta.position:
                index.add(meta.name, zero_projection(player_id, meta))
        return index

    # ── the week ────────────────────────────────────────────────────

    def build_context(self, league_id: str) -> CompetitionContext:
        """Gather the week, then render it as the text a model reads.

        Carries the same to-do list the page shows, numbered, so the model
        judges the moves somebody is looking at rather than inventing its own.
        """
        state = self._week(league_id)
        context = prompt.build(
            state,
            [item.action for item in self._tasks(state)],
            gather.trending(self.client),
            kicked_off=bool(self.scoreboard.started(state)),
            over=self.scoreboard.over(state.season, state.week),
        )
        context.movable = self._movable(state)
        return context

    def _movable(self, state: Week) -> frozenset[str]:
        """Who a move could still name: yours outside IR and taxi, and anyone unowned, before their kickoff."""
        started = self.scoreboard.started(state)
        mine = set(active(state.roster))
        return frozenset(
            meta.name
            for pid, meta in state.players.items()
            if (pid in mine or pid not in state.owned) and meta.team not in started
        )

    def _week(self, league_id: str, browse: int | None = None) -> Week:
        """The week being played, or the one `browse` names, gathered once per provider — which is once per request."""
        key = (league_id, browse)
        if key not in self._weeks:
            self._weeks[key] = self._gather_week(league_id, browse)
        return self._weeks[key]

    def _gather_week(self, league_id: str, browse: int | None = None) -> Week:
        """Everything both the header and the prompt are derived from.

        Gathered once because the two would otherwise fetch the same
        projections and re-run the same lineup solve, and could then disagree
        about the totals by a rounding.

        With `browse`, another week of the season: one played with the rosters
        and lineups that played it, one to come with each roster's best lineup
        on that week's projections. Neither carries the evidence or the news,
        which only the week being played's to-do list and prompt read.
        """
        phase = self.client.get_nfl_state()
        current, season = gather.current_week(phase), phase.season
        league = self._league(league_id, season)
        matchups = gather.matchups(self.client, league_id, current)
        rosters = self.client.get_rosters(league_id)
        if self._played_out(phase, current):
            rosters = rostered.banked(rosters, matchups, current, league)
            current += 1
            matchups = gather.matchups(self.client, league_id, current)

        week = current if browse is None else browse
        if browse is not None and not 1 <= browse <= max(season_end(league), current):
            raise NotFoundError(f"week {week} of the {season} season")
        if week != current:
            matchups = gather.matchups(self.client, league_id, week)
        if week < current:
            rosters = rostered.as_played(gather.records_before(self.client, league_id, week, rosters, league), matchups)
        rosters = rostered.with_lineups(rosters, matchups)

        catalog = self.client.get_nfl_players()
        reports = gather.reports_for(self.espn, catalog, season)
        designations = injuries.designations(reports.by_player)
        players = injuries.catalog(catalog, designations, lambda meta, status: replace(meta, injury_status=status))
        published = self.client.get_projections(
            season, week, league.scoring_format, FANTASY_POSITIONS, league.scoring_rules
        )
        projections = {pid: counted(p) for pid, p in injuries.reported(published, designations).items()}
        if week > current:
            # Sleeper copies a roster's standing lineup into weeks to come, a dropped
            # player and all: what a week ahead holds is the best each roster can field.
            rosters = rostered.best_lineups(rosters, league.starting_slots, projections, players)
        roster = self._mine(rosters, league_id)
        browsing = week != current
        drawn = bracket.read(self.client, league_id) if league.playoff_week_start else None
        projected = projections_for(fielded(roster), projections, players)

        week_state = Week(
            evidence=evidence.Evidence()
            if browsing
            else gather.season_evidence(self.client, season, week, league, phase.is_regular_season, players),
            news=PlayerNews() if browsing else gather.player_news(self.espn, catalog, self.starters),
            injuries=reports,
            current=current if browsing else 0,
            is_regular_season=phase.is_regular_season,
            league=league,
            roster=roster,
            rosters=rosters,
            names=self.client.get_league_users(league_id),
            # Sleeper keeps the regular season's pairings in a playoff week: the bracket says who plays whom.
            matchups=bracket.paired(matchups, league, drawn, week),
            bracket=drawn,
            carried=bracket.carried(self.client, league, week),
            week=week,
            season=season,
            projections=projections,
            players=players,
            projected=projected,
            lineup=current_lineup(league.starting_slots, roster.starter_ids, projected),
            rank=lineup_value,
            untouchable=self.untouchable.of(league_id),
        )
        # What a drop is weighed by: only the week being played's to-do list drops anybody.
        if browsing:
            return week_state
        past = gather.past_projections(self.client, season, week, league, phase.is_regular_season)
        # This week's, as first read before each game: what a slump reads his game against once it is played.
        started = self.scoreboard.started(week_state)
        pregame.record(self.pregame, season, week, projections, started)
        # Your slots, as each player locks: Sleeper keeps only today's, and a week judged later needs that week's.
        reserves.record(self.reserves, league_id, week, roster, players, started)
        ahead = outlook.weeks_left(self.client, week_state) or {}
        games = self.scoreboard.schedule(season).get(week, ())
        return replace(
            week_state,
            ahead=outlook.rates(ahead),
            projected_weeks=outlook.projected_weeks(ahead),
            game_days={club: game.date for club, game in by_club(games).items() if game.date},
            fixtures=_fixtures(self.scoreboard.schedule(season), week),
            standings=gather.standings(self.espn) if week_state.playoffs else {},
            upcoming=ahead.get(week + 1, {}),
            past=past,
            pregame=pregame.kept(self.pregame, season, weeks_played(week, phase.is_regular_season)),
        )

    def _played_out(self, phase: Phase, week: int) -> bool:
        """Whether the week Sleeper calls current has nothing left to play.

        Sleeper moves on a day or two after the last game — once Monday night is
        over, the week a manager is setting is the next one, and a page still on
        the finished week answers a question nobody can act on.
        """
        return phase.is_regular_season and week < SEASON_WEEKS and self.scoreboard.over(phase.season, week)

    def summary(self, league_id: str) -> Summary:
        """The week as it stands: both lineups and the to-do list, which carries the swaps. No model."""
        state = self._week(league_id)
        return self._summary(state, [termed(state, item) for item in self._with_short_week(state, self._tasks(state))])

    def week_of(self, league_id: str, week: int) -> Summary:
        """Any week of the season as it was played or as it projects: both lineups, and no to-do list."""
        return self._summary(self._week(league_id, week), None)

    def games_of(self, league_id: str, week: int) -> Slate:
        """The real games of any week of the season, each with where it stands and who has players in it, and its byes."""
        state = self._week(league_id)
        if not 1 <= week <= max(season_end(state.league), state.week):
            raise NotFoundError(f"week {week} of the {state.season} season")
        schedule = self.scoreboard.schedule(state.season)
        games = schedule.get(week, [])
        return Slate(
            games=league.matches(state, games, self.scoreboard.week_board(state.season, week)),
            byes=league.byes(schedule, week),
        )

    def schedule_grid(self, league_id: str, week: int | None = None) -> ScheduleGrid:
        """Every club's game in each week from `week` (the one being played without one) through the fantasy final,
        the league's playoff weeks marked and each opponent ranked by what its defense gives up (`grid.grid`).

        Raises:
            NotFoundError: the season has no such week.
        """
        state = self._week(league_id)
        start = week if week is not None else state.week
        if not 1 <= start <= max(season_end(state.league), state.week):
            raise NotFoundError(f"week {start} of the {state.season} season")
        last = season_end(state.league)
        return grid.grid(
            state, self.scoreboard.schedule(state.season), start, self._opponents(league_id, state, start, last)
        )

    def _opponents(self, league_id: str, state: Week, first: int, last: int) -> dict[int, Team]:
        """Your fantasy opponent in each week from `first` to `last`, from the league's schedule and, in the playoffs,
        its bracket; a week whose matchups will not load, or that pairs you with nobody, has none."""
        found = self.client.get_matchups_bulk(league_id, list(range(first, last + 1)))
        if found.failures:
            logger.warning(f"Marking no opponent in weeks {sorted(found.failures)}: their matchups would not load")
        teams = {team.roster_id: team for team in state.rosters}
        opponents: dict[int, Team] = {}
        for week, entries in found.values.items():
            paired = opponent_of(bracket.paired(entries, state.league, state.bracket, week), state.roster.roster_id)
            if paired is not None and (team := teams.get(paired[1].roster_id)) is not None:
                opponents[week] = team
        return opponents

    def _summary(self, state: Week, to_do: list[Action] | None) -> Summary:
        live = self.scoreboard.live(state)
        # The bench as the page shows it, best projected first, with the reserve slots apart.
        bench, reserve = views.sitting(
            [views.spot(p, state.scheduled, live=live) for p in sorted(state.sitting, key=lambda p: -p.points)],
            state.roster,
        )
        # No fixture notes: a bye is on the player's own row, and on the to-do
        # list when it costs a starter, so a list of clubs would say it twice.
        summary = Summary(
            headline=prompt.headline(
                state, kicked_off=bool(live.started), over=self.scoreboard.over(state.season, state.week)
            ),
            mine=Side(
                name="Your lineup",
                record=state.roster.record,
                points=views.side_total(state, live),
                lineup=[
                    views.released(views.lineup_spot(slot, state.scheduled, live), state.roster)
                    for slot in state.lineup
                ],
                bench=bench,
                reserve=reserve,
                open_spots=open_spots(state.league, state.roster),
            ),
            opponent=self._opponent(state, live),
            result=prompt.settled(state, over=self.scoreboard.over(state.season, state.week)),
            bracket=bracket.described(
                state.league,
                bracket.spot(state.league, state.bracket, state.roster.roster_id, state.week),
                state.week,
                {team.roster_id: state.team_name(team) for team in state.rosters},
            ),
            actions=to_do,
            window=self._window(state, self.scoreboard.games(state)),
            weeks=WeekRange(
                week=state.week,
                current=state.current or state.week,
                first=1,
                last=max(season_end(state.league), state.current or state.week),
            ),
        )
        return summary.model_copy(update={"actions": deadlines.at_kickoff(to_do, summary.mine, "kickoff")})

    def _tasks(self, state: Week) -> list[actions.Item]:
        """The week's to-do list, each item with what it is about: the week's moves, then any IR stash."""
        started = self.scoreboard.started(state)
        listed = actions.build(state, self.scoreboard.games(state), started, actions.wire(state, self._signable(state)))
        schedule = self.scoreboard.schedule(state.season)
        stashed = stash.to_do(self.client, state, schedule, self._signable(state), listed, started)
        held = playoff_stash.to_do(self.client, state, schedule, self._signable(state), [*listed, *stashed], started)
        return sorted([*listed, *stashed, *held], key=lambda item: urgency_rank(item.action.urgency))

    def _with_short_week(self, state: Week, listed: list[actions.Item]) -> list[actions.Item]:
        """The list with next week flagged where byes and injuries leave it short, in place of its bye items."""
        # Never a drop the rest of the list already names, nor a player it moves.
        claimed = {pid for item in listed for pid in (item.action.player_id, item.action.replaces, item.action.drop)}
        # Read on the roster the list's own moves leave: a slot its pickup fills is not short, and a player it
        # brings off IR takes a spot.
        adds = [item.action.player_id for item in listed if item.is_pickup or item.move == "ir"]
        drops = [item.action.drop for item in listed if item.action.drop]
        try:
            ahead = outlook.build(
                self.client,
                state,
                self.scoreboard.schedule(state.season),
                self._signable(state),
                claimed - {""},
                adds=adds,
                drops=drops,
            )
        except SleeperAPIError as e:
            logger.warning(f"Continuing without the weeks ahead: {e}")
            return listed
        short = outlook.to_do(ahead, state)
        if short is None:
            return listed
        return [item for item in listed if item.move != "bye"] + [short]

    def _window(self, state: Week, games: Mapping[int, Sequence[Game]]) -> str:
        """Which week, and when it is actually played.

        A week with no dates on it is a number, and the number is the one thing
        somebody already knows.
        """
        span = week_dates(games.get(state.week, []))
        return f"Week {state.week} · {span}" if span else f"Week {state.week}"

    def schedule(self, league_id: str) -> LeagueSchedule:
        """The season, the table, this week's real games, and what the league did."""
        state = self._week(league_id)
        return league.build(self.client, state, self.scoreboard.schedule(state.season))

    def _opponent(self, state: Week, live: Live) -> Side | None:
        """The team you are playing, and what they are starting; None on a bye or an unpaired week."""
        if state.matchup is None or state.opponent is None:
            return None
        return views.opponent_side(state, state.opponent, state.matchup[1].points, live)

    # ── the matchup, simulated ──────────────────────────────────────

    def matchup_input(self, league_id: str, candidates: Sequence[str] = ()) -> MatchupInput | None:
        """This week's matchup, ready to simulate; None where there is no opponent to play.

        With `candidates`, the moves priced are every legal start of each of
        those free agents rather than the bench's swaps and the to-do list's pickups.
        """
        state = self._week(league_id)
        if state.opponent is None:
            return None
        seeded = seed(league_id, state.week)
        if candidates:
            return self.forecasts.wire(state, self.scoreboard, state.opponent, candidates, seeded)
        return self.forecasts.matchup(state, self.scoreboard, state.opponent, self._tasks(state), seeded)

    def played_week(self, league_id: str, week: int) -> tuning.PlayedWeek:
        """A finished week's players, for scoring ranges: what was known before it, and what each scored."""
        return self.forecasts.played_week(self._this_season(league_id), week)

    def range_search(self) -> RangeSearch:
        return tuning.SEARCH

    def ranged_games(
        self, league_id: str, weeks: Sequence[int], candidates: Sequence[Mapping[str, float]]
    ) -> list[list[tuple[Outcomes, float]]]:
        """Every player-game of `weeks` under each of `candidates`, each week read once."""
        played = [self.played_week(league_id, week) for week in weeks]
        return [tuning.ranged(played, candidate) for candidate in candidates]

    def played_weeks(self, league_id: str) -> list[int]:
        """Every finished week but the first, which has no games before it to shape a range."""
        return list(range(2, self.client.get_nfl_state().week))

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        """Every matchup of `week`, rebuilt as it stood before kickoff, with how it ended.

        Args:
            settings: searched settings to range players with in place of the app's own.
        """
        user_id = self._resolve_user_id()
        mine = next((r.roster_id for r in self.client.get_rosters(league_id) if r.owner_id == user_id), None)
        return self.forecasts.played_matchups(
            self._this_season(league_id),
            week,
            tuning.settings(settings or {}),
            lambda matchup_id: seed(league_id, week, matchup_id),
            mine,
        )

    # ── the season ──────────────────────────────────────────────────

    def _season_seed(self, league_id: str, state: Week) -> int:
        """The same season simulation all week, for the same league."""
        return seed(league_id, "season", state.week)

    def season_input(self, league_id: str) -> SeasonInput | None:
        """The rest of the regular season, ready to simulate to the playoffs."""
        state = self._week(league_id)
        return league.season_input(
            self.client, state, seed=self._season_seed(league_id, state), scoreboard=self.scoreboard
        )

    def race(self, league_id: str) -> Race | None:
        """The playoff race this week (`league.race`); None in the playoffs.

        Raises:
            PlatformError: a week's matchups would not load.
        """
        return league.race(self.client, self._week(league_id))

    def season_results(self, league_id: str) -> SeasonResults:
        """Every regular-season week finished, each team's points in it, and your lineup against the best one
        (`results.season_results`).

        Raises:
            PlatformError: a week's matchups would not load.
        """
        return results.season_results(self.client, self._week(league_id), self.reserves)

    def weeks_ahead(self, league_id: str, team_id: str = "") -> Outlook:
        """The next few weeks as a roster stands, yours by default, with a pickup for any that byes and injuries leave short."""
        state = self._week(league_id)
        if team_id:
            state = replace(state, roster=self._team(state, team_id))
        return outlook.build(self.client, state, self.scoreboard.schedule(state.season), self._signable(state))

    def plan_inputs(self, league_id: str) -> PlanInputs:
        """The outlook's weeks, the free agents projected most paired with the to-do's drops, each with the points the
        best lineup gains in every week, and the adds a plan makes a week (`nfl/planner.py`); no weeks after the
        regular season."""
        state = self._week(league_id)
        return planner.inputs(self.client, state, self._signable(state), self.move_budget(league_id))

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket | None:
        """The rest of the season, with the one-for-one trades that would help both lineups. A points league has no
        categories, so a `build` punts nothing."""
        state = self._week(league_id)
        return market.build(
            self.client, state, seed=self._season_seed(league_id, state), scoreboard=self.scoreboard, ranks=self.ranks
        )

    def perceived_market(self, league_id: str) -> PerceivedMarket | None:
        """How the league's managers see its players today, and saw them in each completed trade's week
        (`perceived.today`): what the curve pricing names is fit on, read whether or not trading is still open."""
        return perceived.today(self.client, self._week(league_id), log=self.ranks, day=datetime.now(EASTERN).date())

    def trade_window(self, league_id: str) -> TradeWindow:
        """Whether the league takes trades this week (`market.window`), its deadline week dated from the schedule."""
        state = self._week(league_id)
        return market.window(state, self.scoreboard.schedule(state.season))

    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        """Every roster's needs: thin positions in its best lineup this week, depth, and returns with no spot."""
        return league.team_needs(self._week(league_id), datetime.now(UTC).date())

    def usage_trends(self, league_id: str) -> UsageTrends:
        """Snap share, target share and touches over each player's last three games beside his season: yours, and the
        biggest rising roles on the wire and the league's other rosters (`trends.board`)."""
        return trends.board(self._week(league_id))

    def counter_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        """The rest of the season with the counters to one offer that help your lineup (`market.counter`).

        Raises:
            TeamNotFoundError, PlayerNotFoundError: the offer names a roster or a player not where it says.
        """
        state = self._week(league_id)
        seed = self._season_seed(league_id, state)
        return market.counter(self.client, state, seed, offer, scoreboard=self.scoreboard, ranks=self.ranks)

    def offer_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        """The rest of the season with one trade offered priced (`market.offer`), by Sleeper ids.

        Raises:
            TeamNotFoundError, PlayerNotFoundError: the offer names a roster or a player not where it says.
        """
        state = self._week(league_id)
        seed = self._season_seed(league_id, state)
        return market.offer(self.client, state, seed, offer, scoreboard=self.scoreboard, ranks=self.ranks)

    def shop_market(
        self, league_id: str, player_id: str, team_id: str | None = None, build: Build | None = None
    ) -> TradeMarket | None:
        """The rest of the season with the trades giving one of your players (`market.shop`), by Sleeper ids.

        Raises:
            TeamNotFoundError, PlayerNotFoundError: `team_id` or `player_id` is not where it says.
        """
        state = self._week(league_id)
        seed = self._season_seed(league_id, state)
        return market.shop(self.client, state, seed, player_id, team_id, scoreboard=self.scoreboard, ranks=self.ranks)

    def move_log(self, league_id: str) -> MoveLog:
        """Every completed move in the league this season, a request a week, each cached."""
        return history.season(self.client, self._week(league_id))

    def trades_made(self, league_id: str) -> TradeLog:
        """Every trade your roster made this season, each side's fantasy points in the weeks since."""
        return history.trades(self.client, self._week(league_id))


def _fixtures(schedule: Mapping[int, Sequence[Game]], week: int) -> dict[str, dict[int, str]]:
    """Each club's game dates from `week` through the regular season's last, by week (`Week.fixtures`)."""
    found: dict[str, dict[int, str]] = {}
    for at in range(week, SEASON_WEEKS + 1):
        for club, game in by_club(schedule.get(at, ())).items():
            found.setdefault(club, {})[at] = game.date
    return found


def _waivers(league: SleeperLeague, moves: Sequence[Transaction]) -> rules.Waivers:
    """How the league's waivers run: its own settings, its run day else the weekday its claims last went through."""
    runs = [t.when for t in moves if t.kind == "waiver" and t.when]
    seen = _eastern_day(max(runs)).weekday() if runs else None
    return rules.Waivers(
        run_day=league.waiver_day if league.waiver_day is not None else seen,
        daily=league.daily_waivers,
        clear_days=league.waiver_clear_days,
    )


def _eastern_day(when: int) -> date:
    """The Eastern day of an instant Sleeper gives in epoch milliseconds."""
    return datetime.fromtimestamp(when / 1000, UTC).astimezone(EASTERN).date()


def _kicked(scoreboard: Scoreboard, season: str, week: int) -> Callable[[Game], bool]:
    """Whether a game of today's has kicked off: its schedule says so, or the live scoreboard, read only if asked."""

    def kicked(game: Game) -> bool:
        if kicked_off(game.status):
            return True
        board = scoreboard.week_board(season, week)
        return game.home in board and board[game.home].state != "pre"

    return kicked


STASHED = pickups.Term("keeper", "Keeper: a stash for the weeks after he returns.")
"""An IR stash is held for later by definition: never this week's games."""


def termed(state: Week, item: actions.Item) -> Action:
    """A pickup marked streamer or keeper (`pickups.term`): his teammate split's reading of whose role he is doing,
    and his projected points a game over the weeks left against the drop's, named — never against the starter a
    form call benches. In the playoffs, over the weeks your season still counts for alone (`actions.keep_value`, the
    figure the drop was chosen by): a keeper for weeks you are out of the bracket is no keeper."""
    action = item.action
    if item.move == "stash":
        return pickups.labelled(action, STASHED)
    if not item.is_pickup:
        return action
    meta = state.players.get(action.player_id)
    split = next(iter(state.teammates.splits(meta)), None) if meta else None
    dropped = state.players.get(action.drop) if action.drop else None
    span, per = pickups.REST_OF_SEASON, "a game"
    if state.playoffs:
        ahead, against = _kept_to_last(state, action.player_id), _kept_to_last(state, action.drop)
        span, per = f"through week {state.last_week}", "a week"
    else:
        ahead = state.ahead.get(action.player_id)
        against = state.ahead.get(action.drop) if action.drop else None
    found = pickups.term(
        dependence=split.dependence(state.injuries.expected) if split else None,
        ahead=ahead,
        against=against if action.drop else None,
        measure="pts",
        today=datetime.now(EASTERN).date(),
        against_name=surname(dropped.name) if dropped else "",
        span=span,
        per=per,
    )
    return pickups.labelled(action, found)


def _kept_to_last(state: Week, player_id: str) -> float | None:
    """What he adds a week through `Week.last_week` (`actions.keep_value`); None for nobody, or a player unprojected."""
    player = state.projections.get(player_id) if player_id else None
    return actions.keep_value(state, player) if player is not None else None
