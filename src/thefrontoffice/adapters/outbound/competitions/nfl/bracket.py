"""Who plays whom in a playoff week, from the league's bracket rather than its weekly matchups.

Sleeper keeps the regular season's schedule in a playoff week's matchups for
every team, in the bracket or not, so the pairing there is no opponent: the
bracket is (`brackets.spot`). Each week's matchups are re-paired from it before
anything reads an opponent — the week, the season's rows, the forecast, the
grid — so none of them can name the schedule's. A round of two weeks is scored
over both (`carried`).
"""

import logging
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions import brackets
from thefrontoffice.adapters.outbound.competitions.brackets import Bracket, Spot
from thefrontoffice.adapters.outbound.competitions.nfl.model import LeagueRules, Matchup, NFLSource
from thefrontoffice.adapters.outbound.competitions.nfl.rules import bracket_round, playoff_round
from thefrontoffice.domain.errors import PlatformError
from thefrontoffice.domain.models import BracketSpot

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Paired:
    """One team's side of a playoff week, paired as the bracket pairs it: the week's own lineup and points."""

    entry: Matchup
    matchup_id: int | None

    @property
    def roster_id(self) -> int:
        return self.entry.roster_id

    @property
    def points(self) -> float:
        return self.entry.points

    @property
    def starters(self) -> Sequence[str]:
        return self.entry.starters

    @property
    def players_points(self) -> Mapping[str, float]:
        return self.entry.players_points


def read(client: NFLSource, league_id: str) -> Bracket | None:
    """The league's bracket; None where it will not load, which pairs nobody in a playoff week."""
    try:
        return client.get_bracket(league_id)
    except PlatformError as e:
        logger.warning(f"Pairing nobody in the playoff weeks: the bracket would not load: {e}")
        return None


def spot(rules: LeagueRules, bracket: Bracket | None, team: int, week: int) -> Spot | None:
    """Where `team` stands in `week`'s round; None outside the playoffs, and where the bracket would not load or is
    not drawn yet — nobody's opponent is known then, and nobody is out."""
    at = bracket_round(rules, week)
    if at is None or bracket is None or not (bracket.winners or bracket.losers):
        return None
    return brackets.spot(bracket, team, at[0])


def paired(matchups: Sequence[Matchup], rules: LeagueRules, bracket: Bracket | None, week: int) -> list[Matchup]:
    """The week's matchups, paired by the bracket in a playoff week and as published in any other.

    A team the bracket gives no settled opponent this round — a bye, a match
    still waiting on another, out — plays nobody, whomever the schedule names.
    """
    if bracket_round(rules, week) is None:
        return list(matchups)
    paired_as: list[Matchup] = []
    for entry in matchups:
        found = spot(rules, bracket, entry.roster_id, week)
        paired_as.append(Paired(entry, found.match if found and found.standing == "playing" else None))
    return paired_as


def earlier_weeks(rules: LeagueRules, week: int) -> list[int]:
    """The weeks of `week`'s playoff round before it: none in a round's first week, or outside the playoffs."""
    at = bracket_round(rules, week)
    return list(range(week - at[1] + 1, week)) if at else []


def carried(client: NFLSource, rules: LeagueRules, week: int) -> Mapping[int, float]:
    """What each team scored in the round's earlier weeks (`earlier_weeks`): a round of two weeks is won on its
    total. Empty in a round's first week, and where an earlier week will not load."""
    earlier = earlier_weeks(rules, week)
    if not earlier:
        return {}
    found = client.get_matchups_bulk(rules.league_id, earlier)
    if found.failures:
        logger.warning(f"Scoring week {week} alone: weeks {sorted(found.failures)} of its round would not load")
        return {}
    return summed(found.values[w] for w in earlier)


def summed(weeks: Iterable[Sequence[Matchup]]) -> dict[int, float]:
    """Each team's points over these weeks, by roster."""
    totals: dict[int, float] = {}
    for each in weeks:
        for entry in each:
            totals[entry.roster_id] = totals.get(entry.roster_id, 0.0) + entry.points
    return totals


def described(rules: LeagueRules, found: Spot | None, week: int, name: Mapping[int, str]) -> BracketSpot | None:
    """Where you stand in a playoff week, as the page says it; None outside the playoffs."""
    round_name = playoff_round(rules, week)
    if found is None or not round_name:
        return None
    return BracketSpot(
        round=round_name,
        standing=found.standing,
        consolation=found.consolation,
        note=_note(found, name),
    )


def _note(found: Spot, name: Mapping[int, str]) -> str:
    """What the round holds besides an opponent's name: 'Bye', 'Winner of A vs B', '5th-place game', 'TBD' while a
    match of your own decides where you play; empty for a match for the title with its opponent settled."""
    if found.standing == "bye":
        return "Bye"
    if found.standing == "out":
        return "Out"
    if found.standing == "pending":
        return "TBD"
    if found.standing == "awaiting":
        which = "Winner" if found.feed_won else "Loser"
        sides = " vs ".join(name.get(team, f"Roster {team}") for team in found.candidates)
        return f"{which} of {sides}" if sides else f"{which} of an earlier match"
    if found.place and found.place > 1:
        return f"{found.place}{'rd' if found.place % 10 == 3 and found.place % 100 != 13 else 'th'}-place game"
    return "Consolation" if found.consolation else ""
