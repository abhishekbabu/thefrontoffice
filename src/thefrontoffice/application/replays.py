"""Every finished week of a league replayed after the fact: the simulation's chance of each matchup, rebuilt as it
stood before kickoff, against its result.

Not the calls as made — those are the forecasts kept week by week — but what
the accuracy page can show before enough of them are settled. Each week is
replayed once and kept (`ReplayStore`); a load replays only weeks finished
since, at `SIMULATIONS` a matchup, which a chance to the nearest tenth needs
no more than.
"""

from thefrontoffice.application.answers import scope
from thefrontoffice.application.forecasting import replayed
from thefrontoffice.domain.models import Calibration, ReplayedWeek, calibrate_replay
from thefrontoffice.domain.ports import ForecastProvider, ReplayStore

SIMULATIONS = 2_000
"""Draws a replayed matchup is played over: a chance within about a point either way, and a fifth of the cost
of a live forecast's."""


def replay_scope(key: str, league_id: str) -> str:
    """Where one league's replayed weeks are kept, under the competition's registry key."""
    return scope("replays", key, league_id)


class Replays:
    """One competition's finished weeks, replayed once each and kept."""

    def __init__(self, store: ReplayStore, provider: ForecastProvider, key: str) -> None:
        self._store = store
        self._provider = provider
        self._key = key

    def calibration(self, league_id: str) -> Calibration | None:
        """Every finished week's matchups replayed, against their results; None where no week can be rebuilt.

        Raises:
            FrontOfficeError: a week not yet replayed would not load.
        """
        weeks = self._provider.played_weeks(league_id)
        if not weeks:
            return None
        where = replay_scope(self._key, league_id)
        kept = {week.week: week for week in self._store.weeks(where)}
        fresh = [
            ReplayedWeek(week=week, calls=replayed(self._provider.played_matchups(league_id, week), SIMULATIONS))
            for week in weeks
            if week not in kept
        ]
        if fresh:
            self._store.save(where, sorted([*kept.values(), *fresh], key=lambda week: week.week))
        return calibrate_replay([week for week in [*kept.values(), *fresh] if week.week in weeks])
