"""The trades you made, read against the call the app gave on each when it was an offer.

An offer evaluated is kept (`KeptVerdicts.keep`), per league, by who moves;
a trade the league then reports with the same partner and the same players
either way is shown beside it. A trade made without being evaluated first
has no call, and says so rather than borrowing one priced after the fact —
which would know how the trade went.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.models import KeptVerdict, LoggedTrade, Offer, OfferVerdict, TradeLog
from thefrontoffice.domain.ports import TradeLogProvider, VerdictStore

KEPT = 40
"""The most calls kept per league: more offers than a season sees, few enough that the list stays small."""


def verdict_scope(key: str, league_id: str) -> str:
    """Where one league's calls on offers are kept, under the competition's registry key."""
    return scope("verdicts", key, league_id)


def _moves(team_id: str, giving: list[str], receiving: list[str]) -> tuple[str, frozenset[str], frozenset[str]]:
    return team_id, frozenset(giving), frozenset(receiving)


class KeptVerdicts:
    """One competition's calls on offers, per league."""

    def __init__(
        self, store: VerdictStore, key: str, clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        self._store = store
        self._key = key
        self._clock = clock

    def keep(self, league_id: str, offer: Offer, verdict: OfferVerdict) -> None:
        """Keep the call on `offer`, replacing any earlier call on the same players."""
        where = verdict_scope(self._key, league_id)
        moves = _moves(offer.team_id, offer.giving_ids, offer.receiving_ids)
        kept = [v for v in self._store.verdicts(where) if _moves(v.team_id, v.giving_ids, v.receiving_ids) != moves]
        kept.append(
            KeptVerdict(
                team_id=offer.team_id,
                giving_ids=offer.giving_ids,
                receiving_ids=offer.receiving_ids,
                call=verdict.call,
                playoffs_change=verdict.idea.playoffs_change,
                total=verdict.idea.total,
                measure=verdict.measure,
                at=self._clock(),
            )
        )
        self._store.save(where, kept[-KEPT:])

    def of(self, league_id: str) -> list[KeptVerdict]:
        return self._store.verdicts(verdict_scope(self._key, league_id))


class ReviewTradesEngine:
    """Turns any TradeLogProvider into the trades you made, each beside its call where it had one."""

    def __init__(self, provider: TradeLogProvider, *, verdicts: KeptVerdicts) -> None:
        self.provider = provider
        self.verdicts = verdicts

    def log(self, league_id: str) -> TradeLog:
        """Every trade you made this season, newest first."""
        made = self.provider.trades_made(league_id)
        kept = {_moves(v.team_id, v.giving_ids, v.receiving_ids): v for v in self.verdicts.of(league_id)}
        return made.model_copy(update={"trades": [_with_call(trade, kept) for trade in made.trades]})


def _with_call(trade: LoggedTrade, kept: dict[tuple[str, frozenset[str], frozenset[str]], KeptVerdict]) -> LoggedTrade:
    """The trade with the call on the same offer, where one was kept before it went through."""
    verdict = kept.get(_moves(trade.team_id, trade.gave.player_ids, trade.got.player_ids))
    if verdict is None or verdict.at > trade.when:
        return trade
    return trade.model_copy(update={"verdict": verdict})
