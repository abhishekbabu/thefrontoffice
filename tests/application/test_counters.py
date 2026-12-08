"""Tests for the counters to an offer received: `application/counters.py`.

Seasons are built by hand, as the offer's tests build them: three teams racing for one place.
"""

import pytest

from thefrontoffice.application.counters import CounterOfferEngine, pitch
from thefrontoffice.domain.errors import InvalidRequestError, TradingClosedError
from thefrontoffice.domain.models import (
    Build,
    Counters,
    Fixture,
    Offer,
    PlayerRef,
    PriceCurve,
    SeasonInput,
    TeamNeeds,
    TeamRecord,
    TeamWeek,
    TradeMarket,
    TradeOption,
)

FIXTURES = (Fixture(10, "a", "b"), Fixture(11, "a", "c"), Fixture(11, "b", "c"), Fixture(12, "b", "c"))
RACE = SeasonInput(
    teams=tuple(TeamRecord(t, t.upper(), 5, 0, 0, 0.0) for t in "abc"),
    fixtures=FIXTURES,
    scoring=tuple(TeamWeek(t, w, 100.0, 20.0) for t in "abc" for w in (10, 11, 12)),
    spots=1,
    mine="a",
    week=10,
    seed=3,
)

OFFER = Offer(team_id="b", giving_ids=["reaves"], receiving_ids=["mcdaniels"])


def _counter(
    mine: float, theirs: float = 1.0, *, give: tuple[str, ...] = ("reaves",), get: tuple[str, ...] = ("mcdaniels", "x")
) -> TradeOption:
    return TradeOption(
        team_id="b",
        giving=give,
        receiving=get,
        giving_ids=give,
        receiving_ids=get,
        points=mine - 100,
        their_points=theirs,
        scoring=tuple(TeamWeek(t, w, m, 20.0) for t, m in (("a", mine), ("b", 100.0)) for w in (10, 11, 12)),
        their_margins=(("FT%", 0.06), ("PTS", -0.03)),
    )


class _Counters:
    def __init__(self, *options: TradeOption, closed: bool = False) -> None:
        self.options = options
        self.closed = closed

    def counter_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        if self.closed:
            return None
        return TradeMarket(season=RACE, options=self.options, regular_weeks=3, playoff_weeks=0, measure="categories")


NEEDS = TeamNeeds(team_id="b", team="B", format="categories", weak=["FT%", "PTS"], spare=["REB"])


def _counters(provider: _Counters, needs: list[TeamNeeds] | None = None) -> Counters:
    return CounterOfferEngine(provider, needs=lambda _: needs or [NEEDS]).counters("L1", OFFER)


def test_counters_worth_sending_come_back_best_for_you_first_each_pitched_on_their_needs() -> None:
    found = _counters(_Counters(_counter(108), _counter(115, get=("mcdaniels", "braun"))))

    assert [c.idea.receiving for c in found.counters] == [["mcdaniels", "braun"], ["mcdaniels", "x"]]
    assert all(c.idea.playoffs_change > 0 for c in found.counters)
    assert found.counters[0].pitch and "FT%" in found.counters[0].pitch[0]
    assert "PTS" not in found.counters[0].pitch[0]


def test_a_counter_the_other_side_gains_nothing_from_is_not_sent() -> None:
    assert _counters(_Counters(_counter(115, theirs=0.0))).counters == []


def test_a_counter_that_does_nothing_for_you_is_not_sent() -> None:
    assert _counters(_Counters(_counter(100))).counters == []


def test_a_league_taking_no_trades_refuses_counters() -> None:
    with pytest.raises(TradingClosedError):
        _counters(_Counters(closed=True))


def test_an_offer_without_two_sides_is_refused_before_any_counter_is_searched() -> None:
    engine = CounterOfferEngine(_Counters(closed=True), needs=lambda _: [])

    with pytest.raises(InvalidRequestError):
        engine.counters("L1", Offer(team_id="b", giving_ids=[], receiving_ids=["x"]))


def test_a_counter_sending_them_more_than_it_takes_frees_a_spot_for_one_due_back() -> None:
    crunched = NEEDS.model_copy(
        update={"weak": [], "crunch": [PlayerRef(player_id="k", name="Kawhi", detail="back ~12 Dec")]}
    )

    said = pitch(_counter(110), crunched, "categories")

    assert len(said) == 1 and "Kawhi" in said[0]


def test_a_counter_with_no_needs_read_has_no_pitch() -> None:
    assert pitch(_counter(110), None, "points") == []


def test_counters_are_judged_on_the_curve_fit_across_every_league_where_one_is_wired() -> None:
    curve = PriceCurve(spread=5.0, trades=20, leagues=3, fitted=True)
    provider = _Counters(_counter(108))

    wired = CounterOfferEngine(provider, needs=lambda _: [NEEDS], curve=lambda: curve).counters("L1", OFFER)

    assert wired == _counters(provider)
