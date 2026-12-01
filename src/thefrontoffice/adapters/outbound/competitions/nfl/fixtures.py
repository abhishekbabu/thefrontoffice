"""A club's games from this week through the league's final, each with how its opponent defends a position.

What a defense, a kicker or a stash is picked for in December is the playoff
weeks, not this one. The figure for each opponent is that club's own season
record against the position (`evidence.allowed`), never one read off whoever
plays it this week, so a club on bye this week still has one.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean

from thefrontoffice.adapters.outbound.competitions.matchups import Matchup, matchup_factor
from thefrontoffice.adapters.outbound.competitions.nfl.model import Game, by_club
from thefrontoffice.adapters.outbound.competitions.nfl.rules import playoff_round, season_end
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week


@dataclass(frozen=True)
class Fixture:
    """One week of a club's schedule, against a position: whom it plays, where, and how soft that is."""

    week: int
    opponent: str
    """Empty on a bye."""

    home: bool
    playoffs: bool
    """Whether the week is one of the league's fantasy playoff weeks."""

    matchup: Matchup | None
    """The opponent's record against the position; None on a bye, or before it has played."""

    @property
    def versus(self) -> str:
        """'vs MIA' at home, '@ MIA' away, 'bye'."""
        if not self.opponent:
            return "bye"
        return f"{'vs' if self.home else '@'} {self.opponent}"


class Fixtures:
    """Every club's weeks left, read once per request: a free-agent page asks it of thousands of players."""

    def __init__(self, state: Week, schedule: Mapping[int, Sequence[Game]]):
        self.state = state
        # A week the season's file lists no games for is not one to call a bye.
        self.weeks = {
            week: by_club(games)
            for week in range(state.week, season_end(state.league) + 1)
            if (games := schedule.get(week))
        }

    def of(self, team: str, position: str) -> list[Fixture]:
        """The club's weeks from this one through the final, soonest first; none for a player on no club."""
        if not team:
            return []
        found = []
        for week, clubs in self.weeks.items():
            game = clubs.get(team)
            opponent = "" if game is None else game.away if game.home == team else game.home
            found.append(
                Fixture(
                    week=week,
                    opponent=opponent,
                    home=game is not None and game.home == team,
                    playoffs=bool(playoff_round(self.state.league, week)),
                    matchup=self.state.evidence.allowed.get((opponent, position)) if opponent else None,
                )
            )
        return found

    def playoffs(self, team: str, position: str) -> list[Fixture]:
        """The club's fantasy playoff weeks still to play."""
        return [f for f in self.of(team, position) if f.playoffs]


def outlook(fixtures: Sequence[Fixture]) -> float | None:
    """How kind these weeks are, as the mean of each one's `matchup_factor`: a bye counts nought, being a week
    with no points at all, and a game against a defense with no record yet counts even. None for no weeks."""
    if not fixtures:
        return None
    return fmean(0.0 if not f.opponent else matchup_factor(f.matchup) for f in fixtures)
