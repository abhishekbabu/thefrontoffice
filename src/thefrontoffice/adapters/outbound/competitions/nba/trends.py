"""Basketball's usage trends: minutes and usage over a player's last five games, beside his season.

The two the drawer already shows (`drawer._trend`), read for a whole board at once off the box scores the form
window holds. His season is Sleeper's totals for it, so a player back from a month out is set beside what he did
before rather than beside the window's few games.
"""

from collections.abc import Iterable, Mapping, Sequence

from thefrontoffice.adapters.outbound.competitions.nba.form import ROLE_GAMES, BoxScores
from thefrontoffice.adapters.outbound.competitions.nba.model import Player
from thefrontoffice.adapters.outbound.competitions.nba.rules import plays_ended
from thefrontoffice.adapters.outbound.competitions.nba.teammates import usage
from thefrontoffice.adapters.outbound.competitions.trends import mean
from thefrontoffice.adapters.outbound.platforms.sleeper.types import NBAGameLog, NBASeason
from thefrontoffice.domain.models import Holder, Opportunity, UsageTrend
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

STARTERS = 5
"""A lineup's starters: the five of a club's players who played the most of a game's first quarter."""


def starters(scores: BoxScores) -> dict[tuple[str, str], float]:
    """The least first-quarter seconds a starter played in each club's game, by (club, date): its fifth-most. A game
    nobody's first quarter was counted in has none, and nobody started it as far as the box score says."""
    played: dict[tuple[str, str], list[float]] = {}
    for logs in scores.logs.values():
        for g in logs:
            if g.opening > 0:
                played.setdefault((g.team, g.date), []).append(g.opening)
    return {game: sorted(seconds, reverse=True)[:STARTERS][-1] for game, seconds in played.items()}


def started(games: Sequence[NBAGameLog], cutoff: Mapping[tuple[str, str], float]) -> list[bool]:
    """Whether he started each of `games` (newest first), oldest first: among his club's five longest first quarters."""
    return [g.opening > 0 and g.opening >= cutoff.get((g.team, g.date), float("inf")) for g in reversed(games)]


def read(
    players: Iterable[tuple[Player, Holder]], scores: BoxScores, season: Mapping[str, NBASeason]
) -> list[UsageTrend]:
    """Each of `players` the box scores place and who has played `FEWEST` games of the window, with who holds him.

    `season` is this season's totals by Sleeper's id; a player it lacks is set beside every game of the window."""
    found = []
    cutoff = starters(scores)
    for player, held in players:
        sleeper_id = scores.index.lookup(player.name)
        games = scores.logs.get(sleeper_id, ()) if sleeper_id else ()
        if len(games) < FEWEST:
            continue
        recent = games[:ROLE_GAMES]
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
                starts=started(games, cutoff),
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
