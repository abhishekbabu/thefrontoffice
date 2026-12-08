"""Whether a club has anything left to play for in a week near the regular season's end, so may rest its starters.

A club that has settled its playoff seed before a week has no record to protect
that week, and may sit the starters it most needs in January — more often the
later the week. The fantasy final is played in those weeks, and the back behind
a rested starter is who scores them (`backups`).

Kept deliberately simple, from ESPN's standings and the schedule:

- A seed is settled before a week where the club next below it in its
  conference can no longer catch it with the games it has left, and the club
  can no longer catch the one above it. A tie is not settled: the tiebreakers
  are not read.
- Each club's games until then are won at its own rate, read from its record
  beside `PRIOR_GAMES` of .500 — an 11-1 start is not a .917 side — and the two
  clubs' games are independent. Only the clubs either side of it are read, not
  the whole conference.
- ESPN's '*' (the conference's first seed clinched) settles it outright; a club
  outside the playoff seeds (`PLAYOFF_SEEDS`) rests nobody for them.

What a settled club does with the week is `REST_IF_SETTLED`.
"""

from dataclasses import dataclass
from math import comb

from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.platforms.espn.types import Standing

GAMES = 17
"""Each club's regular-season games."""

PLAYOFF_SEEDS = 7
"""The seeds in each conference that make the playoffs."""

PRIOR_GAMES = 4
"""Games of .500 a record is read beside, so a dozen games say less than their own win rate."""

TOP_SEED = "*"
"""ESPN's code for a club that has clinched its conference's first seed."""

REST_IF_SETTLED = {16: 0.1, 17: 0.3, 18: 0.6}
"""The chance a club whose seed is settled before a week sits its starters that week, by week. Modest: a settled
club most often rests them in week 18 alone, sometimes in 17, rarely before."""


@dataclass(frozen=True)
class Settling:
    """How settled a club's seed is before a week, and against whom."""

    club: Standing
    chaser: Standing | None
    """The club next below it, the one that would catch it; None for the last seed listed."""
    settled: float
    """The chance its seed is settled before the week: 0 to 1."""

    def describe(self) -> str:
        """'SF 11-1, seed nearly locked', or 'SF 11-1, 1 game up on CHI'."""
        record = f"{self.club.wins}-{self.club.losses}" + (f"-{self.club.ties}" if self.club.ties else "")
        if self.settled >= 0.99:
            return f"{self.club.club} {record}, seed locked"
        if self.settled >= 0.8:
            return f"{self.club.club} {record}, seed nearly locked"
        if self.chaser is None:
            return f"{self.club.club} {record}"
        up = _wins(self.club) - _wins(self.chaser)
        games = f"{up:g} game" + ("" if up == 1 else "s")
        return f"{self.club.club} {record}, {games} up on {self.chaser.club}"


def settling(state: Week, club: str, week: int) -> Settling | None:
    """How settled `club`'s seed is going into `week`; None where it has no standing or no playoff seed."""
    found = state.standings.get(club)
    if found is None or not 0 < found.seed <= PLAYOFF_SEEDS:
        return None
    peers = {s.seed: s for s in state.standings.values() if s.conference == found.conference and s.seed}
    below, above = peers.get(found.seed + 1), peers.get(found.seed - 1)
    if found.clincher == TOP_SEED:
        return Settling(found, below, 1.0)
    chance = 1.0
    if below is not None:
        chance *= _out_of_reach(state, found, below, week)
    if above is not None:
        chance *= _out_of_reach(state, above, found, week)
    return Settling(found, below, chance)


def rest(state: Week, club: str, week: int) -> float:
    """The chance `club` sits its starters in `week` for a seed already settled: nought in a week before 16."""
    chance = REST_IF_SETTLED.get(week, 0.0)
    if not chance:
        return 0.0
    found = settling(state, club, week)
    return 0.0 if found is None else found.settled * chance


def _out_of_reach(state: Week, ahead: Standing, behind: Standing, week: int) -> float:
    """The chance `behind` cannot catch `ahead` once `week` comes: `ahead`'s lead then is more than `behind` can make
    up in its games left from it."""
    first, second = _games_before(state, ahead, week), _games_before(state, behind, week)
    reach = 2 * _left_from(state, behind, week)
    lead = round(2 * (_wins(ahead) - _wins(behind)))  # In half-games, so a tie counts.
    p, q = _rate(ahead), _rate(behind)
    return sum(
        _binomial(first, p, gained) * _binomial(second, q, closed)
        for gained in range(first + 1)
        for closed in range(second + 1)
        if lead + 2 * (gained - closed) > reach
    )


def _wins(club: Standing) -> float:
    return club.wins + club.ties / 2


def _rate(club: Standing) -> float:
    """How often it wins: its record beside `PRIOR_GAMES` of .500."""
    return (_wins(club) + PRIOR_GAMES / 2) / (club.wins + club.losses + club.ties + PRIOR_GAMES)


def _left_from(state: Week, club: Standing, week: int) -> int:
    """Its games in `week` and after it."""
    return sum(1 for at in state.fixtures.get(club.club, {}) if at >= week)


def _games_before(state: Week, club: Standing, week: int) -> int:
    """Its games still to play before `week`: those not yet played, less those from `week` on."""
    played = club.wins + club.losses + club.ties
    return max(0, GAMES - played - _left_from(state, club, week))


def _binomial(n: int, p: float, k: int) -> float:
    return comb(n, k) * p**k * (1 - p) ** (n - k)
