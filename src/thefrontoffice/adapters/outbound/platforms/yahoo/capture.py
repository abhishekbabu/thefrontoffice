"""Yahoo read from what a browser captured of it, while Yahoo's API refuses this app.

Yahoo reviews each application before its Fantasy API answers it, and until
then every request is a 403. Yahoo's own pages read the same data from a
read-only host with the person's session cookie. A bookmark run on one of those
pages fetches what this plans, with that session, and hands the bodies back;
they are stored under the same keys the reader looks them up by, so the reader
cannot tell a captured response from a fetched one.

Undocumented and temporary: the host is Yahoo's frontend's, and may change
without notice. Nothing of the session reaches this side — only response bodies.
"""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from xml.sax.saxutils import escape

from thefrontoffice.adapters.outbound.cache import DiskCache, Hit
from thefrontoffice.adapters.outbound.platforms.yahoo import paths, setup
from thefrontoffice.adapters.outbound.platforms.yahoo.client import (
    OWNERSHIP,
    WAIVERS,
    find_matchup,
    leagues_in,
    parse,
    player_list,
    readable,
    team_list,
    transaction_list,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooAPIError, YahooCaptureMissingError
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import YahooRead
from thefrontoffice.adapters.outbound.platforms.yahoo.session import SessionState
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Pairing,
    Timeframe,
    YahooLeague,
    YahooPlayer,
    YahooTeam,
)
from thefrontoffice.domain.errors import InvalidRequestError
from thefrontoffice.domain.models import (
    Capture,
    CapturedResponse,
    CapturePlan,
    CaptureReceipt,
    CaptureStatus,
    CaptureStep,
    Freshness,
    StaleRead,
)

logger = logging.getLogger(__name__)

ASKED = "capture/asked"
"""The entry holding what the app was asked for and no sync has carried since — a day of a week long gone, or a
player's averages held from weeks ago — each with when, so the next sync fetches it. No Yahoo path has this shape."""

ASKED_LIMIT = 200
"""The most such paths kept, newest last: a page opened once a month ago need not ride every sync."""

CAPTURE_TTL = timedelta(days=30)
"""How long a captured response stands in for Yahoo. Long, because nothing
refreshes it but another sync; Settings says how old it is."""

SYNCED = "capture"
"""The entry whose age is when a sync last stored anything. No Yahoo path has this shape."""


@dataclass(frozen=True)
class YahooGame:
    """What a competition reads of one Yahoo game, so a capture plans exactly that and no more.

    The provider reads Yahoo with these same values, so the two cannot ask for
    different pages of players.
    """

    code: str
    """Yahoo's game code: 'nba'."""

    season: Callable[[], int]
    """The season being played, as the provider finds its leagues by."""

    available: Mapping[Timeframe, int]
    """How deep the wire is read under each of Yahoo's rankings."""

    leaders: Mapping[str, str]
    """The stat ids the free-agent scout ranks by, keyed as it names them."""

    per_stat: int
    """How many leaders it reads per stat."""

    clock: Callable[[], datetime] | None = None
    """The time on the league's own clock, whose date is the day being played: the days your matchup shows are
    read against it. None for a game whose matchup reads no day's lines."""


class YahooCapture:
    """Plans a browser sync, stores what it hands over, and answers the reader from it."""

    def __init__(
        self,
        cache: DiskCache,
        *,
        games: Sequence[YahooGame],
        active: bool,
        session: SessionState | None = None,
        sync_every: timedelta | None = None,
        source: str = "",
        renews: bool = False,
    ) -> None:
        """
        Args:
            cache: the same cache the live reader keeps Yahoo's responses in.
            games: what each competition on Yahoo reads.
            active: whether the app reads Yahoo from here rather than its API.
            session: how reading with the session cookie is going, where the app reads Yahoo that way.
            sync_every: how old a sync may get, read from the bookmark, before the pages ask for another; None
                never asks.
            source: the way Yahoo is read, as `YAHOO_SOURCE` says; where empty, the one `active` and `session` imply.
            renews: whether the session cookie can be taken from the person's browser here.
        """
        self._cache = cache
        self._games = tuple(games)
        self._active = active
        self._session = session
        self._sync_every = sync_every
        self._source = source or ("browser" if active else "session" if session is not None else "oauth")
        self._renews = renews

    # ── answering the reader ─────────────────────────────────────────────

    def _held(self, read: YahooRead) -> Hit | None:
        return self._cache.lookup(read.path, CAPTURE_TTL)

    def _stored(self, read: YahooRead) -> str | None:
        hit = self._held(read)
        return hit.value if hit is not None else None

    def raw(self, read: YahooRead) -> str:
        """The captured response to `read`; a lookup by key or name is answered from what the league's captures name.

        A read of where players stand (`YahooRead.standing`) takes each player from whichever held response said
        so last: its own copy, which nothing refreshes but a page asking again, or a roster or page every sync
        carries anew. A player ruled out a fortnight ago and on a roster healthy since reads healthy.

        Raises:
            YahooCaptureMissingError: no sync carried it, or the one that did is too old to stand in for Yahoo.
        """
        held = self._held(read)
        if read.lookup and held is not None and datetime.now(UTC) - held.stored_at > read.ttl:
            self._ask(read.path)
        if read.standing:
            return self._lookup(read, held)
        if held is not None:
            return held.value
        if read.lookup:
            # What it asks of players beyond where they stand — ranks, averages — no roster carries: the next
            # sync fetches it, and until then a player is known by name alone.
            self._ask(read.path)
            return self._lookup(read)
        self._ask(read.path)
        raise self._missing(read.path)

    def stored_at(self, read: YahooRead) -> datetime | None:
        """When the sync that carried `read` stored it; None where none is held."""
        hit = self._held(read)
        return hit.stored_at if hit is not None else None

    def many(self, reads: Mapping[str, YahooRead]) -> dict[str, str]:
        return {name: self.raw(read) for name, read in reads.items()}

    def forget(self, match: Callable[[str], bool]) -> int:
        """Nothing: what a sync stored is all there is to read until the next, so a refresh keeps it."""
        return 0

    def find_leagues(self, game_code: str, season: int) -> list[YahooLeague]:
        """Every league the captured league list names for one game and season.

        Raises:
            YahooCaptureMissingError: no sync has carried that list.
        """
        return leagues_in(self.raw(paths.leagues(game_code, season)))

    def ensure_captured(self) -> None:
        """Require a sync recent enough to stand in for Yahoo. Cheap: one file.

        Raises:
            YahooCaptureMissingError: there has been none, or the last is too old.
        """
        synced = self._cache.lookup(SYNCED, timedelta.max)
        if synced is None:
            raise YahooCaptureMissingError()
        if datetime.now(UTC) - synced.stored_at > CAPTURE_TTL:
            raise YahooCaptureMissingError(
                f"The last Yahoo sync is over {CAPTURE_TTL.days} days old. Run the sync bookmark again."
            )

    def _missing(self, path: str) -> YahooCaptureMissingError:
        if self._cache.lookup(SYNCED, timedelta.max) is None:
            return YahooCaptureMissingError()
        return YahooCaptureMissingError(
            f"Not synced yet: {path}. Run the sync bookmark again and it will fetch this, then reload."
        )

    def _asked(self) -> list[YahooRead]:
        """Each path asked for and not carried since, as a read held only if stored after it was asked: its TTL
        reaches back to the asking. A path kept before asking was dated is due only while nothing is held."""
        hit = self._cache.lookup(ASKED, timedelta.max)
        now = datetime.now(UTC)
        reads = []
        for entry in hit.value if hit is not None and isinstance(hit.value, list) else []:
            match entry:
                case [str(path), str(when)]:
                    reads.append(YahooRead(path, now - datetime.fromisoformat(when), trust=paths.ASKED_TRUST))
                case str(path):
                    reads.append(YahooRead(path, CAPTURE_TTL, trust=paths.ASKED_TRUST))
        return [read for read in reads if self._cache.lookup(read.path, read.ttl) is None]

    def _ask(self, path: str) -> None:
        """Keep `path` for the next sync to fetch: what a page opened that no sync had carried, or had carried
        too long ago. Asked once until a sync carries it; what a sync has carried since drops out."""
        asked = self._asked()
        if any(read.path == path for read in asked):
            return
        entries = [[read.path, (datetime.now(UTC) - read.ttl).isoformat()] for read in asked]
        self._cache.set(ASKED, [*entries, [path, datetime.now(UTC).isoformat()]][-ASKED_LIMIT:])

    def _lookup(self, read: YahooRead, own: Hit | None = None) -> str:
        """A players response for a lookup no plan could make, built from every player the league's captures name.

        Yahoo matches a search as a substring of the name, so this does too. A
        player the captures never named is left out, as Yahoo leaves out a key
        it does not know. `own` is the read's own stored copy, where one is held:
        each player it names stands as it says unless a capture since says otherwise.
        """
        found = self._game_league(read.league)
        if found is None:
            if own is not None:
                return own.value
            raise self._missing(read.path)
        known = self._players(*found)
        if own is not None:
            listed = readable("player list", lambda: player_list(parse(own.value)["fantasy_content"]["league"]))
            for player in listed:
                _keep_latest(known, player, own.stored_at)
        if read.player_keys:
            chosen = [known[key][0] for key in read.player_keys if key in known]
        else:
            wanted = read.search.casefold()
            chosen = [player for player, _ in known.values() if wanted in player.name.casefold()]
        return _players_xml(chosen)

    def _players(self, game: YahooGame, league: YahooLeague) -> dict[str, tuple[YahooPlayer, datetime]]:
        """Every player the league's captured rosters and player pages name, by key, off any roster slot, each as
        the latest of them said, and when: one page a sync no longer plans may still be held from long ago.

        A roster says whose he is, which the team list names; a page says so itself.
        """
        owners = {paths.roster(team.team_key).path: team.name for team in self._teams(league.league_key)}
        known: dict[str, tuple[YahooPlayer, datetime]] = {}
        for read in self._reads(game, league):
            hit = self._held(read)
            if hit is None or not (
                (read.query.startswith("players;") and "ownership" in read.query) or read.query.endswith("/roster")
            ):
                continue
            content = parse(hit.value)["fantasy_content"]
            parent = content["team"]["roster"] if "team" in content else content["league"]
            for player in readable("player list", lambda parent=parent: player_list(parent)):
                owner = owners.get(read.path, player.owner)
                _keep_latest(known, replace(player, slot="", owner=owner), hit.stored_at)
        return known

    # ── planning ─────────────────────────────────────────────────────────

    def _leagues(self, game: YahooGame) -> list[YahooLeague]:
        """The game's leagues this season as last captured; none before the list has been."""
        raw = self._stored(paths.leagues(game.code, game.season()))
        return leagues_in(raw) if raw is not None else []

    def _game_league(self, league_key: str) -> tuple[YahooGame, YahooLeague] | None:
        return next(
            (
                (game, league)
                for game in self._games
                for league in self._leagues(game)
                if league.league_key == league_key
            ),
            None,
        )

    def _teams(self, league_key: str) -> list[YahooTeam]:
        raw = self._stored(paths.teams(league_key))
        return readable("team list", lambda: team_list(parse(raw)["fantasy_content"]["league"])) if raw else []

    def _reads(self, game: YahooGame, league: YahooLeague) -> list[YahooRead]:
        """Everything the app reads of one league that can be planned from what is held.

        The scoreboard of every week of the season, since any can be opened, and
        the league's moves, which a player's history reads. A
        roster for every team the held team list names, and its players' recent
        averages, which the first sync of a league has to learn before it can ask;
        your own team's claims and offers waiting, which nobody else's manager sees. Both rosters of your matchup in
        each week played, as it ended, once that week's scoreboard is held and
        until they are; and day by day, through the week being played and the one before it (`_days`).
        """
        key = league.league_key
        reads = [
            paths.settings(key),
            paths.teams(key),
            paths.standings(key),
            paths.transactions(key),
            paths.draft(key),
            *(read for sort_type, depth in game.available.items() for read in paths.available(key, depth, sort_type)),
            *paths.leaders(key, game.leaders, game.per_stat).values(),
        ]
        current = league.current_week
        if current:
            reads.extend(
                paths.scoreboard(key, week, current) for week in range(league.first_week, league.last_week(current) + 1)
            )
        for team in self._teams(key):
            reads.extend(
                (
                    paths.roster(team.team_key),
                    paths.roster_averages(team.team_key, paths.RECENT_AVERAGE),
                    paths.roster_totals(team.team_key),
                )
            )
            if team.is_mine:
                reads.extend(paths.pending(key, team.team_key))
        reads.extend(self._priced(game, league))
        reads.extend(self._earlier(game, league))
        reads.extend(read for read in self._played(league) if self._stored(read) is None)
        reads.extend(self._days(game, league))
        reads.extend(self._wanted(league))
        return list({read.path: read for read in reads}.values())

    def _priced(self, game: YahooGame, league: YahooLeague) -> list[YahooRead]:
        """What prices the league's names, from the rosters and trades held: Yahoo's standing of every rostered and
        traded player (`paths.signals`, in the groups a page asks in), and both trading teams' rosters as they ended
        every week over before it was made, wherever the week's scoreboard is held: the season the trade was made on."""
        key = league.league_key
        rosters = [[p.player_key for p in self._roster(team.team_key)] for team in self._teams(key)]
        trades = self._trades(key)
        traded = [[*gave, *got] for ((_, gave), (_, got)), _ in trades]
        return [*paths.signals(key, paths.signal_groups(rosters, traded)), *self._before_trades(game, league)]

    def _before_trades(self, game: YahooGame, league: YahooLeague) -> list[YahooRead]:
        """Both trading teams' rosters as they ended every week over before each of the league's trades held,
        wherever the week's scoreboard is held: the season the trade was made on. In a points league, every team's
        as each of those weeks ended too: its needs that day are its last roster, each player on his season to then."""
        last = league.current_week or league.end_week or 0
        weeks = {
            week: (found.start, found.end)
            for week in range(league.first_week, last + 1)
            if (found := self._matchup(league, week)) is not None
        }
        zone = game.clock().tzinfo if game.clock is not None else UTC
        reads = []
        for ((first, _), (second, _)), made in self._trades(league.league_key):
            day = datetime.fromtimestamp(made, zone).date()
            over = paths.weeks_before(day, weeks)
            reads.extend(paths.played_roster(team, week) for week in over for team in (first, second))
            if league.by_points:
                # A points league's needs that day are its positions, each player on his season to then.
                teams = self._teams(league.league_key)
                reads.extend(paths.played_roster(team.team_key, week) for week in over for team in teams)
        return list(dict.fromkeys(reads))

    def _earlier(self, game: YahooGame, league: YahooLeague) -> list[YahooRead]:
        """The seasons the league renews (`YahooLeague.renew`), as far back as their trades are read
        (`paths.SEASONS_BACK`): each season's league list, then, once it is held, what prices that season's trades —
        its settings, teams, trades, draft, every week's scoreboard, each team's season totals, and both trading
        teams' rosters before each trade. Each sync plans a step further back from what the last one carried."""
        reads: list[YahooRead] = []
        current, season = league, game.season()
        for _ in range(paths.SEASONS_BACK):
            if not current.renew:
                break
            season -= 1
            listed = paths.leagues(game.code, season)
            reads.append(listed)
            raw = self._stored(listed)
            past = next((found for found in leagues_in(raw) if current.renews(found)), None) if raw else None
            if past is None:
                break
            key = past.league_key
            last = past.current_week or past.end_week or 0
            reads.extend((paths.settings(key), paths.teams(key), paths.transactions(key), paths.draft(key)))
            reads.extend(paths.scoreboard(key, week, last) for week in range(past.first_week, last + 1))
            reads.extend(paths.roster_totals(team.team_key) for team in self._teams(key))
            reads.extend(self._before_trades(game, past))
            current = past
        return reads

    def _roster(self, team_key: str) -> list[YahooPlayer]:
        raw = self._stored(paths.roster(team_key))
        return readable("roster", lambda: player_list(parse(raw)["fantasy_content"]["team"]["roster"])) if raw else []

    def _trades(
        self, league_key: str
    ) -> list[tuple[tuple[tuple[str, tuple[str, ...]], tuple[str, tuple[str, ...]]], int]]:
        """The league's completed trades held, each as its two sides — the team giving it, and whom — and when."""
        raw = self._stored(paths.transactions(league_key))
        moves = (
            readable("transactions", lambda: transaction_list(parse(raw)["fantasy_content"]["league"])) if raw else []
        )
        return [(traded, move.timestamp) for move in moves if (traded := move.traded) is not None]

    def _wanted(self, league: YahooLeague) -> list[YahooRead]:
        """What a page asked for of this league that no sync has carried since (`_ask`): fetched by the next."""
        key = league.league_key
        mine = (f"league/{key}/", *(f"team/{team.team_key}/" for team in self._teams(key)))
        return [read for read in self._asked() if read.path.startswith(mine)]

    def _days(self, game: YahooGame, league: YahooLeague) -> list[YahooRead]:
        """Both rosters of your matchup as slotted on each day of the week being played and the one before it,
        each player with his line from that day, wherever the week's scoreboard is held: what the matchup shows
        a day at a time. A day settled is held for good (`paths.day_roster`), so a sync asks for it once.

        Before those, your own roster on every day of every earlier week (`paths.season_days`): what the
        season's lineups are judged on. Settled, each is asked for once in a season, and only yours.
        """
        current = league.current_week
        if game.clock is None or not current:
            return []
        now = game.clock()
        reads = []
        for week in range(league.first_week, current - 1):
            found = self._matchup(league, week)
            if found is not None:
                reads.extend(paths.season_days(found.mine.team_key, found.start, found.end, now))
        for week in (current - 1, current):
            found = self._matchup(league, week) if week >= league.first_week else None
            if found is None:
                continue
            days = (found.start + timedelta(days=n) for n in range((found.end - found.start).days + 1))
            reads.extend(
                paths.day_roster(side.team_key, day, now) for day in days for side in (found.mine, found.opponent)
            )
        return reads

    def _matchup(self, league: YahooLeague, week: int) -> Pairing | None:
        """Your matchup in `week`, from its held scoreboard; None where either is not held."""
        mine = next((team.team_key for team in self._teams(league.league_key) if team.is_mine), None)
        raw = self._stored(paths.scoreboard(league.league_key, week)) if mine else None
        return readable("scoreboard", lambda: find_matchup(parse(raw), mine)) if raw and mine else None

    def _played(self, league: YahooLeague) -> list[YahooRead]:
        """Both rosters of your matchup in each week played whose scoreboard is held, as they ended it."""
        reads = []
        for week in range(league.first_week, league.current_week or 0):
            found = self._matchup(league, week)
            if found is not None:
                reads.extend(paths.played_roster(side.team_key, week) for side in (found.mine, found.opponent))
        return reads

    def plan(self, leagues: Sequence[str]) -> CapturePlan:
        """Each game's league list, and whatever else each of `leagues` needs that is not held fresh.

        A league is planned only once its list has been captured, since that is
        where its weeks come from; a key the list does not name is ignored.
        Anything held within its own TTL is left out — a settled week, today's
        settings — so a sync asks Yahoo only for what has moved since the last.
        """
        return self._plan(leagues, held=self._fresh)

    def _plan(self, leagues: Sequence[str], held: Callable[[YahooRead], bool] = lambda _: False) -> CapturePlan:
        steps = [CaptureStep(path=read.path, league=league) for read, league in self._planned(leagues, held)]
        return CapturePlan(base=paths.FRONTEND, probe=paths.PROFILE, steps=steps)

    def _planned(self, leagues: Sequence[str], held: Callable[[YahooRead], bool]) -> list[tuple[YahooRead, str]]:
        """Each game's league list, then each read of `leagues` not `held`, with the league it belongs to."""
        planned = [(paths.leagues(game.code, game.season()), "") for game in self._games]
        wanted = set(leagues)
        for game in self._games:
            for league in self._leagues(game):
                if league.league_key in wanted:
                    reads = [read for read in self._reads(game, league) if not held(read)]
                    planned.extend((read, league.league_key) for read in reads)
        return planned

    def due(self, leagues: Sequence[str] = ()) -> list[YahooRead]:
        """Every read a sync of `leagues` (every league held, where empty) would ask for that is not held fresh, the
        league lists first: what a server reading Yahoo itself fetches to bring the pages up to date without waiting
        on one."""
        known = self._known_keys()
        wanted = [key for key in known if key in leagues] if leagues else known
        return [read for read, _ in self._planned(wanted, self._fresh) if not self._fresh(read)]

    def _fresh(self, read: YahooRead) -> bool:
        return self._cache.lookup(read.path, read.ttl) is not None

    def synced(self) -> None:
        """Record that a sync stored something just now, however it was fetched."""
        self._cache.set(SYNCED, True)

    # ── storing ──────────────────────────────────────────────────────────

    def ingest(self, capture: Capture) -> CaptureReceipt:
        """Store each response a plan would ask for, under the key the reader looks it up by.

        League lists first, since they decide what else a plan holds. A
        response no plan asks for, one Yahoo refused, or one that is not
        readable XML is refused and said so; nothing else is stored, and
        nothing of the request beyond the bodies is kept.

        Raises:
            InvalidRequestError: the browser was not signed in to Yahoo.
        """
        if capture.profile.status != 200:
            raise InvalidRequestError(
                [f"Yahoo was not signed in when this was fetched (its profile answered {capture.profile.status})."]
            )
        lists = {step.path for step in self._plan(()).steps}
        first = [r for r in capture.responses if r.path in lists]
        rest = [r for r in capture.responses if r.path not in lists]

        receipt = CaptureReceipt(stored=0)
        for response in first:
            self._store(response, "", receipt)
        # Everything a plan could have asked for, fresh or not: what was fresh when planned may not be now.
        planned = {step.path: step.league for step in self._plan(self._known_keys()).steps}
        for response in rest:
            if response.path in planned:
                self._store(response, planned[response.path], receipt)
            else:
                receipt.errors.append(f"{response.path}: not something the app asked for")

        if receipt.stored:
            self._cache.set(SYNCED, receipt.stored)
        receipt.leagues.sort()
        logger.info(f"Yahoo capture stored {receipt.stored} responses, refused {len(receipt.errors)}")
        return receipt

    def _known_keys(self) -> list[str]:
        return [league.league_key for game in self._games for league in self._leagues(game)]

    def _store(self, response: CapturedResponse, league: str, receipt: CaptureReceipt) -> None:
        if response.status != 200:
            receipt.errors.append(f"{response.path}: Yahoo answered {response.status}")
            return
        try:
            parse(response.body)
        except YahooAPIError as e:
            receipt.errors.append(f"{response.path}: {e}")
            return
        self._cache.set(response.path, response.body)
        receipt.stored += 1
        if league and league not in receipt.leagues:
            receipt.leagues.append(league)

    def status(self) -> CaptureStatus:
        synced = self._cache.lookup(SYNCED, timedelta.max)
        synced_at = synced.stored_at if synced else None
        session = self._session.status() if self._session is not None else None
        return CaptureStatus(
            active=self._active,
            synced_at=synced_at,
            leagues=[league.name for game in self._games for league in self._leagues(game)],
            session=session,
            renews=self._renews,
            mode=self._source,
            methods=setup.methods(mode=self._source, session=session, synced_at=synced_at, renews=self._renews),
        )

    def freshness(self, league_key: str) -> Freshness:
        """How current `league_key`'s pages are: as of the last sync where a capture is read, of the last read
        with the session cookie where Yahoo is read that way, and now where every page asks Yahoo itself. Reads
        only what is kept."""
        synced = self._cache.lookup(SYNCED, timedelta.max)
        synced_at = synced.stored_at if synced is not None else None
        stale_reads = self._stale(league_key, synced_at)
        stale = sum(read.count for read in stale_reads)
        if self._active:
            due = synced_at is None or (
                self._sync_every is not None and datetime.now(UTC) - synced_at > self._sync_every
            )
            return Freshness(
                session="capture",
                as_of=synced_at,
                synced_at=synced_at,
                stale=stale,
                stale_reads=stale_reads,
                sync_due=due,
            )
        if self._session is None:
            return Freshness(
                session="live", as_of=datetime.now(UTC), synced_at=synced_at, stale=stale, stale_reads=stale_reads
            )
        status = self._session.status()
        return Freshness(
            session="expired" if status.expired else "ok",
            as_of=status.fetched_at,
            synced_at=synced_at,
            stale=stale,
            stale_reads=stale_reads,
        )

    def _stale(self, league_key: str, synced_at: datetime | None) -> list[StaleRead]:
        """Which of the league's reads are held past their trust window (`YahooRead.trust`), by kind, the oldest
        first: old enough that what Yahoo said then could change a decision now.

        Not their TTL, which is only how often a read is asked again: between browser syncs nothing is, so a TTL
        would flag nearly everything within the hour. Nothing is stale within `sync_every` of the last sync, when
        the next is not yet due. One not held at all is missing, not stale.
        """
        now = datetime.now(UTC)
        found = self._game_league(league_key)
        if found is None or (
            synced_at is not None and self._sync_every is not None and now - synced_at <= self._sync_every
        ):
            return []
        reads = {read.path: read for read in self._reads(*found)}
        held: dict[str, list[datetime]] = {}
        for read in reads.values():
            if read.trust is None:
                continue
            kept = self._cache.lookup(read.path, timedelta.max)
            if kept is not None and now - kept.stored_at > read.trust:
                held.setdefault(read.what, []).append(kept.stored_at)
        return sorted(
            (StaleRead(what=what, count=len(ats), since=min(ats)) for what, ats in held.items()),
            key=lambda stale: stale.since,
        )


def _keep_latest(known: dict[str, tuple[YahooPlayer, datetime]], player: YahooPlayer, said: datetime) -> None:
    """Keep `player` as `said` has him unless something held says otherwise since; the first said, on a tie."""
    held = known.get(player.player_key)
    if held is None or said > held[1]:
        known[player.player_key] = (player, said)


def _players_xml(players: list[YahooPlayer]) -> str:
    """A league's players response, as Yahoo would serve one listing `players`: whose, or on waivers until when."""
    rows = "".join(
        f"<player><player_key>{escape(p.player_key)}</player_key><name><full>{escape(p.name)}</full></name>"
        f"<display_position>{escape(p.position)}</display_position>"
        f"<editorial_team_abbr>{escape(p.team)}</editorial_team_abbr><status>{escape(p.status)}</status>"
        f"<injury_note>{escape(p.injury_note)}</injury_note><image_url>{escape(p.image_url)}</image_url>"
        f"{_ownership(p)}</player>"
        for p in players
    )
    return f"<fantasy_content><league><players>{rows}</players></league></fantasy_content>"


UNHELD = {words: kind for kind, words in OWNERSHIP.items()}
"""Yahoo's ownership type for each way a chip says nobody holds him."""


def _ownership(player: YahooPlayer) -> str:
    """His ownership as Yahoo writes it: the team holding him, or nobody's and whether he is on waivers, until when;
    nothing where it was not said."""
    if player.waiver_date is not None:
        return (
            f"<ownership><ownership_type>{WAIVERS}</ownership_type>"
            f"<waiver_date>{player.waiver_date.isoformat()}</waiver_date></ownership>"
        )
    if kind := UNHELD.get(player.owner):
        return f"<ownership><ownership_type>{kind}</ownership_type></ownership>"
    if player.owner:
        return f"<ownership><ownership_type>team</ownership_type><owner_team_name>{escape(player.owner)}</owner_team_name></ownership>"
    return ""
