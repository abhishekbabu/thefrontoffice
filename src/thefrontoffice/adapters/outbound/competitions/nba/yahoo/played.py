"""A finished week rebuilt as it stood before it began, for replaying it (`ForecastProvider.played_matchups`).

As it stood: each roster as Yahoo had it slotted on the week's first day
(`YahooSource.day_rosters`), each player drawn from his last fifteen games
before it (`FormSource.games_before`), over the week's whole schedule, with
nothing on the board. Yahoo's dated roster carries a player's status now, not
that day's, so who was ruled out is read from the app's own record of the day
(`day.recorded`), and nobody is where none was kept; ESPN's return dates are
today's, so none is read. How it ended is Yahoo's settled score.
"""

from collections.abc import Sequence
from dataclasses import replace

from thefrontoffice.adapters.outbound.competitions.nba import week as nba_week
from thefrontoffice.adapters.outbound.competitions.nba.model import LeagueCategory
from thefrontoffice.adapters.outbound.competitions.nba.rules import amount
from thefrontoffice.adapters.outbound.platforms.yahoo.types import MatchupSide, Pairing
from thefrontoffice.domain.models import LEAD


def yours_first(found: Pairing, mine: str) -> Pairing:
    """`found` from your side where you play in it; as the scoreboard lists it otherwise."""
    return replace(found, mine=found.opponent, opponent=found.mine) if found.opponent.team_key == mine else found


def unplayed(found: Pairing) -> Pairing:
    """`found` as it stood before its first game: each side's team, nothing on the board."""
    return replace(found, mine=_empty(found.mine), opponent=_empty(found.opponent))


def _empty(side: MatchupSide) -> MatchupSide:
    return MatchupSide(team_key=side.team_key, name=side.name, points="0", stats={})


def ended(found: Pairing, scored: Sequence[LeagueCategory], by_points: bool) -> tuple[float, float, dict[str, float]]:
    """How a settled week ended, from its first side: each side's points, or categories won — a category each side
    has a figure in, by who leads it (`week.categories`) — and each category's result by the league's name."""
    if by_points:
        return amount(found.mine.points), amount(found.opponent.points), {}
    results = {
        line.name: LEAD[line.lead]
        for line in nba_week.categories(scored, found.mine.stats, found.opponent.stats)
        if line.lead is not None
    }
    won = sum(result == 1.0 for result in results.values())
    lost = sum(result == 0.0 for result in results.values())
    return float(won), float(lost), results
