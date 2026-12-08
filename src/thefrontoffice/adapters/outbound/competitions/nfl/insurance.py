"""Who on your bench covers a starter who may not play this week.

A questionable or doubtful starter is settled by the inactives, about ninety
minutes before his kickoff. The bench player who takes his slot then — the
one worth most there whose own game is that day or later, so he has not
locked first — is what the week is insured by: dropping him leaves the slot
to whoever is left. So is the starter's handcuff, who inherits his work in the
same game (`handcuffs.cuffed`). Neither is a drop that week, whatever he is
worth over the season.

A game day is the window: Thursday, Sunday or Monday. A starter's game on
Sunday is covered by a bench player playing Sunday or Monday, not Thursday,
whose lineup decision is made before the starter's is known.
"""

from thefrontoffice.adapters.outbound.competitions.nfl.handcuffs import cuffed
from thefrontoffice.adapters.outbound.competitions.nfl.lineup import eligible_positions
from thefrontoffice.adapters.outbound.competitions.nfl.model import Projection
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.competitions.nfl.worth import plays

IN_DOUBT = frozenset({"Q", "QUESTIONABLE", "D", "DOUBTFUL"})
"""The designations that leave a starter's game to the inactives: Sleeper's codes and the injury report's words."""


def in_doubt(status: str) -> bool:
    """Whether a designation leaves his game this week to the inactives."""
    return status.upper() in IN_DOUBT


def covering(state: Week) -> dict[str, Projection]:
    """Each bench player who covers a starter of the best lineup in doubt this week, mapped to that starter.

    The cover is the bench player worth most in the starter's slot (`Week.ranked`) who plays this week and
    whose game day is the starter's or later (`Week.game_days`); the starter's handcuff covers him as well.
    A starter whose game day is unknown is covered by nobody: no window can be read.
    """
    starting = {slot.player.player_id for slot in state.best if slot.player}
    bench = [p for p in state.startable if p.player_id not in starting]
    found: dict[str, Projection] = {}
    doubtful: dict[str, Projection] = {}
    for slot in state.best:
        starter = slot.player
        if starter is None or not in_doubt(starter.injury_status):
            continue
        doubtful[starter.player_id] = starter
        day = state.game_days.get(starter.team)
        if day is None:
            continue
        able = [
            p
            for p in bench
            if p.position in eligible_positions(slot.slot)
            and plays(state, p)
            and state.game_days.get(p.team, "") >= day
            and p.player_id not in found
        ]
        if (cover := max(able, key=state.ranked, default=None)) is not None:
            found[cover.player_id] = starter
    for back, ahead in cuffed(state).items():
        if (starter := doubtful.get(ahead.player_id)) is not None and back not in starting:
            found.setdefault(back, starter)
    return found
