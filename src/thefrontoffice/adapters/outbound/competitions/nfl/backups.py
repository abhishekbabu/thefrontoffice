"""What a back behind his club's first back adds in the fantasy playoffs: his own work, and the weeks the first misses.

In the regular season a stash is held for the chance the back ahead gets hurt
(`handcuffs.stashed`). In the playoffs that chance is a few weeks long, so it is
counted rather than held: over each week your season still counts for, this one
through `Week.last_week`,

    worth = P(the first back misses it) × what he scores as the lead back
          + (1 − P) × what he scores in his own role,

averaged over those weeks, nought in a week he does not play — the same figure
`worth.playoff_worth` gives anyone else, plus the insurance. It loses to a
clearly better contributor and beats a player who adds nothing.

The chance the first back misses a week is one less the chance he plays it
through each of:

- his designation now: ruled out this week, or carrying `IN_DOUBT_MISSES`'s;
  out of a game ESPN's estimated return falls after; with no estimate, out of
  every week left on a long ruling (`rules.long_term`), and of this one alone
  on a plain Out;
- an injury in that week's game: `INJURY_RATE` for his position, more for a
  back of `OLDER_FROM` or more and for a workhorse (`handcuffs.WORKHORSE`);
- a rest: his club having settled its seed before that week (`seeding.rest`).

What he scores as the lead back is his own points a game in the games he had
the work — `FILL_IN_SHARE` of the snaps or more — or, never having had it, the
first back's points a game times `BACKUP_DISCOUNT`; never less than his own role.
"""

from dataclasses import dataclass

from thefrontoffice.adapters.outbound.competitions.dates import parse_day
from thefrontoffice.adapters.outbound.competitions.nfl import seeding
from thefrontoffice.adapters.outbound.competitions.nfl.handcuffs import WORKHORSE, understudies
from thefrontoffice.adapters.outbound.competitions.nfl.model import PlayerInfo, Projection
from thefrontoffice.adapters.outbound.competitions.nfl.rules import long_term, ruled_out
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.competitions.nfl.worth import plays, projected_ahead, usage, worth
from thefrontoffice.adapters.outbound.competitions.teammates import surname

INJURY_RATE = {"RB": 0.05, "WR": 0.04, "TE": 0.04, "QB": 0.03}
"""The chance a healthy starter misses a given week to an injury, by position: a back misses two or three games of
a seventeen most seasons, a passer fewer."""
OLDER_FROM = 28
"""The age from which a back breaks down more often."""
OLDER_ADDS = 0.01
WORKLOAD_ADDS = 0.01
"""What a workhorse's share of the snaps adds a week: the hits come with the touches."""

IN_DOUBT_MISSES = {"Q": 0.25, "QUESTIONABLE": 0.25, "D": 0.75, "DOUBTFUL": 0.75}
"""The chance a designation this week ends in the inactives: most questionable players play, most doubtful ones don't."""

FILL_IN_SHARE = 0.4
"""The snap share from which a backup's game is one he had the work in."""
BACKUP_DISCOUNT = 0.6
"""How much of the first back's points a game a backup who has never had the work scores with it: a backup is a
backup for a reason, and the club spreads some of it around."""


@dataclass(frozen=True)
class Miss:
    """The chance the first back misses one week, and how much of it is a rest."""

    week: int
    chance: float
    rest: float


@dataclass(frozen=True)
class Backup:
    """A back behind his club's first back, weighed over the weeks your season still counts for."""

    starter: PlayerInfo
    lead: float
    """His points a game as the lead back."""
    misses: tuple[Miss, ...]
    worth: float
    """What he adds a week over those weeks: the figure the drop weighs him by."""
    settling: seeding.Settling | None
    """How settled the first back's club's seed is going into the week it is likeliest to rest him."""

    def note(self) -> str:
        """'McCaffrey rest risk wk 17: SF 11-1, 1 game up on CHI', or 'McCaffrey out 21% a week'."""
        rested = max(self.misses, key=lambda m: m.rest, default=None)
        name = surname(self.starter.name)
        if rested is not None and rested.rest > 0 and self.settling is not None:
            return f"{name} rest risk wk {rested.week}: {self.settling.describe()}"
        average = sum(m.chance for m in self.misses) / len(self.misses) if self.misses else 0.0
        return f"{name} out {average:.0%} a week"


def backup(state: Week, player: Projection) -> Backup | None:
    """His worth as a backup over the weeks left; None for anyone not next behind his club's first back, or with
    nothing to read what he scores as the lead back from."""
    ahead = understudies(state.players, [player.player_id]).get(player.player_id)
    if ahead is None:
        return None
    lead = lead_back(state, player.player_id, ahead)
    if lead is None:
        return None
    weeks = range(state.week, state.last_week + 1)
    misses = tuple(_miss(state, ahead, week) for week in weeks)
    rate = projected_ahead(state, player)
    projected = state.projected_weeks.get(player.player_id, ())
    total = 0.0
    for miss in misses:
        if miss.week == state.week:
            own = (worth(state, player) or 0.0) if plays(state, player) else None
        else:
            own = (rate or 0.0) * usage(state, player.player_id) if miss.week in projected else None
        if own is not None:
            total += miss.chance * max(lead, own) + (1 - miss.chance) * own
    rested = max(misses, key=lambda m: m.rest, default=None)
    settled = seeding.settling(state, ahead.team, rested.week) if rested and rested.rest > 0 else None
    return Backup(ahead, lead, misses, total / max(1, len(weeks)), settled)


def lead_back(state: Week, player_id: str, ahead: PlayerInfo) -> float | None:
    """His points a game in the games he had the work, or `BACKUP_DISCOUNT` of the first back's; None knowing neither."""
    games = [
        game.points
        for game in state.evidence.appearances.get(player_id, ())
        if game.snap_share is not None and game.snap_share >= FILL_IN_SHARE
    ]
    if games:
        return sum(games) / len(games)
    role = state.evidence.roles.get(ahead.player_id)
    return None if role is None else role.points * BACKUP_DISCOUNT


def _miss(state: Week, starter: PlayerInfo, week: int) -> Miss:
    """The chance he misses `week`: his designation, an injury in the game, or a rest."""
    ruled = _ruled(state, starter, week)
    rest = seeding.rest(state, starter.team, week)
    plays_it = (1 - ruled) * (1 - _injury(state, starter)) * (1 - rest)
    return Miss(week, 1 - plays_it, rest)


def _ruled(state: Week, starter: PlayerInfo, week: int) -> float:
    """The chance his designation keeps him out of `week`."""
    status = starter.injury_status.upper()
    returns = state.injuries.returns(starter.player_id)
    day = parse_day(state.fixtures.get(starter.team, {}).get(week, ""))
    if returns is not None and day is not None:
        return 1.0 if day < returns else 0.0
    if week == state.week:
        return 1.0 if ruled_out(status) else IN_DOUBT_MISSES.get(status, 0.0)
    return 1.0 if long_term(status) else 0.0


def _injury(state: Week, starter: PlayerInfo) -> float:
    """The chance a week's game costs him: his position's rate, more for age and workload."""
    rate = INJURY_RATE.get(starter.position, 0.0)
    if rate and starter.age >= OLDER_FROM:
        rate += OLDER_ADDS
    role = state.evidence.roles.get(starter.player_id)
    if rate and role is not None and role.snap_share is not None and role.snap_share >= WORKHORSE:
        rate += WORKLOAD_ADDS
    return rate
