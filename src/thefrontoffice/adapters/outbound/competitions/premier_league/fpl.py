"""Fantasy Premier League on the official game.

The only sport here whose league platform is also its stats provider: the same
payload that lists a squad carries expected goals, ownership and the game's own
next-gameweek projection, so there is no second platform to join names against.

What binds a decision is money and a transfer allowance rather than a waiver
budget or a set of lineup slots, and the highest-leverage call of the week is
the captaincy — which is why the report leads with it.

There is no trade path. FPL managers do not exchange players with each other;
the equivalent action is a transfer against the market, which the scouting
report already recommends.

How a gameweek is gathered lives in `week.py`, how a player reads in
`views.py`, what he is worth in `worth.py`, what to do about it in
`actions.py`, the season and the table in `league.py`, the model's text in
`prompt.py` and the rules of the game in `rules.py`; the gameweeks ahead in
`outlook.py`, the moves planned over them in `planner.py`, a head-to-head tie as the simulation reads it in `forecast.py`,
and a player's news in `news.py`. This is the port.
"""

import logging
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime

from thefrontoffice.adapters.outbound.competitions import budget, freshness, paging, scored
from thefrontoffice.adapters.outbound.competitions.accuracy import ProjectionLog
from thefrontoffice.adapters.outbound.competitions.names import normalize_name
from thefrontoffice.adapters.outbound.competitions.premier_league import (
    actions,
    drawer,
    forecast,
    grid,
    league,
    outlook,
    planner,
    pregame,
    prompt,
    results,
    teammates,
    trends,
    views,
    worth,
)
from thefrontoffice.adapters.outbound.competitions.premier_league import week as fpl_week
from thefrontoffice.adapters.outbound.competitions.premier_league.actions import Plan
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import (
    TRANSFER_HIT,
    Lineup,
    Roster,
    best_lineup,
    chip_in_play,
    chips_left,
    fixtures_by_club,
    plays,
    purchase_prices,
    selling_price,
)
from thefrontoffice.adapters.outbound.competitions.seeds import seed
from thefrontoffice.adapters.outbound.platforms.fpl.client import FPLSource
from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLAPIError
from thefrontoffice.adapters.outbound.platforms.fpl.types import Chip, ChipPlay, MiniLeague, Player, as_millions
from thefrontoffice.domain.errors import LeagueNotFoundError, PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import (
    CompetitionContext,
    Freshness,
    LeagueSchedule,
    MatchupInput,
    MoveBudget,
    MoveLog,
    Outlook,
    PlanInputs,
    PlayedMatchup,
    PlayerCard,
    PlayerDetail,
    PlayerPage,
    PlayerQuery,
    PlayerRef,
    ProjectedGame,
    RosterMove,
    ScheduleGrid,
    SeasonResults,
    Slate,
    Stat,
    Summary,
    TeamRef,
    UsageTrends,
)
from thefrontoffice.domain.ports import LeagueRef, UntouchableSource

logger = logging.getLogger(__name__)

# Where the moves are actually made.
LEAGUE_URL = "https://fantasy.premierleague.com/leagues/{league_id}/standings/{kind}"
ENTRY_URL = "https://fantasy.premierleague.com/entry/{entry_id}/event/{gameweek}"


class FPLProvider:
    """CompetitionProvider for the official Fantasy Premier League game.

    Named for neither a separate platform nor a separate sport because there is
    only one of each: the game is both.
    """

    def __init__(self, entry_id: int, *, client: FPLSource, untouchable: UntouchableSource, pregame: ProjectionLog):
        """Every collaborator from bootstrap, which is the one place a real client is built.

        The entry id is required: whether one is set, and what to set when it
        is not, is the registry entry's to say before this is ever built.
        `pregame` is the app's own record of each gameweek's xP as it stood at
        the deadline, which FPL does not serve back (`pregame.py`).
        """
        self.entry_id = entry_id
        self.client = client
        self.untouchable = untouchable
        self.pregame = pregame

    # ── leagues ─────────────────────────────────────────────────────

    def list_leagues(self) -> list[LeagueRef]:
        """The manager's invitational mini-leagues.

        The game's own leagues — Overall, your country, one per gameweek — are
        filtered out. Everyone is in them, nobody competes in them, and a report
        per gameweek league would mean 38 identical reports.

        Falls back to the overall standing when the manager has joined no
        private league, so a brand-new account still has something to scout.
        """
        entry = self.client.get_entry(self.entry_id)
        private = [lg for lg in entry.leagues if lg.is_private]
        if not private:
            return [
                LeagueRef(
                    league_id=str(entry.entry_id),
                    name=entry.name,
                    detail=f"overall rank {entry.overall_rank:,} · {entry.overall_points} pts",
                    url=self._entry_url(entry.entry_id),
                )
            ]
        return [
            LeagueRef(
                league_id=str(lg.id),
                name=lg.name,
                detail=f"{league.standing(lg)} · {entry.name}",
                url=self._league_url(lg),
            )
            for lg in private
        ]

    def _entry_url(self, entry_id: int) -> str:
        """A manager's points page on FPL's own site, at the latest gameweek with picks to show."""
        current = self.client.current_gameweek()
        return ENTRY_URL.format(entry_id=entry_id, gameweek=current.id if current else 1)

    @staticmethod
    def _league_url(league: MiniLeague) -> str:
        """The mini-league on FPL's own site.

        The two formats are different pages, so the suffix is not cosmetic —
        a head-to-head league opened as a classic one shows a table it does
        not play by.
        """
        return LEAGUE_URL.format(league_id=league.id, kind="h" if league.is_h2h else "c")

    def freshness(self, league_id: str) -> Freshness:
        """Current: every page asks the platform, keeping a copy only as long as it holds."""
        return freshness.live()

    def scored_since(self, league_id: str, player_ids: Sequence[str], week: int) -> dict[str, Stat]:
        """Each player's FPL points in every gameweek from `week` on that he played in, the one under way included."""
        gameweeks = self.client.get_gameweeks()
        done = [gw.id for gw in gameweeks if gw.finished and gw.id >= week]
        results = self.client.get_results(done) if done else {}
        under_way = next((gw for gw in gameweeks if gw.is_current and not gw.finished and gw.id >= week), None)
        if under_way is not None:
            results = {**results, under_way.id: self.client.get_live(under_way.id)}
        played = {
            pid: [
                (gw, stat.points) for gw, stats in results.items() if (stat := stats.get(int(pid))) and stat.has_played
            ]
            for pid in player_ids
            if pid.isdigit()
        }
        return scored.since(played, week, "gameweek")

    def season_results(self, league_id: str) -> SeasonResults:
        """Every gameweek finished, each manager's points in it, and your eleven against the best one
        (`results.season_results`); nothing for the overall standing, which is no league to compare within.

        Raises:
            PlatformError: the table or a manager's gameweeks would not load.
        """
        mini_league = self._find_league(league_id, self.entry_id)
        if mini_league is None:
            return SeasonResults(mine=str(self.entry_id), names={}, weeks=())
        return results.season_results(self.client, self.entry_id, mini_league)

    def refresh(self, league_id: str) -> int:
        """Drop what is cached of the league, its managers and the gameweek being played."""
        if not league_id.isdigit():
            raise LeagueNotFoundError(f"FPL league {league_id!r} is not one of yours")
        return self.client.forget_league(int(league_id))

    def _find_league(self, league_id: str, entry_id: int) -> MiniLeague | None:
        return league.league_of(self.client.get_entry(entry_id), league_id)

    # ── squads and players ──────────────────────────────────────────

    def _roster(self, entry_id: int) -> Roster:
        """A manager's fifteen as last picked: the latest gameweek with published picks."""
        return fpl_week.squad_of(self.client, entry_id, fpl_week.picked(self.client).id)

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        """One player, grouped the way a manager actually weighs them (`drawer.detail`)."""
        catalog = self.client.get_players()
        player = catalog.get(int(player_id)) if player_id.isdigit() else None
        if player is None:
            raise PlayerNotFoundError([player_id])
        self._keep_xp(catalog.values())
        return drawer.detail(
            self.client, player, self.pregame, teammates.read(self.client, [player]).dependences(player)
        )

    def projected_games(self, league_id: str) -> tuple[str, list[ProjectedGame]]:
        """Your squad's finished gameweeks beside the xP kept for each (`pregame.weekly`), from the match logs the
        roster's teammate splits already read: the same batch, so nothing more is asked of FPL a player."""
        players = [player for _, player in self._roster(self.entry_id).picked]
        gameweeks = self.client.get_gameweeks()
        over = [g.id for g in gameweeks if g.finished]
        if not over or not players:
            return pregame.SOURCE, []
        logs = self.client.get_player_summaries([p.id for p in players], through=max(over)).values
        return pregame.SOURCE, [
            ProjectedGame(
                player_id=str(p.id),
                player=p.name,
                position=p.position,
                week=week,
                projected=projected,
                scored=scored,
            )
            for p in players
            if (log := logs.get(p.id)) is not None
            for week, scored, projected in pregame.weekly(self.pregame, gameweeks, p.id, log.games)
        ]

    def search_players(self, league_id: str, text: str, limit: int = 10) -> list[PlayerRef]:
        """Anyone in the game whose name holds `text`, the most worth first (`worth.py`), then the most owned.

        The whole catalog is already in hand — every player rides on the one
        bootstrap payload — so finding one costs no request. FPL has no owner to
        name: any number of managers can hold the same player.
        """
        wanted = normalize_name(text)
        if len(wanted) < 2:
            return []
        found = [
            p
            for p in self.client.get_players().values()
            if wanted in normalize_name(p.full_name) or wanted in normalize_name(p.name)
        ]
        value = self._value()
        found.sort(key=lambda p: (-value(p), -p.selected_by, -p.total_points))
        return [
            PlayerRef(
                player_id=str(p.id),
                name=p.full_name or p.name,
                detail=f"{p.position} · {p.team} · {as_millions(p.cost)}",
            )
            for p in found[:limit]
        ]

    def _value(self) -> worth.Valuation:
        """Every player's worth for the gameweek still open; each one's xP kept as it reads now (`_keep_xp`)."""
        self._keep_xp(self.client.get_players().values())
        return worth.gather(self.client, self.client.upcoming_gameweek())

    def _keep_xp(self, players: Iterable[Player]) -> None:
        """Keep each player's xP for the gameweek whose deadline is next (`pregame.record`): every read before
        the deadline is the last one so far, and FPL serves none back once it passes."""
        pregame.record(self.pregame, self.client.get_gameweeks(), players, datetime.now(UTC))

    def roster(self, league_id: str) -> list[PlayerCard]:
        """The squad in full, with the season numbers a week view leaves out, and whose absence each one's points
        hang on (`teammates.py`)."""
        squad = self._roster(self.entry_id)
        roles = teammates.read(self.client, [player for _, player in squad.picked])
        return views.squad_cards(squad, self._value(), roles.dependences)

    def usage_trends(self, league_id: str) -> UsageTrends:
        """Minutes a match and xGI per 90 over the last four gameweeks beside the season: your squad's, and the
        biggest rising roles in the market (`trends.board`).

        Raises:
            FPLAPIError: a finished gameweek's results would not load.
        """
        squad = self._roster(self.entry_id)
        return trends.board(self.client, {player.id for _, player in squad.picked})

    def teams(self, league_id: str) -> list[TeamRef]:
        """Everyone in the mini-league, yours first.

        The table is the membership list — FPL has no separate one. The
        overall standing a manager with no private league is offered is not a
        league with a table, so it has no teams to browse.
        """
        entry_id = self.entry_id
        mini_league = self._find_league(league_id, entry_id)
        if mini_league is None:
            return []
        refs = [
            TeamRef(
                team_id=str(row.entry),
                name=row.entry_name,
                detail=row.manager,
                url=self._entry_url(row.entry),
                is_mine=row.entry == entry_id,
            )
            for row in self.client.get_standings(mini_league.id, mini_league.is_h2h)
        ]
        return sorted(refs, key=lambda ref: (not ref.is_mine, ref.name.lower()))

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        """Another manager's squad, in the same columns as your own."""
        if not team_id.isdigit():
            raise TeamNotFoundError(team_id=team_id)
        return views.squad_cards(self._roster(int(team_id)), self._value())

    def roster_move(self) -> RosterMove:
        """A transfer: FPL has no pool nobody holds, only a market every manager buys from."""
        return "transfer"

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        """The transfer market: everyone you do not already own who can play.

        FPL has no waiver wire — every player is buyable at a price — so the
        question is not who is free but who is worth the money. Ranked on each
        player's worth for the gameweek to come (`worth.py`), the figure the
        eleven and every transfer are weighed on.
        """
        paging.view(query, ())  # no other lists: one asked for is refused, not ignored
        squad = self.client.get_squad(self.entry_id, fpl_week.picked(self.client).id)
        owned = {pick.element for pick in squad.picks}
        value = self._value()
        market = [p for p in _market(self.client.get_players().values(), value) if p.id not in owned]
        # Each club's matches in the gameweek decided, blank or double; none where no fixture is published.
        fixtures = value.weeks.get(self.client.upcoming_gameweek().id, [])
        counts = (
            {club: len(found) for club, found in fixtures_by_club(fixtures, {p.team for p in market}).items()}
            if fixtures
            else None
        )
        return paging.page([views.market_card(p, value, counts) for p in market], query)

    # ── gameweeks ───────────────────────────────────────────────────

    def summary(self, league_id: str) -> Summary:
        """The gameweek in focus: both squads, the fixtures, and what to do before the next deadline (`week.summary`)."""
        plan, best = self._plan(league_id)
        return fpl_week.summary(
            self.client,
            self.entry_id,
            league_id,
            value=plan.value,
            best=best,
            free=plan.allowance,
            actions=actions.build(plan, best),
        )

    def move_budget(self, league_id: str) -> list[MoveBudget]:
        """The free transfers banked for the next deadline and the points each one past them costs — unlimited and
        free while a Wildcard or Free Hit is played on it — then the chips still to play."""
        week = self.client.upcoming_gameweek().id
        issued, played = self._chips()
        active = chip_in_play(played, week)
        free = fpl_week.allowance(self.client, self.entry_id, week)
        return [
            budget.transfers(free, TRANSFER_HIT, chip=active.label if active else None),
            *budget.chips([chip.label for chip in chips_left(issued, played, week)]),
        ]

    def plan_inputs(self, league_id: str) -> PlanInputs:
        """The gameweeks of the horizon, the to-do list's transfers with what each adds in every one of them, the free
        transfers and the chips left, for the planner (`planner.py`); no gameweeks once the season is over."""
        plan, _ = self._plan(league_id)
        over = all(g.finished for g in self.client.get_gameweeks())
        return planner.inputs(plan, self.move_budget(league_id), over=over)

    def _plan(self, league_id: str) -> tuple[Plan, Lineup]:
        """What the gameweek still open is decided on, and the best eleven for it, never selling an untouchable.

        The squad is the one last fielded; the worth, fixtures and allowance are
        for the gameweek whose deadline is next, which is the one advice can change.
        """
        upcoming = self.client.upcoming_gameweek()
        mine = self._roster(self.entry_id)
        value = worth.gather(self.client, upcoming)
        issued, played = self._chips()
        plan = Plan(
            roster=mine,
            value=value,
            upcoming=upcoming,
            # Keyed to the next deadline, because that is the one an allowance can still be spent against.
            allowance=fpl_week.allowance(self.client, self.entry_id, upcoming.id),
            selling=self._selling_prices(mine),
            market=_market(self.client.get_players().values(), value),
            chips=issued,
            played=played,
            untouchable=self.untouchable.of(league_id),
        )
        return plan, best_lineup(mine.players, value)

    def _chips(self) -> tuple[list[Chip], list[ChipPlay]]:
        """The chips issued and the ones spent; none of either where they will not load, which leaves no chip to-do,
        no chip in the moves left and none in play."""
        try:
            return self.client.get_chips(), self.client.get_chips_played(self.entry_id)
        except FPLAPIError as e:
            logger.warning(f"Continuing without the chips: {e}")
            return [], []

    def week_of(self, league_id: str, week: int) -> Summary:
        """Any other gameweek, played or to come (`week.browsed`).

        Raises:
            NotFoundError: the season has no such gameweek.
        """
        return fpl_week.browsed(self.client, self.entry_id, league_id, week, self._value())

    def games_of(self, league_id: str, week: int) -> Slate:
        """The real matches of any gameweek, each with its score once it has kicked off, its blanks,
        and the players each side has in it.

        Raises:
            NotFoundError: the season has no such gameweek.
        """
        fpl_week.numbered(self.client, week)
        mine, theirs = self._match_rosters(league_id, week)
        games = league.matches(self.client, week, mine=mine, theirs=theirs)
        return Slate(games=games, byes=league.blanks(self.client, games), lineup=league.lineup(self.client, week, mine))

    def schedule_grid(self, league_id: str, week: int | None = None) -> ScheduleGrid:
        """The fixture ticker: every club's next gameweeks from `week` (the one in focus without one), each match at
        FPL's difficulty for the side playing it, with blanks, doubles, the difficulty summed, and your squad's clubs.

        Raises:
            NotFoundError: the season has no such gameweek.
            FPLAPIError: the fixtures would not load.
        """
        first = fpl_week.numbered(self.client, week).id if week is not None else fpl_week.focus(self.client).id
        gameweeks = [g for g in self.client.get_gameweeks() if g.id >= first][: grid.AHEAD]
        mine, theirs = self._match_rosters(league_id, first)
        squads = (mine.players if mine else [], theirs.players if theirs else [])
        return grid.ticker(gameweeks, self.client.get_season_fixtures(), self.client.get_clubs(), squads)

    def _match_rosters(self, league_id: str, week: int) -> tuple[Roster | None, Roster | None]:
        """Your squad and your opponent's for a gameweek's matches; None for either that will not load.

        Enrichment, not a dependency: before the season there are no picks at
        all, and the matches stand without names in them.
        """
        current = self.client.current_gameweek()
        if current is None:
            return None, None
        squad_week = min(week, current.id)
        try:
            mine = fpl_week.squad_of(self.client, self.entry_id, squad_week)
        except FPLAPIError as e:
            logger.warning(f"Continuing without your players in the matches: {e}")
            return None, None
        tie = fpl_week.tie(self.client, league_id, self.entry_id, week)
        return mine, fpl_week.tie_roster(self.client, tie, squad_week)

    def schedule(self, league_id: str) -> LeagueSchedule:
        """The season, the table, the league's transfers, and the real matches behind the gameweek."""
        entry_id = self.entry_id
        # Marked on the gameweek in focus, so the season table and the week view
        # agree about which row is "now".
        playing = fpl_week.focus(self.client)
        mine, theirs = self._match_rosters(league_id, playing.id)
        schedule = league.build(
            self.client, self._find_league(league_id, entry_id), entry_id, playing.id, mine=mine, theirs=theirs
        )
        # The season's figures head the league view, which is the question they answer.
        headline = prompt.season_headline(self.client.get_entry(entry_id), league_id)
        return schedule.model_copy(update={"headline": headline})

    def move_log(self, league_id: str) -> MoveLog:
        """Every member's transfers this season, Wildcards and Free Hits left out; none in a league with no table."""
        found = self._find_league(league_id, self.entry_id)
        playing = fpl_week.focus(self.client).id
        if found is None:
            return MoveLog(weeks=max(1, playing))
        return league.season_moves(self.client, found, self.entry_id, playing)

    def weeks_ahead(self, league_id: str, team_id: str = "") -> Outlook:
        """A squad's next gameweeks as fixtures (`outlook`), yours where `team_id` is empty.

        From the gameweek still open to the next deadline; none once the season has run out.

        Raises:
            TeamNotFoundError: `team_id` is no FPL entry.
        """
        if team_id and not team_id.isdigit():
            raise TeamNotFoundError(team_id=team_id)
        squad = self._roster(int(team_id) if team_id else self.entry_id)
        gameweeks = self.client.get_gameweeks()
        upcoming = self.client.upcoming_gameweek()
        last = max((g.id for g in gameweeks), default=upcoming.id)
        # The last gameweek stays "upcoming" once the season is over: nothing is ahead then.
        weeks = [] if all(g.finished for g in gameweeks) else outlook.weeks_from(upcoming.id, last)
        return outlook.outlook(squad, self.client.get_season_fixtures(), weeks)

    # ── the tie, simulated ──────────────────────────────────────────

    def matchup_input(self, league_id: str, candidates: Sequence[str] = ()) -> MatchupInput | None:
        """The gameweek in focus's head-to-head tie, ready to simulate (`forecast`).

        None in a classic league, which has no tie to win, in a gameweek without
        one, and for `candidates`: the market is not priced, since a transfer
        is weighed over the weeks ahead rather than one tie.
        """
        if candidates:
            return None
        mini_league = self._find_league(league_id, self.entry_id)
        if mini_league is None or not mini_league.is_h2h:
            return None
        gameweek = fpl_week.focus(self.client)
        found = fpl_week.tie(self.client, league_id, self.entry_id, gameweek.id)
        if found is None:
            return None
        latest = fpl_week.picked(self.client).id
        squad_week = min(gameweek.id, latest)
        mine = fpl_week.squad_of(self.client, self.entry_id, squad_week)
        theirs = fpl_week.squad_of(self.client, found.opponent_entry, squad_week)
        to_come = gameweek.id > latest
        logs = self.client.get_player_summaries(forecast.everyone(mine, theirs))
        week = forecast.Gameweek(
            fixtures=fixtures_by_club(
                self.client.get_fixtures(gameweek.id), (p.team for p in (*mine.players, *theirs.players))
            ),
            games={pid: summary.games for pid, summary in logs.values.items()},
            live={} if to_come else fpl_week.live_points(self.client, gameweek.id),
            recent_from=forecast.recent_from(gameweek.id),
            to_come=to_come,
            expected=_per_match(worth.gather(self.client, gameweek), (*mine.players, *theirs.players))
            if to_come
            else {},
        )
        return forecast.matchup(mine, theirs, week, seed(league_id, self.entry_id, gameweek.id))

    def played_weeks(self, league_id: str) -> list[int]:
        """Every gameweek over but the first, which has no matches before it to draw a player from; none outside a
        head-to-head league, which has no tie to replay."""
        mini_league = self._find_league(league_id, self.entry_id)
        current = self.client.current_gameweek()
        if mini_league is None or not mini_league.is_h2h or current is None:
            return []
        last = current.id if fpl_week.over(self.client, current) else current.id - 1
        return list(range(2, last + 1))

    def played_matchups(
        self, league_id: str, week: int, settings: Mapping[str, float] | None = None
    ) -> list[PlayedMatchup]:
        """Your tie in `week`, rebuilt as it stood at its deadline (`forecast.played`), with how it ended; none where
        you had no tie. Yours alone: the rest of the league's would read every manager's squad and every player's
        log. `settings` is not read: football's ranges are not tuned on a league's gameweeks.

        Raises:
            FPLAPIError: a squad or the gameweek's fixtures would not load.
        """
        found = fpl_week.tie(self.client, league_id, self.entry_id, week)
        if found is None:
            return []
        mine = fpl_week.squad_of(self.client, self.entry_id, week)
        theirs = fpl_week.squad_of(self.client, found.opponent_entry, week)
        logs = self.client.get_player_summaries(forecast.everyone(mine, theirs), through=week)
        matchup = forecast.played(
            mine,
            theirs,
            self.client.get_fixtures(week),
            {pid: summary.games for pid, summary in logs.values.items()},
            week,
            seed(league_id, self.entry_id, week),
        )
        return [
            PlayedMatchup(week=week, matchup=matchup, mine=found.my_points, theirs=found.opponent_points, yours=True)
        ]

    # ── context ─────────────────────────────────────────────────────

    def build_context(self, league_id: str) -> CompetitionContext:
        """Gather the gameweek and its to-do list, then render them as the text a model reads (`_plan`)."""
        plan, best = self._plan(league_id)
        mine, upcoming = plan.roster, plan.upcoming
        return prompt.build(
            league_id=league_id,
            entry=self.client.get_entry(self.entry_id),
            upcoming=upcoming,
            roster=mine,
            market=list(plan.market),
            value=plan.value,
            best=best,
            allowance=plan.allowance,
            fixtures=fixtures_by_club(plan.value.weeks.get(upcoming.id, []), (p.team for p in mine.players)),
            selling=dict(plan.selling),
            tasks=actions.build(plan, best),
            untouchable=plan.untouchable,
        )

    def _selling_prices(self, mine: Roster) -> dict[int, int]:
        """What the game would pay for each of the squad, by element id: half of any rise since purchase is kept back.

        Degrades to current prices — the optimistic case — where the transfer
        history will not load, rather than failing the report over it.
        """
        try:
            transfers = self.client.get_transfers(self.entry_id)
            chips = self.client.get_chips_played(self.entry_id)
        except FPLAPIError as e:
            logger.warning(f"Pricing sales at current prices: {e}")
            return {}
        bought = purchase_prices(mine.players, transfers, chips)
        return {p.id: selling_price(bought[p.id], p.cost) for p in mine.players}


def _market(catalog: Iterable[Player], value: worth.Valuation) -> list[Player]:
    """Everybody who can play, best worth first: the transfer market as every view of it ranks it."""
    return sorted((p for p in catalog if plays(p)), key=lambda p: (-value(p), -p.form, p.name))


def _per_match(value: worth.Valuation, players: Iterable[Player]) -> dict[int, float]:
    """Each player's worth a match he plays, by element id, where he has one."""
    return {p.id: found for p in players if (w := value.of(p)) is not None and (found := w.per_match) is not None}
