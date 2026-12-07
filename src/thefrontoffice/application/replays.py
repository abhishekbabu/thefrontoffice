"""Every finished week of a league replayed after the fact: the simulation's chance of each matchup, rebuilt as it
stood before kickoff, against its result.

Not the calls as made — those are the forecasts kept week by week — but what
the accuracy page can show before enough of them are settled. Your own
matchup's replay is kept apart (`ReplayedWeek.yours`, marked `replayed`): it is
what fills a week no call was kept for before it began. Each week is replayed
once and kept (`ReplayStore`); a load replays only weeks finished since, at
`SIMULATIONS` a matchup, which a chance to the nearest tenth needs no more than.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from thefrontoffice.application.answers import scope
from thefrontoffice.application.forecasting import simulate
from thefrontoffice.application.results import result
from thefrontoffice.domain.models import KeptForecast, PlayedMatchup, ReplayedWeek
from thefrontoffice.domain.ports import ForecastProvider, ReplayStore

SIMULATIONS = 2_000
"""Draws a replayed matchup is played over: a chance within about a point either way, and a fifth of the cost
of a live forecast's."""


def replay_scope(key: str, league_id: str) -> str:
    """Where one league's replayed weeks are kept, under the competition's registry key. Named apart from the first
    replays kept, which never marked your own matchup, so each week is replayed once more with it."""
    return scope("hindcasts", key, league_id)


def replay_week(week: int, played: list[PlayedMatchup], at: datetime) -> ReplayedWeek:
    """`week`'s matchups, each simulated as it stood before kickoff beside its result; yours kept whole."""
    calls, yours = [], None
    for game in played:
        forecast = simulate(game.matchup, SIMULATIONS)
        won = result(game.mine, game.theirs)
        calls.append((forecast.win, won))
        if game.yours:
            yours = KeptForecast(
                week=week,
                win=forecast.win,
                categories=forecast.categories,
                at=at,
                result=won,
                category_results={n: r for n, r in game.categories.items() if n in forecast.categories},
                begun=False,
                replayed=True,
            )
    return ReplayedWeek(week=week, calls=calls, yours=yours)


class Replays:
    """One competition's finished weeks, replayed once each and kept."""

    def __init__(
        self,
        store: ReplayStore,
        provider: ForecastProvider,
        key: str,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._provider = provider
        self._key = key
        self._clock = clock

    def weeks(self, league_id: str) -> list[ReplayedWeek] | None:
        """Every finished week the provider can rebuild, replayed, oldest first; None where it can rebuild none.

        Raises:
            FrontOfficeError: a week not yet replayed would not load.
        """
        weeks = self._provider.played_weeks(league_id)
        if not weeks:
            return None
        where = replay_scope(self._key, league_id)
        kept = {week.week: week for week in self._store.weeks(where)}
        fresh = [
            replay_week(week, self._provider.played_matchups(league_id, week), self._clock())
            for week in weeks
            if week not in kept
        ]
        every = sorted([*kept.values(), *fresh], key=lambda week: week.week)
        if fresh:
            self._store.save(where, every)
        return [week for week in every if week.week in weeks]
