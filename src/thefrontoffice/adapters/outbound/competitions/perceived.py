"""How a league's managers saw its players on a given day, which any platform publishing ranks reads alike.

A completed trade is read against what its managers saw the day they made it,
not what the platform says now: a name sold on a cold month is not a name sold
at today's price. What a platform's signals said each day is kept as they are
read (`RankLog`, on disk in `storage/ranks.py`), so a trade from today on is
priced on the ranks of its own day; one from before anything was kept is priced
on what can still be read of that day — the season's line up to it, against the
pool's line now — and the draft, which never moves.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from typing import Protocol

Signals = Mapping[str, Sequence[float]]
"""Each player's public signals of one day, by id: each a place in the pool, 1 the first."""

LOOKBACK = timedelta(days=3)
"""How far before a trade's day the ranks kept still stand for it: a weekend nobody opened the app."""


class RankLog(Protocol):
    """Each day's signals of a league's players, as the platform published them: kept by `storage/ranks.py`."""

    def signals(self, league_id: str, day: date) -> dict[str, list[float]]:
        """Each player's signals kept for that day, by id; nobody for a day nothing was kept for."""
        ...

    def keep(self, league_id: str, day: date, signals: Signals) -> None:
        """Keep each player's signals for that day, replacing what was kept for it."""
        ...


class Forgetful:
    """A log keeping nothing: every trade is priced on what can still be read of its day."""

    def signals(self, league_id: str, day: date) -> dict[str, list[float]]:
        return {}

    def keep(self, league_id: str, day: date, signals: Signals) -> None:
        return None


FORGETFUL = Forgetful()


def kept_on(log: RankLog, league_id: str, day: date) -> dict[str, list[float]]:
    """The signals kept for `day`, or the latest day before it within `LOOKBACK`; nobody where none was kept."""
    for back in range(LOOKBACK.days + 1):
        found = log.signals(league_id, day - timedelta(days=back))
        if found:
            return found
    return {}


def ranked_against(value: float, pool: Iterable[float]) -> float:
    """Where `value` falls in `pool`, 1 above every one of it: a past line placed among the lines now."""
    return 1.0 + sum(1 for other in pool if other > value)
