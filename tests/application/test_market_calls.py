"""Tests for keeping each call on a player's price and grading it weeks later: `application/market_calls.py`."""

from datetime import UTC, datetime, timedelta

from support.stores import FakeMarketCallStore

from thefrontoffice.application.market_calls import KEPT, MarketLog, card_reads, market_scope
from thefrontoffice.domain.errors import FrontOfficeError, PlayerNotFoundError
from thefrontoffice.domain.models import MARKET_WAIT, KeptMarketCall, MarketCall, MarketRead, PlayerCard

KEY = "nba-yahoo"
AT = datetime(2026, 11, 2, 18, tzinfo=UTC)


def _read(call: MarketCall, recent: float = 30.0, measure: str = "value") -> MarketRead:
    return MarketRead(call=call, recent=recent, season=24.0, measure=measure)


class _Clock:
    def __init__(self) -> None:
        self.now = AT

    def __call__(self) -> datetime:
        return self.now


def test_a_sell_or_buy_call_is_kept_as_first_made_and_a_hold_is_not() -> None:
    log = MarketLog(FakeMarketCallStore(), clock=lambda: AT)

    log.observe(KEY, "L1", [("k", "Kyrie", _read("sell_high")), ("h", "Hold", _read("hold")), ("n", "None", None)])
    log.observe(KEY, "L1", [("k", "Kyrie", _read("buy_low", recent=12.0))])

    assert log.graded(KEY, "L1", None) == [
        KeptMarketCall(player_id="k", player="Kyrie", call="sell_high", then=30.0, measure="value", at=AT)
    ]


def test_a_player_called_twice_in_one_read_is_kept_once() -> None:
    log = MarketLog(FakeMarketCallStore(), clock=lambda: AT)

    log.observe(KEY, "L1", [("k", "Kyrie", _read("sell_high")), ("k", "Kyrie", _read("sell_high"))])

    assert len(log.graded(KEY, "L1", None)) == 1


def test_a_call_is_graded_once_the_wait_has_passed_and_a_new_one_kept_after() -> None:
    clock, store = _Clock(), FakeMarketCallStore()
    log = MarketLog(store, clock=clock)
    log.observe(KEY, "L1", [("k", "Kyrie", _read("sell_high", recent=30.0))])
    reads: list[str] = []

    def now(player_id: str) -> MarketRead:
        reads.append(player_id)
        return _read("hold", recent=22.0)

    clock.now = AT + MARKET_WAIT - timedelta(days=1)
    early = log.graded(KEY, "L1", now)
    clock.now = AT + MARKET_WAIT
    [graded] = log.graded(KEY, "L1", now)
    log.observe(KEY, "L1", [("k", "Kyrie", _read("buy_low", recent=18.0))])

    assert early[0].later is None and reads == ["k"]
    assert graded.later == 22.0
    assert [c.call for c in store.calls(market_scope(KEY, "L1"))] == ["sell_high", "buy_low"]


def test_a_call_whose_figure_cannot_be_read_or_reads_in_another_measure_waits() -> None:
    clock = _Clock()
    log = MarketLog(FakeMarketCallStore(), clock=clock)
    log.observe(KEY, "L1", [("k", "Kyrie", _read("sell_high")), ("w", "Ware", _read("buy_low"))])
    clock.now = AT + MARKET_WAIT

    def now(player_id: str) -> MarketRead | None:
        if player_id == "k":
            raise PlayerNotFoundError(["k"])
        return _read("hold", measure="pts")

    assert [c.later for c in log.graded(KEY, "L1", now)] == [None, None]


class _Failing(FakeMarketCallStore):
    def save(self, scope: str, calls: list[KeptMarketCall]) -> None:
        raise FrontOfficeError("disk full")


def test_a_call_that_cannot_be_kept_is_dropped_and_the_page_read_either_way() -> None:
    log = MarketLog(_Failing())

    log.observe(KEY, "L1", [("k", "Kyrie", _read("sell_high"))])

    assert log.graded(KEY, "L1", None) == []


def test_only_the_latest_calls_are_kept() -> None:
    log = MarketLog(FakeMarketCallStore(), clock=lambda: AT)

    log.observe(KEY, "L1", [(f"p{i}", f"P{i}", _read("buy_low")) for i in range(KEPT + 5)])

    assert log.graded(KEY, "L1", None)[0].player_id == "p5"


def test_a_cards_player_is_named_from_its_player_column() -> None:
    card = PlayerCard(player_id="k", columns={"Player": "Kyrie"}, market=_read("sell_high"))

    assert card_reads([card]) == [("k", "Kyrie", card.market)]
