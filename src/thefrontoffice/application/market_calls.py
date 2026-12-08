"""Each call on a player's price — sell high, buy low — kept as first made, and read against his figure weeks later.

Whatever lists a player's call (your roster, his drawer) hands it here
(`MarketLog.observe`); the first time a player is called either way it is kept
with what he gave a game lately, and nothing more is kept for him until that
call is graded. Once `MARKET_WAIT` has passed, the accuracy page reads the same
figure again (`MarketLog.graded`) and keeps it beside the first.

While the league takes no trades a call is said as his form ('Peaking', not
'Sell high'). `CallsSaid` is the one place that rule is applied, to every
answer carrying a call — a roster, a drawer and its tabs, a comparison, a page
of the wire — so no two of them disagree on the same player.
"""

import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from thefrontoffice.application.answers import scope
from thefrontoffice.domain.errors import FrontOfficeError
from thefrontoffice.domain.models import (
    CALL_COLUMN,
    FORM_COLUMN,
    MARKET_COLUMN,
    MARKET_WAIT,
    PLAYER_COLUMN,
    KeptMarketCall,
    MarketRead,
    PlayerCard,
    PlayerComparison,
    PlayerDetail,
    PlayerPage,
)
from thefrontoffice.domain.ports import MarketCallStore

logger = logging.getLogger(__name__)

KEPT = 200
"""Calls kept per league, newest: a season of a roster's calls and the players opened beside it."""


def market_scope(key: str, league_id: str) -> str:
    """Where one league's calls are kept, under the competition's registry key."""
    return scope("market", key, league_id)


def as_form(cards: Iterable[PlayerCard]) -> list[PlayerCard]:
    """Each card's call said as his form, while the league takes no trades: 'Peaking', not 'Sell high' — its
    market column headed `FORM_COLUMN`, and the call in it said the same way."""
    out = []
    for card in cards:
        market = card.market.model_copy(update={"trading": False}) if card.market is not None else None
        called = market.label if market is not None else ""
        # A competition that heads its own figure Form keeps it: the call goes beside it, headed Call.
        header = CALL_COLUMN if FORM_COLUMN in card.columns else FORM_COLUMN

        def renamed(column: str, header: str = header) -> str:
            return header if column == MARKET_COLUMN else column

        columns = {
            renamed(name): (called if name == MARKET_COLUMN and text else text) for name, text in card.columns.items()
        }
        notes = {renamed(name): note for name, note in card.notes.items()}
        out.append(card.model_copy(update={"market": market, "columns": columns, "notes": notes}))
    return out


def detail_as_form(detail: PlayerDetail) -> PlayerDetail:
    """His drawer's call said as his form, while the league takes no trades."""
    if detail.market is None:
        return detail
    return detail.model_copy(update={"market": detail.market.model_copy(update={"trading": False})})


class CallsSaid:
    """Every answer carrying a call on a player's price, said as the league trades now: as a trade call while it
    takes trades, else as his form. The window is read once, and only for an answer that carries a call."""

    def __init__(self, trading: Callable[[], bool]) -> None:
        """
        Args:
            trading: whether the league takes trades now.
        """
        self._trading = trading
        self._open: bool | None = None

    def cards(self, cards: list[PlayerCard]) -> list[PlayerCard]:
        if not any(card.market is not None or MARKET_COLUMN in card.columns for card in cards):
            return cards
        return cards if self._is_open() else as_form(cards)

    def detail(self, detail: PlayerDetail) -> PlayerDetail:
        if detail.market is None:
            return detail
        return detail if self._is_open() else detail_as_form(detail)

    def comparison(self, comparison: PlayerComparison) -> PlayerComparison:
        return comparison.model_copy(update={"players": [self.detail(player) for player in comparison.players]})

    def page(self, page: PlayerPage) -> PlayerPage:
        return page.model_copy(update={"players": self.cards(page.players)})

    def _is_open(self) -> bool:
        if self._open is None:
            self._open = self._trading()
        return self._open


def card_reads(cards: Iterable[PlayerCard]) -> list[tuple[str, str, MarketRead | None]]:
    """Each card's player, by id and name, with the call on his price where it carries one."""
    return [(card.player_id, card.columns.get(PLAYER_COLUMN, card.player_id), card.market) for card in cards]


class MarketLog:
    """Keeps each league's calls on players' prices, and the figure each is graded on."""

    def __init__(self, store: MarketCallStore, clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self._store = store
        self._clock = clock

    def observe(self, key: str, league_id: str, reads: Iterable[tuple[str, str, MarketRead | None]]) -> None:
        """Keep each sell or buy call on a player with none still waiting to be graded.

        A failure to keep them is logged and dropped: the page is read either way.
        """
        where = market_scope(key, league_id)
        try:
            kept = self._store.calls(where)
            waiting = {call.player_id for call in kept if call.later is None}
            fresh: dict[str, KeptMarketCall] = {}
            for player_id, name, read in reads:
                if read is None or read.call == "hold" or player_id in waiting or player_id in fresh:
                    continue
                fresh[player_id] = KeptMarketCall(
                    player_id=player_id,
                    player=name,
                    call=read.call,
                    then=read.recent,
                    measure=read.measure,
                    at=self._clock(),
                )
            if fresh:
                self._store.save(where, [*kept, *fresh.values()][-KEPT:])
        except FrontOfficeError as e:
            logger.warning(f"Not keeping the market calls: {e}")

    def graded(self, key: str, league_id: str, read: Callable[[str], MarketRead | None] | None) -> list[KeptMarketCall]:
        """Every call kept, each `MARKET_WAIT` old given his figure now from `read` where it has none yet, kept so.

        One whose figure cannot be read, or reads in another measure, waits for a later read.
        """
        where = market_scope(key, league_id)
        kept = self._store.calls(where)
        if read is None:
            return kept
        now = self._clock()
        graded = [
            self._grade(call, read) if call.later is None and now - call.at >= MARKET_WAIT else call for call in kept
        ]
        if graded != kept:
            self._store.save(where, graded)
        return graded

    @staticmethod
    def _grade(call: KeptMarketCall, read: Callable[[str], MarketRead | None]) -> KeptMarketCall:
        try:
            found = read(call.player_id)
        except FrontOfficeError as e:
            logger.warning(f"Leaving the call on {call.player} ungraded: {e}")
            return call
        if found is None or found.measure != call.measure:
            return call
        return call.model_copy(update={"later": found.recent})
