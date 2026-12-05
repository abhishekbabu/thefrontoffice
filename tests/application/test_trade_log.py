"""Tests for the trades you made, read against their calls: `application/trade_log.py`."""

from datetime import UTC, datetime, timedelta

from support.stores import FakeVerdictStore

from thefrontoffice.application.trade_log import KEPT, KeptVerdicts, ReviewTradesEngine
from thefrontoffice.domain.models import (
    LoggedTrade,
    Offer,
    OfferCall,
    OfferVerdict,
    TradedSide,
    TradeIdea,
    TradeLog,
)

MADE = datetime(2026, 11, 20, tzinfo=UTC)


def _verdict(call: OfferCall = "accept") -> OfferVerdict:
    idea = TradeIdea(
        team_id="b",
        team="B",
        giving=["X"],
        receiving=["Y"],
        playoffs=0.6,
        playoffs_change=0.04,
        their_playoffs_change=0.0,
        points=1.0,
        their_points=0.5,
        total=6.0,
    )
    return OfferVerdict(call=call, idea=idea)


def _trade(gave: list[str], got: list[str], team: str = "b", when: datetime = MADE) -> LoggedTrade:
    return LoggedTrade(
        when=when,
        team_id=team,
        team=team.upper(),
        gave=TradedSide(players=gave, player_ids=gave, scored=40.0, games=3),
        got=TradedSide(players=got, player_ids=got, scored=55.0, games=3),
    )


class _Log:
    def __init__(self, *trades: LoggedTrade) -> None:
        self.trades = trades

    def trades_made(self, league_id: str) -> TradeLog:
        return TradeLog(trades=list(self.trades))


def _kept(at: datetime = MADE - timedelta(days=1)) -> KeptVerdicts:
    return KeptVerdicts(FakeVerdictStore(), "nfl-sleeper", clock=lambda: at)


def test_a_trade_evaluated_as_an_offer_carries_the_call_given_then() -> None:
    kept = _kept()
    kept.keep("L1", Offer(team_id="b", giving_ids=["x2", "x1"], receiving_ids=["y"]), _verdict("close"))

    [trade] = ReviewTradesEngine(_Log(_trade(["x1", "x2"], ["y"])), verdicts=kept).log("L1").trades

    assert trade.verdict is not None
    assert (trade.verdict.call, trade.verdict.playoffs_change) == ("close", 0.04)


def test_a_trade_never_evaluated_has_no_call() -> None:
    kept = _kept()
    kept.keep("L1", Offer(team_id="b", giving_ids=["x1"], receiving_ids=["z"]), _verdict())

    [trade] = ReviewTradesEngine(_Log(_trade(["x1"], ["y"])), verdicts=kept).log("L1").trades

    assert trade.verdict is None


def test_a_call_made_after_the_trade_went_through_is_not_its_call() -> None:
    kept = _kept(at=MADE + timedelta(days=2))
    kept.keep("L1", Offer(team_id="b", giving_ids=["x1"], receiving_ids=["y"]), _verdict())

    [trade] = ReviewTradesEngine(_Log(_trade(["x1"], ["y"])), verdicts=kept).log("L1").trades

    assert trade.verdict is None


def test_evaluating_the_same_offer_again_keeps_only_the_latest_call() -> None:
    kept = _kept()
    offer = Offer(team_id="b", giving_ids=["x1"], receiving_ids=["y"])

    kept.keep("L1", offer, _verdict("decline"))
    kept.keep("L1", offer, _verdict("accept"))

    assert [v.call for v in kept.of("L1")] == ["accept"]


def test_only_the_latest_calls_are_kept() -> None:
    kept = _kept()

    for n in range(KEPT + 5):
        kept.keep("L1", Offer(team_id="b", giving_ids=[f"x{n}"], receiving_ids=["y"]), _verdict())

    calls = kept.of("L1")
    assert len(calls) == KEPT and calls[-1].giving_ids == [f"x{KEPT + 4}"]
