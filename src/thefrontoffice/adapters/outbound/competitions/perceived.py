"""How a league's managers saw its players on a given day, which any platform publishing ranks reads alike.

A completed trade is read against what its managers saw the day they made it,
not what the platform says now: a name sold on a cold month is not a name sold
at today's price. What a platform's signals said each day is kept as they are
read (`RankLog`, on disk in `storage/ranks.py`), so a trade from today on is
priced on the ranks of its own day; one from before anything was kept is priced
on what can still be read of that day — the season's line up to it, against the
pool's line now — and the draft, which never moves.

An offer turned down is evidence too, but a platform lists an offer only while
it waits: the offers seen waiting are kept (`OfferLog`, on disk in
`storage/offers.py`), and one gone without a trade moving its players is read
as turned down.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Protocol

from thefrontoffice.domain.models.acceptance import Moves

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


# ── offers turned down ───────────────────────────────────────────────────

PENDING = "pending"
REFUSED = "refused"
TAKEN = "taken"


@dataclass(frozen=True)
class Offered:
    """A trade offer the app saw waiting on an answer: what the team offering it gives and asks for, and what became
    of it. A platform keeps an offer only while it waits, so what became of one is the app's own record."""

    key: str
    """The platform's id for it."""

    sides: Moves
    """What the team offering it gives, then what it asks for, by player id."""

    teams: tuple[str, str]
    """The team offering it, then the one it is offered to."""

    day: date
    """The day it was first seen waiting: what its players are priced on."""

    status: str = PENDING
    """Waiting (`PENDING`); gone through (`TAKEN`); or gone without going through (`REFUSED`): turned down,
    countered or let expire, which the platform does not tell apart."""


class OfferLog(Protocol):
    """The offers seen waiting in a league and what became of them: kept by `storage/offers.py`."""

    def offers(self, league_id: str) -> list[Offered]:
        """Every offer kept for the league; none before any was seen."""
        ...

    def keep(self, league_id: str, offers: Sequence[Offered]) -> None:
        """Keep these as the league's offers, replacing what was kept."""
        ...


class Unrecorded:
    """A log keeping nothing: no offer is ever read as turned down."""

    def offers(self, league_id: str) -> list[Offered]:
        return []

    def keep(self, league_id: str, offers: Sequence[Offered]) -> None:
        return None


UNRECORDED = Unrecorded()


def settle(log: OfferLog, league_id: str, waiting: Sequence[Offered], completed: Sequence[Moves]) -> list[Offered]:
    """Record the offers `waiting` now, and settle each kept as waiting that no longer is: taken where a completed
    trade moved the same players, else refused. Every offer refused so far, oldest first."""
    kept = {offer.key: offer for offer in log.offers(league_id)}
    now = {offer.key for offer in waiting}
    traded = [frozenset(pid for side in sides for pid in side) for sides in completed]
    settled = {}
    for key, offer in kept.items():
        if offer.status == PENDING and key not in now:
            players = frozenset(pid for side in offer.sides for pid in side)
            offer = replace(offer, status=TAKEN if players in traded else REFUSED)
        settled[key] = offer
    for offer in waiting:
        settled.setdefault(offer.key, offer)
    if list(settled.values()) != list(kept.values()):
        log.keep(league_id, list(settled.values()))
    return [offer for offer in settled.values() if offer.status == REFUSED]
