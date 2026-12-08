"""Tests for keeping each call on a player's price and grading it weeks later: `application/market_calls.py`."""

from datetime import UTC, datetime, timedelta

from support.stores import FakeMarketCallStore

from thefrontoffice.application.market_calls import (
    KEPT,
    CallsSaid,
    MarketLog,
    as_form,
    card_reads,
    detail_as_form,
    market_scope,
)
from thefrontoffice.domain.errors import FrontOfficeError, PlayerNotFoundError
from thefrontoffice.domain.models import (
    CALL_COLUMN,
    FORM_COLUMN,
    MARKET_COLUMN,
    MARKET_WAIT,
    PLAYER_COLUMN,
    KeptMarketCall,
    MarketCall,
    MarketRead,
    PlayerCard,
    PlayerComparison,
    PlayerDetail,
    PlayerPage,
)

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


def test_as_form_says_each_call_as_information_in_its_column_too() -> None:
    hot = MarketRead(call="sell_high", recent=24.1, season=18.0, measure="pts", strong=True)
    flagged = PlayerCard(player_id="a", columns={PLAYER_COLUMN: "A", MARKET_COLUMN: hot.label}, market=hot)
    plain = PlayerCard(player_id="b", columns={PLAYER_COLUMN: "B"})

    said, untouched = as_form([flagged, plain])

    assert said.market is not None and not said.market.trading
    assert said.columns[FORM_COLUMN] == said.market.label != hot.label
    assert MARKET_COLUMN not in said.columns
    assert untouched == plain


def test_as_form_keeps_a_competitions_own_form_figure_and_puts_the_call_beside_it() -> None:
    cold = MarketRead(call="sell_high", recent=1.8, season=4.0, measure="pts", strong=True)
    columns = {PLAYER_COLUMN: "Cherki", FORM_COLUMN: "5.2", MARKET_COLUMN: cold.label}
    own = PlayerCard(player_id="c", columns=columns, values={FORM_COLUMN: 5.2}, market=cold)

    (said,) = as_form([own])

    assert said.columns[FORM_COLUMN] == "5.2"
    assert said.market is not None and said.columns[CALL_COLUMN] == said.market.label
    assert said.roles.get(FORM_COLUMN) is None and said.roles[CALL_COLUMN] == "market"


def test_a_drawer_says_its_call_as_form_and_a_drawer_with_none_is_unchanged() -> None:
    hot = MarketRead(call="sell_high", recent=24.1, season=18.0, measure="pts")
    detail = PlayerDetail(player_id="a", name="A", position="PG", team="BOS", market=hot)

    said = detail_as_form(detail).market

    assert said is not None and not said.trading
    assert detail_as_form(detail.model_copy(update={"market": None})).market is None


class _Window:
    """A trade window open or closed, counting how often it is read."""

    def __init__(self, open: bool) -> None:
        self.open = open
        self.reads = 0

    def __call__(self) -> bool:
        self.reads += 1
        return self.open


def test_every_answer_says_the_call_alike_while_the_league_takes_no_trades() -> None:
    hot = MarketRead(call="sell_high", recent=24.1, season=18.0, measure="pts", strong=True)
    card = PlayerCard(player_id="a", columns={PLAYER_COLUMN: "A", MARKET_COLUMN: hot.label}, market=hot)
    detail = PlayerDetail(player_id="a", name="A", position="PG", team="BOS", market=hot)
    window = _Window(open=False)
    calls = CallsSaid(window)

    said = [
        *(c.market for c in calls.cards([card])),
        calls.detail(detail).market,
        *(p.market for p in calls.comparison(PlayerComparison(players=[detail], tables=[])).players),
        *(c.market for c in calls.page(PlayerPage(players=[card])).players),
    ]

    assert all(m is not None for m in said) and len(said) == 4
    assert {(m.trading, m.label) for m in said if m is not None} == {(False, said[0].label if said[0] else "")}
    assert said[0] is not None and said[0].label != hot.label
    assert window.reads == 1


def test_an_open_window_leaves_every_call_as_made() -> None:
    hot = MarketRead(call="sell_high", recent=24.1, season=18.0, measure="pts", strong=True)
    detail = PlayerDetail(player_id="a", name="A", position="PG", team="BOS", market=hot)

    assert CallsSaid(_Window(open=True)).detail(detail) == detail


def test_an_answer_carrying_no_call_reads_no_window() -> None:
    window = _Window(open=False)
    calls = CallsSaid(window)
    plain = PlayerCard(player_id="b", columns={PLAYER_COLUMN: "B"})

    calls.cards([plain])
    calls.detail(PlayerDetail(player_id="b", name="B", position="PG", team="BOS"))

    assert window.reads == 0
