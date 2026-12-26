"""Recent form, read from Sleeper.

Basketball reads its projections from Sleeper; this is the other half — what a
player has actually been doing lately. How many games his club has left in the
matchup period is the week's to say (`week.SleeperNBASchedule`).

Form is per game rather than per week on purpose: a category league is won over
a matchup period, and "the last ten games" is a window a weekly bucket of three
or four cannot be cut at.
"""

import logging
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal, NamedTuple, Protocol, TypedDict

from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.names import NameIndex
from thefrontoffice.adapters.outbound.competitions.nba.rules import BOX_SCORE, Line, line
from thefrontoffice.adapters.outbound.platforms.sleeper.client import SleeperNBASource
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, NBASeason, PlayerMeta

logger = logging.getLogger(__name__)

# Enough weeks that fifteen games are in reach for anyone playing regularly:
# clubs play three or four a week, so six covers about twenty.
FORM_WEEKS = 6

Window = Literal["last_5", "last_10", "last_15"]
"""A `PlayerStats` key: the averages over a player's last few games."""

WINDOWS: dict[int, Window] = {5: "last_5", 10: "last_10", 15: "last_15"}

RECENT_GAMES = max(WINDOWS)
"""The widest run a table or drawer averages over: the last fifteen games."""

MIN_FORM_GAMES = 3
"""Fewest games worth averaging. Early in a season, or back from injury, a
player has fewer than fifteen; their last few still say something, but one or
two games is a single hot or cold night reported as a rate."""

# A basketball regular season runs 25 Sleeper weeks; week 26 comes back empty.
# Only used to reach back into the season just finished.
SEASON_WEEKS = 25


class RecentForm(NamedTuple):
    """The widest run a player has: their last fifteen games, or all of them while fewer."""

    games: int
    """How many games the line averages, which is what its label must say."""

    line: Line


ROLE_GAMES = min(WINDOWS)
"""The run a changed role is read over, against every game of the window: his last five."""


class Role(NamedTuple):
    """His minutes over his last `ROLE_GAMES` games beside every game of the window: whether his role moved."""

    games: int
    """The games of the recent run: `ROLE_GAMES`."""
    minutes: float
    """His minutes a game over them."""
    window: float
    """His minutes a game over every game of the window, them included, as the drawer shows it."""


class PlayerStats(TypedDict, total=False):
    last_5: Line
    last_10: Line
    last_15: Line
    recent: RecentForm
    minutes: tuple[float, ...]
    """The minutes he played in each game of `recent`, newest first: how steady his role is."""
    role: Role
    """His recent minutes against the window's, once the window holds games before the recent run."""
    run: tuple[Line, ...]
    """Each of his last `ROLE_GAMES` games as a line of its own, newest first: whether a run of them held
    (`worth.streak`)."""


def nine_cat(games: list[NBAGameLog]) -> Line:
    """Average a run of games into a nine-category line."""
    totals = {key: sum(g.get(key) for g in games) for key in BOX_SCORE}
    return line(totals, games=len(games))


def role(games: Sequence[NBAGameLog]) -> Role:
    """His minutes a game over his last `ROLE_GAMES` of `games` (newest first), and over all of them."""
    last = games[:ROLE_GAMES]
    return Role(
        games=len(last),
        minutes=sum(g.minutes for g in last) / len(last),
        window=sum(g.minutes for g in games) / len(games),
    )


@dataclass(frozen=True)
class BoxScores:
    """Every game in the form window, and who played it: what a teammate split reads (`teammates.py`)."""

    logs: Mapping[str, Sequence[NBAGameLog]] = field(default_factory=dict)
    """Each player's games, newest first, by Sleeper's id."""
    players: Mapping[str, PlayerMeta] = field(default_factory=dict)
    """Sleeper's catalog, by its id: a teammate's name, and ESPN's id for him."""
    index: NameIndex[str] = field(default_factory=NameIndex)
    """Sleeper's id by a player's name, refusing ambiguity: how a Yahoo player is found in `logs`."""


def missed(scores: BoxScores, name: str) -> int:
    """The games his club has played since his last in the window, in a row: nought where he cannot be placed, or
    has played none of it — a club cannot be read off nobody's games."""
    player_id = scores.index.lookup(name)
    games = scores.logs.get(player_id, ()) if player_id else ()
    if not games:
        return 0
    club, last = games[0].team, games[0].date
    return len({g.date for logs in scores.logs.values() for g in logs if g.team == club and g.date > last})


EXIT_SHARE = 0.5
"""The share of his usual minutes under which a game is one he left: under half his median, the night before the
first game he missed. Standing alone, a short night is as often a blowout or a benching, so it counts only so."""

ABSENCE_GAMES = 2
"""Games in a row he must miss for an absence to count on its own: one is as often a rest night as a knock."""

LONG_ABSENCE = 8
"""Games in a row he must miss for his return to be a ramp: about three weeks out, after which a club eases a player
back on limited minutes. Missed from the window's start, before his first game in it, counts too."""


@dataclass(frozen=True)
class Availability:
    """How much of his club's window he has been there for, and how often he went missing."""

    played: int
    scheduled: int
    """His club's games since his first for it in the window, less the nights he was rested (`rested`)."""
    spells: tuple[tuple[date, date], ...]
    """Each absence, as its first and last missed day: `ABSENCE_GAMES` in a row, or one straight after a game he
    left (`EXIT_SHARE`)."""
    rested: int = 0
    """The games he missed that were nights off, not absences."""

    returning: int | None = None
    """The games he has played since his last absence of `LONG_ABSENCE` games or more, his return among them; None
    without one in the window."""

    @property
    def share(self) -> float:
        return self.played / self.scheduled if self.scheduled else 1.0


Rest = Callable[[date, bool], bool]
"""Whether a game he missed was a night off: given its day and whether it was the second night of his club's
back-to-back. Which evidence says so — a report's words, a status kept — is the caller's (`day.rest_of`)."""


def availability(scores: BoxScores, name: str, rest: Rest | None = None) -> Availability | None:
    """His games against his club's over the window, and each absence in it; None where he cannot be placed or has
    played none of it. A game `rest` calls a night off is neither a game he played nor one he missed: it leaves the
    count and breaks no run, so a rested second night of a back-to-back is no absence. A return from a long absence
    (`LONG_ABSENCE`) counts the games he has played since (`Availability.returning`)."""
    player_id = scores.index.lookup(name)
    games = scores.logs.get(player_id, ()) if player_id else ()
    if not games:
        return None
    club = games[0].team
    mine = {g.date: g for g in games if g.team == club}
    first = min(mine)
    dates = sorted({g.date for logs in scores.logs.values() for g in logs if g.team == club and g.date >= first})
    days = {label: day for label in dates if (day := parse_day(label)) is not None}
    usual = statistics.median(g.minutes for g in mine.values())
    spells: list[tuple[date, date]] = []
    run: list[date] = []
    left = False
    rested = 0
    before = len({g.date for logs in scores.logs.values() for g in logs if g.team == club and g.date < first})
    back = first if before >= LONG_ABSENCE and min(g.date for g in games) == first else None
    for label in [*dates, ""]:
        game = mine.get(label) if label else None
        if label and game is None:
            day = days.get(label)
            if day is None:
                continue
            if rest is not None and rest(day, day - timedelta(days=1) in days.values()):
                rested += 1
                continue
            run.append(day)
            continue
        if run and (len(run) >= ABSENCE_GAMES or left):
            spells.append((run[0], run[-1]))
        if game is not None and len(run) >= LONG_ABSENCE:
            back = label
        run = []
        left = game is not None and game.minutes < EXIT_SHARE * usual
    returning = None if back is None else sum(1 for label in mine if label >= back)
    return Availability(
        played=len(mine), scheduled=len(dates) - rested, spells=tuple(spells), rested=rested, returning=returning
    )


class FormSource(Protocol):
    """What the basketball provider reads recent form through. See `SleeperNBASource` for why it exists."""

    def get_player_stats(self, full_name: str) -> PlayerStats | None:
        """A player's last 5, 10 and 15 games, or nothing where there are none."""
        ...

    def box_scores(self) -> BoxScores:
        """Every game in the window, by player, and who each player is; empty where they would not load."""
        ...

    def recent_games(self, full_name: str) -> list[NBAGameLog]:
        """A player's last fifteen games, newest first; none where there are none."""
        ...

    def games(self, full_name: str) -> list[NBAGameLog]:
        """Every game of a player's in the window, newest first; none where there are none."""
        ...

    def games_before(self, full_name: str, day: date) -> list[NBAGameLog]:
        """A player's last fifteen games of the season before `day`, newest first: his run as it stood then.

        Raises:
            SleeperAPIError: the season's games would not load.
        """
        ...

    def profile(self, full_name: str) -> PlayerMeta | None:
        """Who a player is in Sleeper's catalog — age, experience, position — or None where it cannot place him."""
        ...

    def season(self, full_name: str, season: str) -> NBASeason | None:
        """A player's totals over one season, or None where he played none of it or cannot be placed.

        Raises:
            SleeperAPIError: the season would not load.
        """
        ...

    def season_totals(self, season: str) -> Mapping[str, NBASeason]:
        """Every player's totals over one season, by Sleeper's id.

        Raises:
            SleeperAPIError: the season would not load.
        """
        ...


class SleeperNBAForm:
    """Recent form for basketball.

    Loads each of the two things it reads once and keeps them: a report asks
    about every player on a roster, and refetching the catalog per question
    would be the whole cost of the page.
    """

    def __init__(self, client: SleeperNBASource, season: str | None = None) -> None:
        self.client = client
        self._season = season
        self._logs: dict[str, list[NBAGameLog]] | None = None
        self._season_logs: dict[str, list[NBAGameLog]] | None = None
        self._by_name: NameIndex[str] | None = None
        self._catalog: dict[str, PlayerMeta] | None = None

    def get_player_stats(self, full_name: str) -> PlayerStats | None:
        """A player's last 5, 10 and 15 games, or nothing where there are none.

        A fixed window is reported only once enough games exist to fill it:
        five games averaged into a "last fifteen" is a different number wearing
        the same label. `recent` is the widest run there is — the last fifteen,
        or every game while fewer — once there are `MIN_FORM_GAMES`, and says
        how many it averages, so a player twelve games in is not left blank.
        """
        player_id = self._name_index().lookup(full_name)
        if player_id is None:
            return None
        games = self._game_logs().get(player_id)
        if not games:
            return None

        stats = PlayerStats()
        for count, window in WINDOWS.items():
            if len(games) >= count:
                stats[window] = nine_cat(games[:count])
        if len(games) >= MIN_FORM_GAMES:
            run = games[:RECENT_GAMES]
            stats["recent"] = RecentForm(games=len(run), line=nine_cat(run))
            stats["minutes"] = tuple(game.minutes for game in run)
        if len(games) > ROLE_GAMES:
            stats["role"] = role(games)
        if len(games) >= ROLE_GAMES:
            stats["run"] = tuple(nine_cat([game]) for game in games[:ROLE_GAMES])
        return stats or None

    def box_scores(self) -> BoxScores:
        """Every game in the window, by player, and who each player is; empty where they would not load."""
        return BoxScores(logs=self._game_logs(), players=self._players(), index=self._name_index())

    def recent_games(self, full_name: str) -> list[NBAGameLog]:
        """A player's last fifteen games, newest first, box score by box score — the run his form averages.

        None where the catalog cannot place his name: an unmatched player
        carries no games rather than borrowing someone else's.
        """
        return self.games(full_name)[:RECENT_GAMES]

    def games(self, full_name: str) -> list[NBAGameLog]:
        """Every game of a player's in the form window, newest first: his game log.

        None where the catalog cannot place his name, for the reason `recent_games` gives.
        """
        player_id = self._name_index().lookup(full_name)
        if player_id is None:
            return []
        return self._game_logs().get(player_id, [])

    def games_before(self, full_name: str, day: date) -> list[NBAGameLog]:
        """A player's last fifteen games of the season before `day`, newest first: the run his form averaged then,
        which a week replayed after the fact draws him from. The whole season's box scores are read once, when
        first asked; none for a name the catalog cannot place.

        Raises:
            SleeperAPIError: the season's games would not load — a replay drawn from some weeks of them would
                read a player's run as it never stood.
        """
        season = self._season_games()
        player_id = self._name_index().lookup(full_name)
        if player_id is None:
            return []
        cut = day.isoformat()
        return [g for g in season.get(player_id, []) if g.date < cut][:RECENT_GAMES]

    def profile(self, full_name: str) -> PlayerMeta | None:
        """Who a player is in Sleeper's catalog, or None where his name places nobody, or two."""
        player_id = self._name_index().lookup(full_name)
        return self._players().get(player_id) if player_id else None

    def season(self, full_name: str, season: str) -> NBASeason | None:
        """A player's totals over one season, read only when asked: one request a season, shared by every player.

        Raises:
            SleeperAPIError: the season would not load.
        """
        player_id = self._name_index().lookup(full_name)
        return self.client.get_nba_season(season).get(player_id) if player_id else None

    def season_totals(self, season: str) -> Mapping[str, NBASeason]:
        """Every player's totals over one season, by Sleeper's id: the request `season` reads, shared.

        Raises:
            SleeperAPIError: the season would not load.
        """
        return self.client.get_nba_season(season)

    # ── loading, once ───────────────────────────────────────────────

    def _game_logs(self) -> dict[str, list[NBAGameLog]]:
        if self._logs is None:
            try:
                season, weeks = self._form_window()
                self._logs = self.client.get_nba_game_logs(season, weeks) if weeks else {}
            except SleeperAPIError as e:
                # Form is enrichment: a report without it is thinner, not wrong.
                logger.warning(f"Continuing without recent form: {e}")
                self._logs = {}
        return self._logs

    def _season_games(self) -> dict[str, list[NBAGameLog]]:
        """Every game of the season so far, by player, newest first; each of its weeks read once, through the
        client's cache."""
        if self._season_logs is None:
            if self._season is not None:
                season, last = self._season, SEASON_WEEKS
            else:
                state = self.client.get_nba_state()
                season, last = state.season, max(state.week, 1)
            self._season_logs = self.client.get_nba_game_logs(season, list(range(1, last + 1)))
        return self._season_logs

    def _form_window(self) -> tuple[str, list[int]]:
        """Which season and weeks the last fifteen games could be in.

        Between seasons the last games a player played are last season's, and
        that is exactly what "their last ten" means to somebody drafting in
        October — so the window reaches back rather than reporting nothing.
        """
        if self._season is not None:
            return self._season, list(range(1, SEASON_WEEKS + 1))

        state = self.client.get_nba_state()
        if state.week >= 1:
            return state.season, list(range(max(1, state.week - FORM_WEEKS + 1), state.week + 1))
        previous = str(int(state.season) - 1)
        return previous, list(range(SEASON_WEEKS - FORM_WEEKS + 1, SEASON_WEEKS + 1))

    def _players(self) -> dict[str, PlayerMeta]:
        if self._catalog is None:
            try:
                self._catalog = self.client.get_nba_players()
            except SleeperAPIError as e:
                logger.warning(f"Continuing without the basketball catalog: {e}")
                self._catalog = {}
        return self._catalog

    def _name_index(self) -> NameIndex[str]:
        if self._by_name is None:
            index: NameIndex[str] = NameIndex()
            for player_id, meta in self._players().items():
                if name := meta.name:
                    index.add(name, player_id)
            self._by_name = index
        return self._by_name
