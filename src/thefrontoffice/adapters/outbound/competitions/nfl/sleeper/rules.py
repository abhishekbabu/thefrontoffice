"""When a player on a Sleeper league's waivers clears, from the league's settings and its claims.

Sleeper puts a player on waivers two ways, and a claim on him clears at the
later of the two that apply:

- Dropped: he stays on waivers `waiver_clear_days` days from the drop. A league
  observed with 2 cleared every claim on a dropped player 47 hours after the drop,
  whatever the weekday.
- Game lock: once his club's game kicks off, he stays on waivers until the
  league's next run. In a weekly league that is the `waiver_day_of_week`:
  observed as 2 for a league whose runs all went through on Wednesdays at 00:1x
  Pacific, so the number is read as a weekday counted from Monday. A daily league
  (`daily_waivers`) runs every night. A player dropped whose game kicks off
  before his clear day is locked the same way.

Days are on Eastern time, the clock NFL game dates use, and a run goes
through overnight, before any game on its day.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Waivers:
    """How a league's waivers run, as far as its settings and its claims say."""

    run_day: int | None
    """The weekday the weekly run clears on, Monday 0: the league's setting, else its last run's; None where
    neither is known."""
    daily: bool = False
    """Whether waivers run every night rather than once a week."""
    clear_days: int | None = None
    """Days a dropped player stays on waivers; None where the league does not say."""

    def run_after(self, day: date) -> date | None:
        """The first run after `day`; None where when the league runs is unknown."""
        if self.daily:
            return day + timedelta(days=1)
        if self.run_day is None:
            return None
        return day + timedelta(days=(self.run_day - day.weekday() - 1) % 7 + 1)


def clears(
    waivers: Waivers, *, dropped: date | None, played: Iterable[date], games: Iterable[date], today: date
) -> date | None:
    """The day a claim on him clears, or None where he can be added at once or when cannot be known.

    `dropped` is the day of his last drop, where his last move in the league was one. `played` holds the days
    of his club's games that have kicked off, `games` those to come; a lock holds him until the run after it.
    """
    played = list(played)
    found: list[date] = []
    if dropped is not None:
        if waivers.clear_days is not None:
            held: date | None = dropped + timedelta(days=waivers.clear_days)
        else:
            held = waivers.run_after(dropped)  # without clear days, a drop waits for the first run after it
        if held is None:
            return None
        if held > today:
            found.append(held)
            # A game kicking off while he waits on his drop locks him until the run after it.
            locked = [day for day in [*played, *games] if dropped <= day < held]
            if locked:
                until = waivers.run_after(min(locked))
                if until is None:
                    return None
                found.append(until)
    last = max((day for day in played if day <= today), default=None)
    if last is not None:
        after = waivers.run_after(last)
        if after is None:
            return None
        if after > today:
            found.append(after)
    return max(found, default=None)
