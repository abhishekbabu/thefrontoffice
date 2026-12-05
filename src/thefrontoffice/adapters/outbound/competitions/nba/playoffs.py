"""A basketball player's fantasy playoff weeks: his club's games in each, each weighed by how soft its opponent is.

A week is won on games played, so a club with four games in a playoff week is
worth more than one with two, whatever the matchup; the opponent's record
against his position (`defense.allowed`) moves each game a tenth at most
(`matchup_factor`). The usual run is the median club's games over the same
weeks, so 1 is an ordinary schedule.
"""

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions import playoffs
from thefrontoffice.adapters.outbound.competitions.matchups import Matchup, matchup_factor
from thefrontoffice.adapters.outbound.platforms.sleeper.types import ScheduledGame
from thefrontoffice.domain.models import PlayoffPeriod, PlayoffRun


@dataclass(frozen=True)
class PlayoffWeek:
    """One fantasy playoff week still to play, and the real games inside it."""

    week: int
    games: Sequence[ScheduledGame]


@dataclass(frozen=True)
class Placed:
    """One player as his run is read: his club, and his position as the defenses' records are kept."""

    player_id: str
    club: str
    position: str = ""


def runs(
    weeks: Sequence[PlayoffWeek], players: Sequence[Placed], allowed: Mapping[tuple[str, str], Matchup]
) -> dict[str, PlayoffRun]:
    """Each player's run over `weeks` (`competitions.playoffs.run`), by id; none for a player on no club."""
    if not weeks:
        return {}
    clubs = {club for w in weeks for g in w.games for club in (g.home.upper(), g.away.upper())}
    usual = statistics.median(sum(len(_opponents(c, w)) for w in weeks) for c in clubs) if clubs else 0.0
    out = {}
    for player in players:
        if not player.club:
            continue
        club = player.club.upper()
        faced = {w.week: _opponents(club, w) for w in weeks}
        periods = [
            PlayoffPeriod(label=f"W{w.week}", games=len(faced[w.week]), detail=_games(len(faced[w.week])))
            for w in weeks
        ]
        softness = [
            matchup_factor(allowed.get((opponent, player.position))) for w in weeks for opponent in faced[w.week]
        ]
        games = len(softness)
        if found := playoffs.run(periods, softness, float(usual), f"{_games(games)} · usual {usual:g}"):
            out[player.player_id] = found
    return out


def _opponents(club: str, week: PlayoffWeek) -> list[str]:
    """Whom `club` plays inside the week, one per game."""
    found = []
    for game in week.games:
        home, away = game.home.upper(), game.away.upper()
        if club == home:
            found.append(away)
        elif club == away:
            found.append(home)
    return found


def _games(count: int) -> str:
    return f"{count} game" if count == 1 else f"{count} games"
