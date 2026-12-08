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
from typing import Protocol, cast

from thefrontoffice.domain.models.acceptance import REFUSAL_WEIGHT, Moves, Refusal

Signals = Mapping[str, Sequence[float]]
"""Each player's public signals of one day, by id: each a place in the pool, 1 the first."""

LOOKBACK = timedelta(days=3)
"""How far before a trade's day the ranks kept still stand for it: a weekend nobody opened the app."""


class RankLog(Protocol):
    """Each day's signals of a league's players, as the platform published them: kept by `storage/ranks.py`.

    Filed by league, or by a key a platform's leagues share: Sleeper's day's ADP (`nfl/perceived.adp_key`) and who
    it ruled out, each with the weeks the ruling keeps him out (`nfl/perceived.out_key`)."""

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
TAKEN = "taken"
APPROVED = "accepted"
"""The stage of an offer its other side has taken, waiting on the league's approval: Yahoo's word for it."""

COUNTER_WINDOW = timedelta(days=2)
"""How soon after an offer was last seen waiting one the other way between the same two teams is its counter:
Yahoo's counter takes the first offer down and puts the answer up the same minute; two days allows for the app
being opened only so often."""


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
    """Waiting (`PENDING`); gone through (`TAKEN`); or gone without going through, as a `Refusal`."""

    last_seen: date | None = None
    """The last day it was seen waiting; None for the day it was first seen."""

    stage: str = ""
    """Where it stood when last seen, in the platform's word: Yahoo's 'proposed', or 'accepted' (`APPROVED`) once
    the other side took it and the league is still to approve it."""

    @property
    def refusal(self) -> Refusal | None:
        """How it went, where it went without going through; None while it waits or once it went through."""
        return cast("Refusal", self.status) if self.status in REFUSAL_WEIGHT else None

    @property
    def players(self) -> frozenset[str]:
        return frozenset(pid for side in self.sides for pid in side)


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


def settle(
    log: OfferLog,
    league_id: str,
    waiting: Sequence[Offered],
    completed: Sequence[Moves],
    *,
    today: date,
    moved: Mapping[str, date] | None = None,
    deadline: date | None = None,
) -> list[Offered]:
    """Record the offers `waiting` now, and settle each kept as waiting that no longer is (`gone`). Every offer gone
    without going through so far, oldest first, each with how it went.

    Args:
        completed: the league's completed trades, each side by id: an offer moving the same players went through.
        moved: the last day each player moved by any other completed move — a drop, a claim, another trade.
        deadline: the league's last day for trades; None where it sets none.
    """
    kept = {offer.key: offer for offer in log.offers(league_id)}
    now = {offer.key: offer for offer in waiting}
    traded = [frozenset(pid for side in sides for pid in side) for sides in completed]
    every = [*kept.values(), *(offer for key, offer in now.items() if key not in kept)]
    settled: dict[str, Offered] = {}
    for offer in every:
        if offer.key in now:
            seen = now[offer.key]
            settled[offer.key] = replace(offer, last_seen=today, stage=seen.stage or offer.stage, status=PENDING)
        elif offer.status == PENDING:
            settled[offer.key] = replace(
                offer, status=gone(offer, every, traded, moved or {}, deadline=deadline, today=today)
            )
        else:
            settled[offer.key] = offer
    if list(settled.values()) != list(kept.values()):
        log.keep(league_id, list(settled.values()))
    return [offer for offer in settled.values() if offer.refusal is not None]


def gone(
    offer: Offered,
    others: Sequence[Offered],
    traded: Sequence[frozenset[str]],
    moved: Mapping[str, date],
    *,
    deadline: date | None,
    today: date,
) -> str:
    """How an offer no longer waiting went, on what can be seen, in this order:

    - taken (`TAKEN`): a completed trade moved the same players;
    - vetoed: the other side had taken it (`APPROVED`), and no trade followed;
    - countered: an offer the other way between the same two teams came up within `COUNTER_WINDOW` of it last being
      seen;
    - expired: the deadline passed while it waited, or one of its players moved elsewhere since it was made;
    - unknown otherwise: turned down or taken back, which no platform read here says. It is never read as declined
      without the platform saying so.
    """
    if offer.players in traded:
        return TAKEN
    if offer.stage == APPROVED:
        return "vetoed"
    last = offer.last_seen or offer.day
    answer = (offer.teams[1], offer.teams[0])
    if any(other.teams == answer and offer.day <= other.day <= last + COUNTER_WINDOW for other in others):
        return "countered"
    if deadline is not None and deadline < today and last <= deadline:
        return "expired"
    if any(day >= offer.day for pid, day in moved.items() if pid in offer.players):
        return "expired"
    return "unknown"
