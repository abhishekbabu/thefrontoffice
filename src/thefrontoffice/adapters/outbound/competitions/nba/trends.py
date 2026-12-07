"""Basketball's usage trends: minutes and usage over a player's last five games, beside his season.

The two the drawer already shows (`drawer._trend`), read for a whole board at once off the box scores the form
window holds. His season is Sleeper's totals for it, so a player back from a month out is set beside what he did
before rather than beside the window's few games.

Who started is ESPN's box score (`ESPNSource.get_lineups`), joined by his name within his club's game. Where a game
has none, or names him once too often to say, the start is read off Sleeper's first-quarter seconds instead, and the
row says it was inferred.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date

from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.names import NameIndex, normalize_name
from thefrontoffice.adapters.outbound.competitions.nba.clubs import espn_club
from thefrontoffice.adapters.outbound.competitions.nba.form import ROLE_GAMES, BoxScores
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import plays_ended
from thefrontoffice.adapters.outbound.competitions.nba.teammates import usage
from thefrontoffice.adapters.outbound.competitions.trends import mean
from thefrontoffice.adapters.outbound.platforms.espn.types import Lineup
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, NBASeason
from thefrontoffice.domain.models import Holder, Opportunity, StartSource, UsageTrend
from thefrontoffice.domain.models.trends import opportunity, trend

RECENT = f"last {ROLE_GAMES} games"
SEASON = "season"

RUN = 10
"""Games a row's sparkline draws: two of the recent runs, so the jump shows against what came before it."""

MINUTES_STEP = 4.0
"""The least change in minutes a game that is a role, not a rotation's noise: a quarter's worth of a quarter."""

USAGE_STEP = 2.0
"""The least change in plays a game ended (FGA + 0.44×FTA + TO): two more shots a night."""

MINUTES_LEAST, USAGE_LEAST = 20.0, 8.0
"""The least minutes, and plays ended, a game that are a role worth adding: a rotation player's, not a garbage-time
call-up's."""

FEWEST = 2
"""Games he must have in the window to be read at all: one game is a night."""

STARTS = RUN
"""Games his starts are read over, newest: the sparkline's, which is as far back as a box score is fetched for."""

STARTERS = 5
"""A lineup's starters: the five of a club's players who played the most of a game's first quarter, where no box
score names them."""

Lineups = Mapping[tuple[str, str], NameIndex[bool]]
"""Whether each player who got on the floor started, by (ESPN's club, ISO date) and then his name."""


def days(scores: BoxScores) -> set[date]:
    """The days of every player's last `STARTS` games: the ones a box score is wanted for."""
    return {day for logs in scores.logs.values() for g in logs[:STARTS] if (day := parse_day(g.date)) is not None}


def lineups(found: Iterable[Lineup]) -> dict[tuple[str, str], NameIndex[bool]]:
    """Each box score's starts by club and day, indexed by name. A name a lineup lists twice is left out: it is
    neither player's, and his start is then inferred."""
    indexed: dict[tuple[str, str], NameIndex[bool]] = {}
    for lineup in found:
        twice = {n for n, count in Counter(normalize_name(name) for name in lineup.started).items() if count > 1}
        index = indexed.setdefault((lineup.club, lineup.day.isoformat()), NameIndex())
        for name, started in lineup.started.items():
            if normalize_name(name) not in twice:
                index.add(name, started)
    return indexed


def starters(scores: BoxScores) -> dict[tuple[str, str], float]:
    """The least first-quarter seconds a starter played in each club's game, by (club, date): its fifth-most. A game
    nobody's first quarter was counted in has none, and nobody started it as far as the box score says."""
    played: dict[tuple[str, str], list[float]] = {}
    for logs in scores.logs.values():
        for g in logs:
            if g.opening > 0:
                played.setdefault((g.team, g.date), []).append(g.opening)
    return {game: sorted(seconds, reverse=True)[:STARTERS][-1] for game, seconds in played.items()}


def started(
    name: str, games: Sequence[NBAGameLog], reported: Lineups, cutoff: Mapping[tuple[str, str], float]
) -> tuple[list[bool], StartSource]:
    """Whether he started each of his last `STARTS` games (`games` newest first), oldest first, and where that came
    from: his club's box score, else among its five longest first quarters, which makes the whole run inferred."""
    found: list[bool] = []
    source: StartSource = "reported"
    for g in reversed(games[:STARTS]):
        index = reported.get((espn_club(g.team), g.date))
        flag = index.lookup(name) if index is not None else None
        if flag is None:
            flag, source = g.opening > 0 and g.opening >= cutoff.get((g.team, g.date), float("inf")), "inferred"
        found.append(flag)
    return found, source


def read(
    players: Iterable[tuple[Player, Holder]],
    scores: BoxScores,
    season: Mapping[str, NBASeason],
    reported: Lineups,
) -> list[UsageTrend]:
    """Each of `players` the box scores place and who has played `FEWEST` games of the window, with who holds him.

    `season` is this season's totals by Sleeper's id; a player it lacks is set beside every game of the window.
    `reported` is who started each game ESPN's box score was read for (`lineups`)."""
    found = []
    cutoff = starters(scores)
    for player, held in players:
        sleeper_id = scores.index.lookup(player.name)
        games = scores.logs.get(sleeper_id, ()) if sleeper_id else ()
        if len(games) < FEWEST:
            continue
        recent = games[:ROLE_GAMES]
        starts, source = started(player.name, games, reported, cutoff)
        found.append(
            trend(
                player_id=player.player_key,
                name=player.name,
                position=player.position,
                team=player.team.upper(),
                status=player.status,
                held=held,
                games=len(recent),
                measures=measures(games, season.get(sleeper_id or "")),
                starts=starts,
                start_source=source,
            )
        )
    return found


def measures(games: Sequence[NBAGameLog], totals: NBASeason | None) -> list[Opportunity]:
    """His minutes and usage over his last `ROLE_GAMES` of `games` (newest first) beside his season's."""
    recent, run = games[:ROLE_GAMES], list(reversed(games[:RUN]))
    if totals is not None and totals.games:
        minutes = totals.minutes / totals.games
        plays = plays_ended(lambda stat: totals.totals.get(stat, 0.0)) / totals.games
    else:
        minutes, plays = mean([g.minutes for g in games]), usage(games)
    return [
        opportunity(
            "Min",
            mean([g.minutes for g in recent]),
            minutes,
            step=MINUTES_STEP,
            least=MINUTES_LEAST,
            run=[g.minutes for g in run],
        ),
        opportunity("Usg", usage(recent), plays, step=USAGE_STEP, least=USAGE_LEAST, run=[usage([g]) for g in run]),
    ]
