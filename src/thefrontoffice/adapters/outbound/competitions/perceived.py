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
as turned down. They are looked at in the background too (`OfferWatchProvider`),
so what became of one does not wait on the app being opened.

ESPN's injury report is kept the same way, a day at a time beside the ranks
(`Reported`): ESPN publishes only today's report, so a day before the app began
keeping it has no ESPN read at all, and a past trade's injuries then come from
what the platform itself left (an injured slot, a ruling kept, games missed).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Protocol, cast

from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport
from thefrontoffice.domain.models.acceptance import REFUSAL_WEIGHT, Moves, Refusal

Signals = Mapping[str, Sequence[float]]
"""Each player's public signals of one day, by id: each a place in the pool, 1 the first."""

LOOKBACK = timedelta(days=3)
"""How far before a trade's day the ranks kept still stand for it: a weekend nobody opened the app."""


@dataclass(frozen=True)
class Reported:
    """One player's row on ESPN's injury report as it stood on a day the app kept it."""

    status: str
    """ESPN's own: 'Out', 'Doubtful', 'Questionable', 'Injured Reserve', 'Active' once cleared."""

    returns: date | None = None
    """ESPN's estimated return that day; None where it gave none."""

    note: str = ""
    """Its latest one-line word that day."""


class RankLog(Protocol):
    """Each day's signals of a league's players, as the platform published them, and ESPN's injury report as it stood:
    kept by `storage/ranks.py`.

    Filed by league, or by a key a platform's leagues share: Sleeper's day's ADP (`nfl/perceived.adp_key`) and who
    it ruled out, each with the weeks the ruling keeps him out (`nfl/perceived.out_key`)."""

    def signals(self, league_id: str, day: date) -> dict[str, list[float]]:
        """Each player's signals kept for that day, by id; nobody for a day nothing was kept for."""
        ...

    def keep(self, league_id: str, day: date, signals: Signals) -> None:
        """Keep each player's signals for that day, replacing what was kept for it."""
        ...

    def reports(self, league_id: str, day: date) -> dict[str, Reported]:
        """Each player's row on ESPN's report as kept that day, by the platform's id; nobody for a day none was kept."""
        ...

    def keep_reports(self, league_id: str, day: date, reports: Mapping[str, Reported]) -> None:
        """Keep these as the day's report, replacing what was kept for it."""
        ...


class Forgetful:
    """A log keeping nothing: every trade is priced on what can still be read of its day."""

    def signals(self, league_id: str, day: date) -> dict[str, list[float]]:
        return {}

    def keep(self, league_id: str, day: date, signals: Signals) -> None:
        return None

    def reports(self, league_id: str, day: date) -> dict[str, Reported]:
        return {}

    def keep_reports(self, league_id: str, day: date, reports: Mapping[str, Reported]) -> None:
        return None


FORGETFUL = Forgetful()


def kept_on(log: RankLog, league_id: str, day: date) -> dict[str, list[float]]:
    """The signals kept for `day`, or the latest day before it within `LOOKBACK`; nobody where none was kept."""
    for back in range(LOOKBACK.days + 1):
        found = log.signals(league_id, day - timedelta(days=back))
        if found:
            return found
    return {}


REPORT_PREFIX = "espn:"
"""What a league's ESPN report is kept under in the rank log, beside its signals."""


def keep_reports(log: RankLog, league_id: str, today: date, found: Mapping[str, InjuryReport]) -> None:
    """Keep ESPN's report as it stands today for the players `found` on it, by the platform's id: added to what was
    kept earlier today, a later read of the same player winning, and written only where it changes anything. ESPN keeps
    no report of a past day, so this is the only record of one: a day before it was first kept has none."""
    key = f"{REPORT_PREFIX}{league_id}"
    kept = log.reports(key, today)
    seen = {pid: Reported(report.status, report.returns, report.comment) for pid, report in found.items()}
    merged = kept | seen
    if merged != kept:
        log.keep_reports(key, today, merged)


def reported_on(log: RankLog, league_id: str, day: date) -> dict[str, Reported]:
    """ESPN's report as kept for `day`, or the latest day before it within `LOOKBACK`; nobody where none was kept —
    every day before the app began keeping it."""
    for back in range(LOOKBACK.days + 1):
        found = log.reports(f"{REPORT_PREFIX}{league_id}", day - timedelta(days=back))
        if found:
            return found
    return {}


RULED_OUT = frozenset({"out", "injured reserve", "suspension", "doubtful"})
"""ESPN's statuses that keep a player out of the coming games: a questionable or day-to-day one plays as often as not."""


def weeks_out(reported: Reported | None, day: date, unsaid: float) -> float | None:
    """The weeks ESPN's report kept that day says he is out from `day`: to its return where it gives one, else `unsaid`
    for a status ruling him out; nought for a status that does not. None where the report did not name him."""
    if reported is None:
        return None
    if reported.status.lower() not in RULED_OUT:
        return 0.0
    if reported.returns is not None:
        return max((reported.returns - day).days / 7, 0.0)
    return unsaid


def ranked_against(value: float, pool: Iterable[float]) -> float:
    """Where `value` falls in `pool`, 1 above every one of it: a past line placed among the lines now."""
    return 1.0 + sum(1 for other in pool if other > value)


# ── offers turned down ───────────────────────────────────────────────────

PENDING = "pending"
TAKEN = "taken"
APPROVED = "accepted"
"""The stage of an offer its other side has taken, waiting on the league's approval: Yahoo's word for it."""

COUNTER_WINDOW = timedelta(days=2)
"""How soon after an offer was last seen waiting one the other way between the same two teams, sharing a player with
it, is its counter: Yahoo's counter takes the first offer down and puts the answer up the same minute; the offers are
looked at in the background every few hours (`OfferWatchProvider`), and two days allows for the server being off."""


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
    - countered: an offer the other way between the same two teams, moving at least one of its players, came up within
      `COUNTER_WINDOW` of it last being seen — the same two teams trading other players is a second offer, no answer;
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
    if any(
        other.teams == answer and offer.players & other.players and offer.day <= other.day <= last + COUNTER_WINDOW
        for other in others
    ):
        return "countered"
    if deadline is not None and deadline < today and last <= deadline:
        return "expired"
    if any(day >= offer.day for pid, day in moved.items() if pid in offer.players):
        return "expired"
    return "unknown"
