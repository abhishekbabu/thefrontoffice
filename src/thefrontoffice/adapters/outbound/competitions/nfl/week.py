"""One football week, gathered once and read by everything that describes it.

The week is the unit this sport is organised around: the lineup view, the
league view and the prompt all ask about the same seven days, and all three
would otherwise fetch the same projections and re-run the same lineup solve.
Gathering it once means they cannot disagree about the totals by a rounding.

`Live` sits beside it because "what has been scored" and "what is projected"
are the same question asked at two different times, and a row has to know
which of the two it is showing.
"""

import logging
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cached_property

from thefrontoffice.adapters.outbound.competitions import untouchables
from thefrontoffice.adapters.outbound.competitions.brackets import Bracket
from thefrontoffice.adapters.outbound.competitions.dates import day_month, parse_day, span, weekday_day_month
from thefrontoffice.adapters.outbound.competitions.injuries import PlayerInjuries
from thefrontoffice.adapters.outbound.competitions.news import PlayerNews
from thefrontoffice.adapters.outbound.competitions.nfl.bracket import spot
from thefrontoffice.adapters.outbound.competitions.nfl.clubs import espn_club
from thefrontoffice.adapters.outbound.competitions.nfl.evidence import Evidence
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import (
    SWAP_BY,
    LineupChange,
    LineupSlot,
    lineup_changes,
    lineup_points,
    optimal_lineup,
)
from thefrontoffice.adapters.outbound.competitions.nfl.model import (
    COMPLETE,
    Game,
    GameNow,
    LeagueRules,
    Matchup,
    NFLSource,
    PlayerInfo,
    Projection,
    Team,
    Unprojected,
    by_club,
    kicked_off,
)
from thefrontoffice.adapters.outbound.competitions.nfl.rules import bracket_round, playoff_round, ruled_out, season_end
from thefrontoffice.adapters.outbound.competitions.nfl.teammates import HurtTeammates
from thefrontoffice.adapters.outbound.platforms.espn import types as espn
from thefrontoffice.adapters.outbound.platforms.espn.client import ESPNSource
from thefrontoffice.adapters.outbound.platforms.espn.errors import ESPNAPIError
from thefrontoffice.adapters.outbound.platforms.espn.types import ScoreboardGame, Standing
from thefrontoffice.domain.errors import PlatformError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Live:
    """The week as it has actually gone, so far.

    Zero points is ambiguous on its own — a receiver who dropped everything and
    a receiver whose game is on Monday both sit at nought — so the real-world
    schedule decides which of the two a row is showing.
    """

    started: set[str]
    """Clubs whose real-world game has kicked off."""

    points: dict[str, float]
    """What each player has scored, keyed by Sleeper's player_id."""

    clock: dict[str, str] = field(default_factory=dict)
    """Where each club's game is while it is on — 'Q3 13:02', 'Halftime' — by Sleeper's abbreviation."""
    final: set[str] = field(default_factory=set)
    """Clubs whose game is over, by the live scoreboard; empty where it would not load."""
    kickoff: dict[str, datetime] = field(default_factory=dict)
    """When each club's game starts, while it has not, by Sleeper's abbreviation; empty where the scoreboard
    would not load. Thursday's players lock days before Monday's, which is what a lineup is set around."""

    def scored(self, player_id: str, team: str) -> float | None:
        """Points where that club's game has started, and nothing before it."""
        if not self.under_way or team not in self.started:
            return None
        return self.points.get(player_id)

    @property
    def under_way(self) -> bool:
        """Both halves are required. Kickoffs with no scoreboard behind them
        would render every row as nought — a whole team that blanked, rather
        than a request that failed."""
        return bool(self.started) and bool(self.points)


@dataclass(frozen=True)
class Week:
    """One week's state, gathered once and read by every view of it."""

    league: LeagueRules
    roster: Team
    week: int
    season: str
    projections: Mapping[str, Projection]
    players: Mapping[str, PlayerInfo]
    projected: Sequence[Projection]
    lineup: list[LineupSlot]
    rank: Callable[[Week, Projection], float]
    """What the best lineup weighs a player by: `worth.lineup_value`, which reads the
    week, so it is handed the week rather than held by it."""

    rosters: Sequence[Team] = ()
    """Every team in the league, yours among them, each starting the lineup it set for this week."""

    names: Mapping[str, str] = field(default_factory=dict)
    """Each manager's name, by owner id."""

    matchups: Sequence[Matchup] = ()
    """This week's head-to-heads, one entry per team. Empty wherever they would not load."""

    is_regular_season: bool = False
    """Whether the season has actually begun. In preseason every season total
    is a nought that has not been earned yet."""

    evidence: Evidence = field(default_factory=Evidence)
    """Each player's role and each defense's record, from games already played.
    Empty in week 1, and wherever the stat lines would not load."""

    news: PlayerNews = field(default_factory=PlayerNews)
    """Recent articles about each player. Empty wherever the feeds would not load."""

    injuries: PlayerInjuries = field(default_factory=PlayerInjuries)
    """Each player's row on ESPN's injury report. Empty wherever it would not load."""

    current: int = 0
    """The week being played, where this one is another opened beside it; nought where this is that week."""

    untouchable: frozenset[str] = frozenset()
    """Your players the manager marked untouchable, by id: never given away in a trade, and never named as a drop
    while the marks bind (`binding`)."""

    ahead: Mapping[str, float] = field(default_factory=dict)
    """Each player's projected points a game over the weeks left after this one, the weeks he is projected in:
    what a drop is weighed by beside his season (`worth.rest_of_season`). Empty wherever they would not load."""

    projected_weeks: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    """The weeks left after this one each player is projected in: what turns `ahead`, a rate, into what he still
    adds in the playoffs (`worth.playoff_worth`). Empty wherever they would not load."""

    game_days: Mapping[str, str] = field(default_factory=dict)
    """Each club's game this week, as its ISO date, by Sleeper's abbreviation; a club on bye is in none. Which
    of your bench can still cover a starter once he is ruled in or out (`insurance.covering`)."""

    fixtures: Mapping[str, Mapping[int, str]] = field(default_factory=dict)
    """Each club's games from this week through the regular season's last, as ISO dates by week, by Sleeper's
    abbreviation; a bye is in none. How many games a club has left to settle its seed in (`seeding`), and whether
    a starter's estimated return comes before a game (`backups`). Empty wherever the schedule would not load."""

    standings: Mapping[str, Standing] = field(default_factory=dict)
    """Each club's record and seed, by Sleeper's abbreviation and in its spelling: whether it has anything left to play for in the
    season's last weeks (`seeding`). Empty wherever they would not load."""

    upcoming: Mapping[str, Projection] = field(default_factory=dict)
    """Next week's projections, where they loaded: whom a bye next week is covered by (`actions._next_week_byes`)."""

    pregame: Mapping[int, Mapping[str, float]] = field(default_factory=dict)
    """Each player's projection for each week already played as first read before his game (`nfl/pregame.py`),
    for the weeks it was kept: what a slump prefers to Sleeper's served figure (`past`)."""

    past: Mapping[int, Mapping[str, float]] = field(default_factory=dict)
    """What Sleeper projected each player for each week already played, by week: what a slump measures his games
    against (`slump.slump`). Empty wherever they would not load."""
    bracket: Bracket | None = None
    """The league's playoff bracket, which pairs a playoff week's `matchups` (`bracket.paired`); None where it would
    not load, and in a league that has not drawn one."""
    carried: Mapping[int, float] = field(default_factory=dict)
    """What each team scored in its playoff round's earlier weeks, by roster: a two-week round is won on its
    total. Empty in a round's first week and outside the playoffs."""

    @property
    def is_past(self) -> bool:
        """A week already played, opened to look back on: its lineups are the ones that played it."""
        return self.current > 0 and self.week < self.current

    @property
    def is_future(self) -> bool:
        """A week still to come, opened to look ahead: nobody has set its lineup, so it is the best one."""
        return 0 < self.current < self.week

    @property
    def scheduled(self) -> bool:
        """Whether the league has published fixtures at all.

        Before the season opens Sleeper publishes none, and flagging every
        player for having no game turns the page amber over a date rather than
        a decision. It only means something once others do have one.
        """
        return any(p.opponent for p in self.projected)

    @property
    def playoffs(self) -> bool:
        """Whether this is one of the league's fantasy playoff weeks."""
        return bool(playoff_round(self.league, self.week))

    @property
    def binding(self) -> frozenset[str]:
        """The untouchables no drop names: every mark, but none in the playoffs of a league that keeps nobody
        (`untouchables.binding`)."""
        return untouchables.binding(self.untouchable, playoffs=self.playoffs, keeps=self.league.keeps)

    @property
    def last_week(self) -> int:
        """The last week your season still counts for: the league's final while its bracket has you in the
        championship's — or says nothing yet — and otherwise the last week of this one's round."""
        found = spot(self.league, self.bracket, self.roster.roster_id, self.week)
        if found is None or (found.standing != "out" and not found.consolation):
            return season_end(self.league)
        at = bracket_round(self.league, self.week)
        return self.week + (at[2] - at[1] if at else 0)

    def waived(self, player_id: str) -> bool:
        """Whether he is marked untouchable but the mark does not bind this week."""
        return player_id in self.untouchable and player_id not in self.binding

    def ranked(self, player: Projection) -> float:
        """What the best lineup weighs him by (`rank`)."""
        return self.rank(self, player)

    @cached_property
    def startable(self) -> list[Projection]:
        """Who the best lineup is chosen from: everyone fielded but a player in an injured-reserve or taxi slot,
        who starts nowhere without a move first."""
        return [p for p in self.projected if p.player_id not in self.roster.reserve_ids]

    @cached_property
    def best(self) -> list[LineupSlot]:
        """The legal lineup worth most, by `rank`: the one every decision measures yours against."""
        return optimal_lineup(self.league.starting_slots, self.startable, self.ranked)

    @cached_property
    def changes(self) -> list[LineupChange]:
        """The swaps that reach `best` from your lineup, each worth at least `SWAP_BY`, best first."""
        return lineup_changes(self.league.starting_slots, self.roster.starter_ids, self.startable, self.ranked, SWAP_BY)

    @property
    def current_points(self) -> float:
        """What your lineup as set projects."""
        return lineup_points(self.lineup)

    @property
    def best_points(self) -> float:
        """What `best` projects: it is chosen by worth, so it can project less than your lineup."""
        return lineup_points(self.best)

    @property
    def on_bench(self) -> float:
        return round(self.best_points - self.current_points, 2)

    @cached_property
    def starter_ids(self) -> set[str]:
        """Who your lineup starts, as the solve read it: an ineligible or unknown player fills no slot."""
        return {slot.player.player_id for slot in self.lineup if slot.player}

    @property
    def sitting(self) -> list[Projection]:
        """Everyone your lineup does not start, reserve and taxi slots included."""
        return [p for p in self.projected if p.player_id not in self.starter_ids]

    @property
    def bench(self) -> list[Projection]:
        """Who could come into the lineup: sitting, and not in an injured-reserve or taxi slot."""
        return [p for p in self.sitting if p.player_id not in self.roster.reserve_ids]

    @cached_property
    def teammates(self) -> HurtTeammates:
        """Every club's hurt or recently absent regulars, read once for everything that weighs one."""
        return HurtTeammates(self.players, self.evidence)

    @cached_property
    def owned(self) -> set[str]:
        """Every player on a roster in this league: who is not on the wire."""
        return {pid for team in self.rosters for pid in team.player_ids}

    @cached_property
    def matchup(self) -> tuple[Matchup, Matchup] | None:
        """Your side of this week's head-to-head and your opponent's; None on a bye or an unpaired week."""
        return opponent_of(self.matchups, self.roster.roster_id)

    @property
    def opponent(self) -> Team | None:
        """The team you play this week; None on a bye, an unpaired week, or matchups that would not load."""
        if self.matchup is None:
            return None
        return next((team for team in self.rosters if team.roster_id == self.matchup[1].roster_id), None)

    @property
    def score(self) -> tuple[float, float] | None:
        """Your points and your opponent's, over the playoff round so far where it runs two weeks (`carried`) and
        this week's alone anywhere else; None with no opponent."""
        if self.matchup is None:
            return None
        mine, theirs = self.matchup
        return (
            mine.points + self.carried.get(mine.roster_id, 0.0),
            theirs.points + self.carried.get(theirs.roster_id, 0.0),
        )

    @property
    def decides(self) -> bool:
        """Whether the matchup is settled when this week ends: not in a playoff round's earlier weeks."""
        at = bracket_round(self.league, self.week)
        return at is None or at[1] == at[2]

    def team_name(self, team: Team) -> str:
        return team_name(self.names, team)


def team_name(names: Mapping[str, str], team: Team) -> str:
    """Who manages a team, by name; the team's own number where the league names nobody."""
    return names.get(team.owner_id, f"Roster {team.roster_id}")


def weeks_played(week: int, is_regular_season: bool) -> list[int]:
    """The weeks finished before this one: none until the regular season is under way.

    The current week is left out even when it is part played: a player whose
    game is on Monday has a line of noughts until then.
    """
    return list(range(1, week)) if is_regular_season else []


# ── who plays whom ──────────────────────────────────────────────────────


def pairings(matchups: Iterable[Matchup]) -> list[tuple[Matchup, Matchup]]:
    """A week's head-to-heads, each as its two sides, the lower roster id first.

    A team with nobody to play — a bye, or a pairing with one side missing — is in none.
    """
    paired: dict[int, list[Matchup]] = {}
    for entry in matchups:
        if entry.matchup_id is not None:
            paired.setdefault(entry.matchup_id, []).append(entry)
    return [
        (first, second)
        for first, second in (
            sorted(sides, key=lambda side: side.roster_id) for sides in paired.values() if len(sides) == 2
        )
    ]


def opponent_of(matchups: Iterable[Matchup], roster_id: int) -> tuple[Matchup, Matchup] | None:
    """A team's side of the week and its opponent's; None where it plays nobody."""
    for first, second in pairings(matchups):
        if first.roster_id == roster_id:
            return first, second
        if second.roster_id == roster_id:
            return second, first
    return None


# ── when the week is played ─────────────────────────────────────────────


def day(iso: str) -> str:
    """One date, as a person reads it: 'Sun 13 Sep'."""
    parsed = parse_day(iso)
    return weekday_day_month(parsed) if parsed else ""


def week_dates(games: Sequence[Game]) -> str:
    """The span a fantasy week actually covers.

    An NFL week runs Thursday to Monday, so one date would be wrong for most
    of it and a range is what somebody checks against their own calendar.
    """
    days = sorted({d for d in (parse_day(g.date) for g in games) if d})
    return span(days[0], days[-1]) if days else ""


def moment(epoch_ms: int) -> str:
    """Sleeper timestamps transactions in epoch milliseconds.

    Rendered in UTC rather than the machine's zone: it is a label on a list,
    and a league spans zones anyway.
    """
    if not epoch_ms:
        return ""
    return day_month(datetime.fromtimestamp(epoch_ms / 1000, tz=UTC))


# ── projections ─────────────────────────────────────────────────────────


def zero_projection(player_id: str, meta: PlayerInfo) -> Projection:
    """A player with no projection this week: a bye, or inactive."""
    return Unprojected(
        player_id=player_id,
        name=meta.name,
        position=meta.position,
        team=meta.team,
        injury_status=meta.injury_status,
    )


def counted(projection: Projection) -> Projection:
    """A projection as this week's lineup counts it: nought for a player ruled out, whatever is still published for him.

    Sleeper keeps projecting a player it has ruled out, so a lineup solved on
    its numbers starts him, and a header totalled on them counts points
    nobody will score — beside a to-do list telling you to bench him.
    """
    if not ruled_out(projection.injury_status) or not projection.points:
        return projection
    return Unprojected(
        player_id=projection.player_id,
        name=projection.name,
        position=projection.position,
        team=projection.team,
        injury_status=projection.injury_status,
        opponent=projection.opponent,
    )


def projection_for(
    player_id: str, projections: Mapping[str, Projection], players: Mapping[str, PlayerInfo]
) -> Projection | None:
    """A player's projection, falling back to a zero-point entry.

    A rostered player with no projection is usually on a bye or inactive —
    which is exactly the case the report must see, so they are kept at zero
    rather than dropped from the projected.
    """
    if player_id in projections:
        return projections[player_id]
    meta = players.get(player_id)
    return zero_projection(player_id, meta) if meta else None


def projections_for(
    player_ids: Iterable[str], projections: Mapping[str, Projection], players: Mapping[str, PlayerInfo]
) -> list[Projection]:
    """These players' projections, in their order; one nobody has heard of is left out."""
    return [p for p in (projection_for(pid, projections, players) for pid in player_ids) if p]


QUARTER = 15 * 60
"""Seconds in an NFL quarter; four of them make regulation."""

REGULATION = 4 * QUARTER


def left_in(game: ScoreboardGame) -> float:
    """How much of an NFL game is still to play, from 1 before kickoff to 0 at the end.

    Overtime is read as what is left of its own clock against a whole game,
    which is about right: a few minutes, and it may end at any snap.
    """
    if game.state == "pre":
        return 1.0
    if game.state == "post":
        return 0.0
    if game.period > 4:
        return min(1.0, game.clock / REGULATION)
    played = (max(game.period, 1) - 1) * QUARTER + (QUARTER - game.clock)
    return max(0.0, min(1.0, 1 - played / REGULATION))


def lineup_for(state: Week, player_ids: Iterable[str], projections: Mapping[str, Projection]) -> list[LineupSlot]:
    """The best legal lineup these players make, on these projections: this week's, or one still to come.

    The one place a week's lineup is solved from a set of player ids: the
    season simulation, the weeks ahead and the trade search all ask it, for
    weeks and rosters the week itself does not hold.
    """
    return optimal_lineup(state.league.starting_slots, projections_for(player_ids, projections, state.players))


# ── the week as it is being played ──────────────────────────────────────

SCOREBOARD_STATUS = {"pre": "pre_game", "in": "in_game", "post": "complete"}
"""ESPN's game states in Sleeper's words, which is what the rest of the week reads."""


class Scoreboard:
    """The season's real games, and this week's as they are played: which have kicked off, how far, what is scored.

    Sleeper's season schedule says which games have started, but it is a
    season-long file cached for hours, and it carries no clock. ESPN's
    scoreboard is a minute old at most and says where each game is. Each is
    read once per request, and shared by everything that asks.
    """

    def __init__(self, client: NFLSource, espn: ESPNSource):
        self.client = client
        self.espn = espn
        self._schedules: dict[str, dict[int, list[Game]]] = {}
        self._boards: dict[tuple[str, int], dict[str, ScoreboardGame]] = {}
        self._games: dict[tuple[str, int], dict[int, list[Game]]] = {}

    def schedule(self, season: str) -> Mapping[int, Sequence[Game]]:
        """The season's games bucketed by week, as the season's file has them; empty if it will not load.

        Dates are enrichment: a week without them is still a week.
        """
        if season not in self._schedules:
            try:
                games = self.client.get_nfl_schedule(season)
            except PlatformError as e:
                logger.warning(f"Continuing without schedule dates: {e}")
                games = []
            by_week: dict[int, list[Game]] = {}
            for game in games:
                by_week.setdefault(game.week, []).append(game)
            self._schedules[season] = by_week
        return self._schedules[season]

    def games(self, state: Week) -> Mapping[int, Sequence[Game]]:
        """The season's games, with this week's status read off the live scoreboard where it answers."""
        key = (state.season, state.week)
        if key not in self._games:
            games = {week: list(each) for week, each in self.schedule(state.season).items()}
            board = self.board(state)
            if board and state.week in games:
                games[state.week] = [
                    GameNow.of(game, SCOREBOARD_STATUS.get(board[game.home].state, game.status))
                    if game.home in board
                    else game
                    for game in games[state.week]
                ]
            self._games[key] = games
        return self._games[key]

    def started(self, state: Week) -> set[str]:
        """Clubs whose game this week has kicked off: their players are locked in or out."""
        return {
            club for club, game in by_club(self.games(state).get(state.week, [])).items() if kicked_off(game.status)
        }

    def board(self, state: Week) -> dict[str, ScoreboardGame]:
        """This week's games as they stand, keyed by each of the two clubs in Sleeper's abbreviations."""
        return self._board(state.season, state.week)

    def over(self, season: str, week: int) -> bool:
        """Whether every game of a week has been played: nothing left in it can change a result.

        Each game is read off the live scoreboard where it answers, and off the
        season's file where it does not — which lags, so a week reads as still
        on rather than as over before it is.
        """
        games = self.schedule(season).get(week, [])
        board = self._board(season, week)
        return bool(games) and all(
            board[game.home].state == "post" if game.home in board else game.status == COMPLETE for game in games
        )

    def played(self, season: str, week: int) -> dict[str, ScoreboardGame]:
        """Each club's game of a week that has kicked off, as ESPN has it: the score, and 'Final' or 'Q3 13:02'."""
        return {club: game for club, game in self._board(season, week).items() if game.state != "pre"}

    def week_board(self, season: str, week: int) -> dict[str, ScoreboardGame]:
        """Each club's game of a week as ESPN has it, kicked off or not: its start time, and its score once it has one."""
        return self._board(season, week)

    def _board(self, season: str, week: int) -> dict[str, ScoreboardGame]:
        if (season, week) not in self._boards:
            try:
                board = self.espn.get_scoreboard(espn.NFL, season, week)
            except ESPNAPIError as e:
                # The schedule's own status is stale, not wrong about a game long finished.
                logger.warning(f"Continuing without the live scoreboard: {e}")
                board = []
            by_pair = {(game.home, game.away): game for game in board}
            self._boards[season, week] = {
                club: by_pair[pair]
                for game in self.schedule(season).get(week, [])
                if (pair := (espn_club(game.home), espn_club(game.away))) in by_pair
                for club in (game.home, game.away)
            }
        return self._boards[season, week]

    def live(self, state: Week) -> Live:
        """What has actually been scored, whose clubs have kicked off, and where their games are."""
        clock = {club: game.label for club, game in self.board(state).items() if game.state == "in" and game.label}
        points = {pid: scored for entry in state.matchups for pid, scored in entry.players_points.items()}
        final = {club for club, game in self.board(state).items() if game.state == "post"}
        started = self.started(state)
        kickoff = {
            club: game.kickoff
            for club, game in self.board(state).items()
            if game.state == "pre" and game.kickoff is not None and club not in started
        }
        return Live(started=started, points=points, clock=clock, final=final, kickoff=kickoff)
