"""Every request the app makes of Yahoo, and how long its answer holds.

Built in one place so that everything naming a Yahoo response names it alike:
the reader asks for it, the browser capture plans and stores it, the session
reader fetches it, and all of them key the cache by its path — the path Yahoo
serves it at, below `/fantasy/v2/`, on the API host and on the host Yahoo's own
pages read.
"""

import logging
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from thefrontoffice.adapters.outbound.platforms.yahoo.types import Average, PlayerStat, PlayerStatus, Timeframe
from thefrontoffice.domain.errors import FrontOfficeError

logger = logging.getLogger(__name__)

# Each read has two ages. Its TTL is how often it is asked again, from how fast
# the answer moves. Its trust window (`*_TRUST`) is how old a copy can be before
# it could change a decision, which is what the freshness bar counts as stale: a
# browser sync refetches nothing between syncs, so a TTL would flag nearly
# everything within the hour. None trusts a copy for good.
#
# Waiver leaders move as the league claims players, and so does whom a name
# search finds on waivers.
LEADERS_TTL = timedelta(minutes=30)
"""Also how long a waiver clear date on the first page holds: a claim, or a drop putting a player on waivers,
shows within it."""
LEADERS_TRUST: timedelta | None = timedelta(hours=3)
"""A claim worth making is rarely gone within three hours, and the wire's order shifts only by a game night."""
DEEP_TTL = timedelta(hours=6)
"""The wire past its first page: who sits 200th by season rank moves slowly, and is rarely the one claimed."""
DEEP_TRUST: timedelta | None = LEADERS_TRUST
"""The wire as a whole: trusted as long as its first page."""
SEARCH_TTL = LEADERS_TTL
"""A search carries each player's ownership, which moves with every claim and drop as the wire's does."""
SEARCH_TRUST: timedelta | None = LEADERS_TRUST
"""Whose a player is moves as the wire does."""
TEAMS_TTL = timedelta(hours=1)
"""Short for what it is, because the team list carries each team's adds used this week."""
TEAMS_TRUST: timedelta | None = timedelta(hours=6)
"""Adds used move a few times a week; six hours misses at most a day's worth of them."""
STANDINGS_TTL = timedelta(hours=1)
STANDINGS_TRUST: timedelta | None = timedelta(hours=6)
"""The table moves once a week closes, and records only then."""
ROSTER_TTL = timedelta(hours=1)
ROSTER_TRUST: timedelta | None = timedelta(hours=6)
"""Rosters change by the league's moves, a handful a day: six hours old, a trade target or a drop is still there."""
LEAGUES_TTL = timedelta(hours=1)
"""The league list carries the week being played, which has to turn over with the week."""
LEAGUES_TRUST: timedelta | None = timedelta(hours=6)
"""The week it carries turns over once a week; six hours late at most a morning's worth of it."""
# A league's scoring is set before the season and almost never changes during it.
SETTINGS_TTL = timedelta(days=1)
SETTINGS_TRUST: timedelta | None = None
SCOREBOARD_TTL = timedelta(minutes=2)
"""The week being played while games are on: it drives the "which categories
are close" analysis and goes stale within a game night."""
SCOREBOARD_TRUST: timedelta | None = timedelta(minutes=30)
"""While games are on: half an hour moves a close category, not the week's whole shape."""
QUIET_SCOREBOARD_TTL = timedelta(minutes=30)
"""The week being played when no game can be on: nothing in it moves but a stat correction."""
QUIET_SCOREBOARD_TRUST: timedelta | None = timedelta(hours=6)
"""With no game on, nothing moves it; a copy older than six hours may be from before the last game night ended."""
SETTLING_TTL = timedelta(hours=6)
"""Last week's, while the stat corrections Yahoo applies after a week closes still land."""
SETTLING_TRUST: timedelta | None = None
"""A week played: a correction changes no decision still to be made."""
AHEAD_TTL = timedelta(days=7)
"""A week to come: only who plays whom, which is set until the playoff bracket is drawn."""
AHEAD_TRUST: timedelta | None = None
FINAL_TTL = timedelta(days=365)
"""A week closed and settled: it will never change, so it is never asked for again this season."""
FINAL_TRUST: timedelta | None = None
AVERAGES_TTL = timedelta(hours=3)
"""A player's averages move once a game night, and only for those who played in it."""
AVERAGES_TRUST: timedelta | None = timedelta(hours=24)
"""A day's games move a month's average by a fraction; a day old, it still ranks players the same."""
ASKED_TRUST: timedelta | None = AVERAGES_TRUST
"""A read a page asked for that no sync has carried, known only by its path: trusted as long as the longest
window that ever runs out, since what kind of read it is is not known."""
TRANSACTIONS_TTL = timedelta(hours=1)
"""The league's moves: one request carries the season's, read only when a player's history is opened."""
TRANSACTIONS_TRUST: timedelta | None = timedelta(hours=6)
"""As rosters: the moves that make them."""
PENDING_TTL = timedelta(minutes=5)
"""Your claims and offers still waiting: they move only when somebody acts, and a refresh drops them at once."""
PENDING_TRUST: timedelta | None = TRANSACTIONS_TRUST
"""Claims process once a day, and an offer waits days for an answer."""
PLAYED_TTL = timedelta(days=7)
"""A week once played stands, bar the stat corrections Yahoo makes in the days after it."""
PLAYED_TRUST: timedelta | None = None
DAY_AHEAD_TTL = timedelta(minutes=10)
"""A day to come: only who is slotted where, which the manager can change at any moment."""
DAY_AHEAD_TRUST: timedelta | None = ROSTER_TRUST
"""Who is slotted where, as a roster says it."""
DAY_STANDS = time(6)
"""When a day's lines stand, the morning after it on the league's own clock: every game final, the night's
corrections in. A copy read before then is never served for it once it has passed."""

API = "https://fantasysports.yahooapis.com/fantasy/v2/"
"""Yahoo's Fantasy API, which the SDK asks with an OAuth token."""

FRONTEND = "https://pub-api-ro.fantasysports.yahoo.com/fantasy/v2/"
"""The read-only host Yahoo's own pages fetch from: it answers their session cookie, and nothing writes through it."""

PAGE = 25
"""The most players Yahoo's API lists in one response; a deeper list is read a page at a time."""

LEAGUES_PREFIX = "users;use_login=1/games;"
"""Where every league list is kept, whichever game and season: `leagues`."""

PROFILE = "users;use_login=1/profile"
"""Who is signed in: 401 without a session, so a capture checks it before anything else."""


@dataclass(frozen=True)
class YahooRead:
    """One Yahoo response the app reads, and how long it holds."""

    query: str
    """What the SDK is asked for, below the league where `league` names one."""

    ttl: timedelta
    league: str = ""
    """The league it is scoped to, or empty for a request naming its own subject."""

    trust: timedelta | None = None
    """How old a copy can be before it could change a decision, and the freshness bar calls it stale; None never.
    Not when it is asked again, which is `ttl`."""

    keep_on_failure: bool = False
    """Serve the stored copy, however old, when a refresh fails: stale beats nothing for a score."""

    player_keys: tuple[str, ...] = ()
    """The players a lookup by key asks for; empty for any other read."""

    search: str = ""
    """The name a search asks for; empty for any other read."""

    standing: bool = False
    """Whether it asks only where players stand — status, injury, whose roster — which every roster and page of
    players also says, so a browser sync answers it from whichever said so last: nothing of it is a line."""

    settled: bool = False
    """Whether `ttl` reaches back only to when the answer stood (`DAY_STANDS`): no older copy is served, even
    while a fresh one is fetched, since it was read while the answer was still moving."""

    @property
    def servable(self) -> timedelta:
        """How old a copy may be and still be served while a fresh one is fetched behind it: twice its TTL.

        Bounded by the TTL itself, so a page is never more than one refresh
        behind: a two-minute score is at most four minutes old, a roster two hours.
        A `settled` read serves nothing past its TTL.
        """
        return self.ttl if self.settled else self.ttl * 2

    @property
    def path(self) -> str:
        """Where Yahoo serves it, and the key it is kept under."""
        return served_at(self.query, self.league)

    @property
    def what(self) -> str:
        """What it is, in a word or two, for saying which of a league's reads are stale."""
        query = self.query
        if query.startswith(LEAGUES_PREFIX):
            return "leagues"
        if query.startswith("team/"):
            roster = query.split("/", 2)[2]
            if roster.startswith("roster;week="):
                return "past lineups"
            if roster.startswith("roster;date="):
                return "daily lineups"
            return "averages" if "/stats" in roster else "rosters"
        head = query.split("/", 1)[0].split(";", 1)[0]
        if head == "transactions":
            return "pending moves" if ";" in query else "moves"
        if head == "players" and self.player_keys and "/stats" in query:
            return "averages"
        if head == "players" and "out=ranks" in query:
            return "ranks"
        return head

    @property
    def lookup(self) -> bool:
        """Whether it asks for players by key or by name, which no plan can know in advance."""
        return bool(self.player_keys or self.search)


def served_at(query: str, league: str = "") -> str:
    """Where Yahoo serves `query`: below `league/<key>/` where it names a league, as the SDK asks for it."""
    return f"league/{league}/{query}" if league else query


def leagues(game_code: str, season: int) -> YahooRead:
    """Every league the login plays in for one game and season.

    Filtered by game code and season rather than by game key, which the SDK
    resolves against a hardcoded table that stops at its last release.
    """
    return YahooRead(
        f"{LEAGUES_PREFIX}game_codes={game_code};seasons={season}/leagues", LEAGUES_TTL, trust=LEAGUES_TRUST
    )


_WEEK = re.compile(r"^scoreboard;week=(\d+)$")
_DAY = re.compile(r"/roster;date=(\d{4}-\d{2}-\d{2})/")


def moves(path: str, league_key: str, current_week: int | None, now: datetime | None = None) -> bool:
    """Whether the read kept at `path` is one a move in `league_key`, or a new week, can change.

    What a refresh drops: the league list, which carries the week being
    played; every read below the league and its teams — rosters, the wire,
    the table, the moves — but for its settings, fixed before the season, a
    roster as a week already played ended, a roster as a day that has stood
    (`DAY_STANDS`, on the league's clock `now`) was slotted, and a scoreboard
    settled before last week. Another league's reads, and the session's own record, stay.
    """
    if path.startswith(LEAGUES_PREFIX):
        return True
    if path.startswith(f"team/{league_key}.t."):
        return ";week=" not in path and not _stood(path, now)
    below = f"league/{league_key}/"
    if not path.startswith(below):
        return False
    query = path.removeprefix(below)
    if query == "settings":
        return False
    week = _WEEK.match(query)
    return week is None or current_week is None or int(week.group(1)) >= current_week - 1


def _stood(path: str, now: datetime | None) -> bool:
    """Whether `path` is a team's roster on a day that has stood by `now`: nothing moves it again."""
    found = _DAY.search(path)
    if found is None or now is None:
        return False
    stands = datetime.combine(date.fromisoformat(found.group(1)) + timedelta(days=1), DAY_STANDS, tzinfo=now.tzinfo)
    return now >= stands


def settings(league_key: str) -> YahooRead:
    return YahooRead("settings", SETTINGS_TTL, league=league_key, trust=SETTINGS_TRUST)


def teams(league_key: str) -> YahooRead:
    return YahooRead("teams", TEAMS_TTL, league=league_key, trust=TEAMS_TRUST)


def standings(league_key: str) -> YahooRead:
    """The table: the teams list carries none, so a reader built from it ranks nobody."""
    return YahooRead("standings", STANDINGS_TTL, league=league_key, trust=STANDINGS_TRUST)


def transactions(league_key: str) -> YahooRead:
    """Every move the league has made this season, newest first: adds, drops and trades, in one response."""
    return YahooRead("transactions", TRANSACTIONS_TTL, league=league_key, trust=TRANSACTIONS_TRUST)


PENDING = ("waiver", "pending_trade")
"""The kinds of a team's moves Yahoo holds back until they go through: waiver claims, and trades on offer."""


def pending(league_key: str, team_key: str) -> list[YahooRead]:
    """A team's waiver claims waiting to process and its trades waiting on an answer: a read for each kind.

    Yahoo lists them only to the team's own manager, so only your team's are asked for.
    """
    return [
        YahooRead(f"transactions;types={kind};team_key={team_key}", PENDING_TTL, league=league_key, trust=PENDING_TRUST)
        for kind in PENDING
    ]


def roster(team_key: str) -> YahooRead:
    return YahooRead(f"team/{team_key}/roster", ROSTER_TTL, trust=ROSTER_TRUST)


def played_roster(team_key: str, week: int) -> YahooRead:
    """A team's roster as it ended a week already played, each player with his line over that week.

    Asked for only once the week is over, so no copy held was read while it was being played.
    """
    return YahooRead(
        f"team/{team_key}/roster;week={week}/players/stats;type=week;week={week}", PLAYED_TTL, trust=PLAYED_TRUST
    )


def day_roster(team_key: str, day: date, now: datetime | None = None) -> YahooRead:
    """A team's roster as slotted on `day`, each player with his line from that day's game.

    How long it holds follows where `day` sits against `now`, on the league's
    own clock: the day being played moves with every basket, so it is held as
    briefly as the scoreboard that totals it; a day to come only as long as a
    lineup goes unchanged; a day past, for good once it stands (`DAY_STANDS`).
    Without `now`, any day is read as the one being played.
    """
    on = day.isoformat()
    query = f"team/{team_key}/roster;date={on}/players/stats;type=date;date={on}"
    if now is None or day == now.date():
        return YahooRead(query, SCOREBOARD_TTL, trust=SCOREBOARD_TRUST)
    if day > now.date():
        return YahooRead(query, DAY_AHEAD_TTL, trust=DAY_AHEAD_TRUST)
    stands = datetime.combine(day + timedelta(days=1), DAY_STANDS, tzinfo=now.tzinfo)
    return YahooRead(query, max(now - stands, SCOREBOARD_TTL), settled=True, trust=PLAYED_TRUST)


def season_days(team_key: str, start: date, end: date, now: datetime) -> list[YahooRead]:
    """A team's roster on every day from `start` to `end` before today on the league's clock (`day_roster`): a
    week's lineups as they were set, day by day, which a season's lineups are judged on."""
    days = (start + timedelta(days=n) for n in range((end - start).days + 1))
    return [day_roster(team_key, day, now) for day in days if day < now.date()]


def roster_averages(team_key: str, average: Average) -> YahooRead:
    """A team's roster, each player with his averages over `average`: one read for the whole roster."""
    return YahooRead(f"team/{team_key}/roster/players/stats;type={average}", AVERAGES_TTL, trust=AVERAGES_TRUST)


@dataclass(frozen=True)
class ScoreboardPace:
    """Whether a league's scores can be moving right now, so the week being played is asked for no oftener than that.

    Games are played inside daily hours on the league's own clock, and only on
    days with games: outside either, the scoreboard waits for a stat correction
    at most. Hours that run past midnight belong to the day they opened on.
    Which hours, which zone and which days are the competition's to say, so
    the composition root supplies them.
    """

    zone: tzinfo
    opens: time
    closes: time
    games_on: Callable[[date], bool] = field(default=lambda _: True)
    """Whether the league plays on a day; a schedule that will not load is read as yes."""
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))

    def live(self) -> bool:
        local = self.clock().astimezone(self.zone)
        now, today = local.time(), local.date()
        if self.opens <= self.closes:
            day = today if self.opens <= now < self.closes else None
        elif now >= self.opens:
            day = today
        else:
            day = today - timedelta(days=1) if now < self.closes else None
        if day is None:
            return False
        try:
            return self.games_on(day)
        except FrontOfficeError as e:
            logger.warning(f"Reading the scoreboard as live, with no schedule to say otherwise: {e}")
            return True


def scoreboard(league_key: str, week: int, current: int | None = None, live: bool = True) -> YahooRead:
    """One week's matchups, every pairing in the league: the only place Yahoo lists a head-to-head season.

    How long it holds follows where `week` sits against `current`, the week
    being played: settled weeks never change, a week to come changes rarely,
    and the week being played only while games are `live`. Where the week
    being played is not known, any week is read as that one.
    """
    if current is None or week == current:
        ttl, trust = (SCOREBOARD_TTL, SCOREBOARD_TRUST) if live else (QUIET_SCOREBOARD_TTL, QUIET_SCOREBOARD_TRUST)
    elif week > current:
        ttl, trust = AHEAD_TTL, AHEAD_TRUST
    else:
        ttl, trust = (SETTLING_TTL, SETTLING_TRUST) if week == current - 1 else (FINAL_TTL, FINAL_TRUST)
    return YahooRead(f"scoreboard;week={week}", ttl, league=league_key, keep_on_failure=True, trust=trust)


def player_page(
    league_key: str,
    count: int,
    status: PlayerStatus,
    sort: PlayerStat | str | None,
    sort_type: Timeframe | None,
    ttl: timedelta = LEADERS_TTL,
    start: int = 0,
    trust: timedelta | None = LEADERS_TRUST,
    average: Average | None = None,
) -> YahooRead:
    """A page of the league's players, filtered and sorted, `start` places down the order.

    Each player carries his ownership (`out=ownership`), which is where Yahoo
    says the day one on waivers clears them, and the share of Yahoo's leagues
    rostering him with its week's change (`percent_owned`): no read beyond the
    page. With `average`, he carries his averages over it, in the same response.
    """
    params: dict[str, str] = {"count": str(count), "status": status.value}
    if sort is not None:
        params["sort"] = str(sort)
    if sort_type is not None:
        params["sort_type"] = sort_type.value
    if start:
        params["start"] = str(start)
    params["out"] = "ownership,percent_owned"
    stats = f"/stats;type={average}" if average else ""
    query = "players;" + ";".join(f"{k}={v}" for k, v in params.items()) + stats
    return YahooRead(query, ttl, league=league_key, trust=trust)


RECENT_AVERAGE = Average.LAST_MONTH
"""The span a table of players shows averages over, on the wire and on a roster alike."""


def available(league_key: str, depth: int, sort_type: Timeframe = Timeframe.SEASON) -> list[YahooRead]:
    """The best available players, however they became free, by Yahoo's rank over `sort_type`: a read per `PAGE`.

    ALL_AVAILABLE rather than FREE_AGENT: somebody sitting on waivers is still
    a decision to be made about. The first page holds the players most likely
    to be claimed, so it is asked for oftenest; the rest hold for `DEEP_TTL`.
    Each player carries his averages over the last month, which is what the
    wire's table shows: no request beyond the page.
    """
    return [
        player_page(
            league_key,
            min(PAGE, depth - start),
            PlayerStatus.ALL_AVAILABLE,
            PlayerStat.ACTUAL_RANK,
            sort_type,
            ttl=DEEP_TTL if start else LEADERS_TTL,
            start=start,
            trust=DEEP_TRUST if start else LEADERS_TRUST,
            average=RECENT_AVERAGE,
        )
        for start in range(0, depth, PAGE)
    ]


def leaders(
    league_key: str, stats: Mapping[str, str], per_stat: int, sort_type: Timeframe = Timeframe.LAST_WEEK
) -> dict[str, YahooRead]:
    """The top available players for each stat id in `stats`, keyed as `stats` keys them."""
    return {
        name: player_page(league_key, per_stat, PlayerStatus.ALL_AVAILABLE, stat_id, sort_type)
        for name, stat_id in stats.items()
    }


_PATH_SYNTAX = re.compile(r"[;/?#&=,]")
"""What would end the search term and start another part of the path; no name holds any of it."""


def search(league_key: str, query: str) -> YahooRead:
    """Players whose name holds `query`, rostered or not, each with his ownership (`out=ownership`): the day
    one on waivers clears them, as a page of the wire carries it."""
    term = " ".join(_PATH_SYNTAX.sub(" ", query).split())
    return YahooRead(
        f"players;search={term};out=ownership",
        SEARCH_TTL,
        league=league_key,
        search=term,
        standing=True,
        trust=SEARCH_TRUST,
    )


def by_keys(league_key: str, player_keys: list[str]) -> YahooRead:
    """These players, whoever holds them, each with whose roster he is on: the ownership rides the same read."""
    keys = ",".join(player_keys)
    return YahooRead(
        f"players;player_keys={keys}/ownership",
        ROSTER_TTL,
        league=league_key,
        player_keys=tuple(player_keys),
        standing=True,
        trust=ROSTER_TRUST,
    )


SIGNALS_TTL = timedelta(hours=6)
"""Yahoo's ranks move once a game night, its draft figures not at all once the season starts."""
SIGNALS_TRUST: timedelta | None = timedelta(days=2)
"""A name's standing moves over weeks: two days old, it still prices a trade the same."""


def signals(league_key: str, groups: Sequence[Sequence[str]]) -> list[YahooRead]:
    """How Yahoo places these players across all its leagues — its own rank, the season's, where drafts took them
    (`out=ranks,draft_analysis`) — whoever holds them: a read per `PAGE` of each group's keys.

    Asked a group at a time — a team's roster, a trade's players — rather than as one list cut into pages, so one
    roster changing moves one read and not every page after it: what a browser sync stored still answers the rest.
    """
    return [
        YahooRead(
            f"players;player_keys={','.join(batch)};out=ranks,draft_analysis",
            SIGNALS_TTL,
            league=league_key,
            player_keys=tuple(batch),
            trust=SIGNALS_TRUST,
        )
        for group in groups
        for batch in (list(group)[i : i + PAGE] for i in range(0, len(group), PAGE))
        if batch
    ]


def signal_groups(rosters: Iterable[Sequence[str]], trades: Iterable[Sequence[str]]) -> list[list[str]]:
    """The groups of players whose standing prices a league's trades: each team's roster, then each trade's players,
    in the order each was read — the same groups whether a page asks for them or a sync plans them."""
    return [list(dict.fromkeys(group)) for group in (*rosters, *trades) if group]


def draft(league_key: str) -> YahooRead:
    """The league's own draft, pick by pick, with what each cost where it was an auction: set once drafted."""
    return YahooRead("draftresults", SETTINGS_TTL, league=league_key, trust=SETTINGS_TRUST)


def roster_totals(team_key: str) -> YahooRead:
    """A team's roster, each player with his season's totals so far: what a past day's rank is read against."""
    return YahooRead(f"team/{team_key}/roster/players/stats;type=season", AVERAGES_TTL, trust=AVERAGES_TRUST)


SEASONS_BACK = 2
"""How many seasons a renewed league is read back through for the trades its managers made: its managers, and what
they take, change little in two years."""


def weeks_before(day: date, weeks: Mapping[int, tuple[date, date]]) -> list[int]:
    """The weeks over before `day`: what a trade made that day had seen of the season."""
    return sorted(week for week, (_, last) in weeks.items() if last < day)


def averages(league_key: str, player_keys: list[str], average: Average) -> list[YahooRead]:
    """These players' averages over `average`, whoever holds them: a read per `PAGE` of keys."""
    return [
        YahooRead(
            f"players;player_keys={','.join(batch)}/stats;type={average}",
            AVERAGES_TTL,
            league=league_key,
            player_keys=tuple(batch),
            trust=AVERAGES_TRUST,
        )
        for batch in (player_keys[i : i + PAGE] for i in range(0, len(player_keys), PAGE))
    ]
