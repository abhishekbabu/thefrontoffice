"""Tests for an offer received, priced as a trade: `application/offers.py`.

Seasons are built by hand, as the market's tests build them: three teams racing for one place, or one team
already through, so each test can say which way the call must go.
"""

import pytest
from support.stores import FakeUntouchable, FakeVerdictStore

from thefrontoffice.application.offers import EvaluateOfferEngine
from thefrontoffice.application.trade_log import KeptVerdicts
from thefrontoffice.domain.errors import InvalidRequestError, TradingClosedError
from thefrontoffice.domain.models import (
    Build,
    CategoryFit,
    Fixture,
    Offer,
    OfferVerdict,
    PerceivedMarket,
    PriceCurve,
    SeasonInput,
    TeamRecord,
    TeamWeek,
    TradeMarket,
    TradeOption,
)


def _team(team_id: str, wins: int) -> TeamRecord:
    return TeamRecord(team_id=team_id, name=team_id.upper(), wins=wins, losses=0, ties=0, points_for=0.0)


def _season(wins: dict[str, int]) -> SeasonInput:
    fixtures = (Fixture(10, "a", "b"), Fixture(11, "a", "c"), Fixture(11, "b", "c"), Fixture(12, "b", "c"))
    weeks = {f.week for f in fixtures}
    return SeasonInput(
        teams=tuple(_team(team, won) for team, won in wins.items()),
        fixtures=fixtures,
        scoring=tuple(TeamWeek(team, week, 100.0, 20.0) for team in wins for week in weeks),
        spots=1,
        mine="a",
        week=10,
        seed=3,
    )


RACE = _season({"a": 5, "b": 5, "c": 5})
SAFE = _season({"a": 9, "b": 2, "c": 2})


def _option(
    mine: float,
    *,
    playoff: float | None = None,
    season: SeasonInput = RACE,
    fit: tuple[CategoryFit, ...] = (),
) -> TradeOption:
    """The offer of B's Y for your X, moving your mean to `mine` in every week left."""
    weeks = {f.week for f in season.fixtures}
    return TradeOption(
        team_id="b",
        giving=("X (SF)",),
        receiving=("Y (SF)",),
        giving_ids=("x",),
        receiving_ids=("y",),
        points=mine - 100,
        their_points=0.0,
        playoff_points=playoff,
        scoring=tuple(TeamWeek(t, w, mean, 20.0) for t, mean in (("a", mine), ("b", 100.0)) for w in weeks),
        fit=fit,
    )


class _Offers:
    """An `OfferProvider` pricing every offer as `option`, or none where trading is closed."""

    def __init__(
        self, option: TradeOption | None, season: SeasonInput = RACE, perceived: PerceivedMarket | None = None
    ) -> None:
        self.option = option
        self.season = season
        self.perceived = perceived
        self.asked: list[Offer] = []

    def offer_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket | None:
        self.asked.append(offer)
        if self.option is None:
            return None
        return TradeMarket(
            season=self.season, options=(self.option,), regular_weeks=3, playoff_weeks=3, perceived=self.perceived
        )


OFFER = Offer(team_id="b", giving_ids=["x"], receiving_ids=["y"])


def _evaluate(provider: _Offers, *marked: str, offer: Offer = OFFER, kept: KeptVerdicts | None = None) -> OfferVerdict:
    verdicts = kept or KeptVerdicts(FakeVerdictStore(), "nba-yahoo")
    return EvaluateOfferEngine(provider, marks=FakeUntouchable(*marked), verdicts=verdicts).evaluate("L1", offer)


def test_an_offer_that_raises_your_playoff_chance_is_accepted() -> None:
    verdict = _evaluate(_Offers(_option(115)))

    assert verdict.call == "accept"
    assert verdict.idea.playoffs_change > 0 and verdict.idea.team == "B"


def test_an_offer_that_lowers_your_playoff_chance_is_declined() -> None:
    verdict = _evaluate(_Offers(_option(85)))

    assert verdict.call == "decline" and verdict.idea.playoffs_change < 0


def test_an_offer_that_moves_nothing_is_close() -> None:
    assert _evaluate(_Offers(_option(100))).call == "close"


def test_a_safe_team_reads_the_points_over_the_rest_of_the_season() -> None:
    """Through already, its playoff chance cannot move; what the weeks left gain decides it."""
    verdict = _evaluate(_Offers(_option(95, playoff=-5.0, season=SAFE), season=SAFE))

    assert (verdict.decided_by, verdict.call) == ("total", "decline")


def test_an_accept_they_would_never_agree_to_stays_an_accept_and_says_it_is_a_long_shot() -> None:
    """Your late name for their first-rounder: good for you, and nothing they would take."""
    names = PerceivedMarket(ranks={"x": 55.0, "y": 8.0}, rostered=130)

    verdict = _evaluate(_Offers(_option(115), perceived=names))

    assert verdict.call == "accept"
    assert verdict.idea.acceptance is not None and verdict.idea.acceptance.likelihood == "long_shot"


def test_an_offer_on_even_names_their_lineup_does_not_gain_on_is_a_maybe() -> None:
    names = PerceivedMarket(ranks={"x": 55.0, "y": 52.0}, rostered=130)

    verdict = _evaluate(_Offers(_option(115), perceived=names))

    assert verdict.idea.acceptance is not None and verdict.idea.acceptance.likelihood == "maybe"


def test_an_offer_asking_for_an_untouchable_is_flagged_not_refused() -> None:
    verdict = _evaluate(_Offers(_option(115)), "x")

    assert verdict.untouchable == ["X (SF)"]
    assert verdict.call == "accept"


def test_category_fit_lists_the_categories_you_lose_most_first() -> None:
    fit = (
        CategoryFit(name="PTS", before=0.7, standing="close", change=-0.05),
        CategoryFit(name="REB", before=0.3, standing="close", change=0.1),
    )

    verdict = _evaluate(_Offers(_option(115, fit=fit)))

    assert [line.name for line in verdict.fit] == ["REB", "PTS"]


def test_a_league_taking_no_trades_refuses_the_offer() -> None:
    with pytest.raises(TradingClosedError):
        _evaluate(_Offers(None))


@pytest.mark.parametrize(
    "offer",
    [
        Offer(team_id="b", giving_ids=[], receiving_ids=["y"]),
        Offer(team_id="b", giving_ids=["x"], receiving_ids=[]),
        Offer(team_id="b", giving_ids=["x"], receiving_ids=["x"]),
    ],
)
def test_an_offer_without_two_sides_is_refused_before_it_is_priced(offer: Offer) -> None:
    provider = _Offers(_option(115))

    with pytest.raises(InvalidRequestError):
        _evaluate(provider, offer=offer)
    assert provider.asked == []


def test_pricing_an_offer_keeps_no_call() -> None:
    kept = KeptVerdicts(FakeVerdictStore(), "nba-yahoo")

    _evaluate(_Offers(_option(115)), kept=kept)

    assert kept.of("L1") == []


def test_an_offer_recorded_as_received_keeps_its_call_for_the_trade_it_may_become() -> None:
    kept = KeptVerdicts(FakeVerdictStore(), "nba-yahoo")
    engine = EvaluateOfferEngine(_Offers(_option(115)), marks=FakeUntouchable(), verdicts=kept)

    called = engine.record("L1", OFFER)

    [verdict] = kept.of("L1")
    assert (verdict.call, verdict.giving_ids, verdict.receiving_ids) == (called.call, ["x"], ["y"])
    assert verdict.call == "accept"


def test_an_offer_refused_before_pricing_records_nothing() -> None:
    kept = KeptVerdicts(FakeVerdictStore(), "nba-yahoo")
    engine = EvaluateOfferEngine(_Offers(None), marks=FakeUntouchable(), verdicts=kept)

    with pytest.raises(TradingClosedError):
        engine.record("L1", OFFER)

    assert kept.of("L1") == []


def test_an_offer_is_judged_on_the_curve_fit_across_every_league() -> None:
    names = PerceivedMarket(ranks={"x": 55.0, "y": 8.0}, rostered=130)
    flat = PriceCurve(spread=0.5, trades=20, leagues=3, fitted=True)
    provider = _Offers(_option(115), perceived=names)
    engine = EvaluateOfferEngine(
        provider, marks=FakeUntouchable(), verdicts=KeptVerdicts(FakeVerdictStore(), "nba-yahoo"), curve=lambda: flat
    )

    verdict = engine.evaluate("L1", OFFER)

    assert verdict.idea.acceptance is not None and verdict.idea.acceptance.likelihood != "long_shot"
    assert verdict.idea.acceptance.reasons[-2:] == [flat.reason, flat.weights.reason]
