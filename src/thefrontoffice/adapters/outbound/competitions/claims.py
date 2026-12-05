"""When a waiver claim clears and which of a player's games it comes too late for (`ClaimWindow`), whatever the sport.

Each competition hands over the day its claim clears and the days its player
plays; a game on the day it clears counts as his, since claims process
overnight, before any game.
"""

from collections.abc import Iterable
from datetime import date, datetime, timedelta

from thefrontoffice.domain.models import ClaimWindow


def window(player_id: str, clears: date, nights: Iterable[date], today: date) -> ClaimWindow:
    """His window: the day his claim clears, and how many of `nights` fall from `today` up to the day before it."""
    return ClaimWindow(
        player_id=player_id, clears=clears, missed=sum(1 for day in set(nights) if today <= day < clears)
    )


def next_run(last: datetime, every: timedelta, now: datetime) -> datetime:
    """The first waiver run after `now`, counted on from the last one seen at the league's own cadence."""
    later = last
    while later <= now:
        later += every
    return later
