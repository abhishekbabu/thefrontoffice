"""Tests for fitting how managers price names: `application/pricing.py`.

The evidence below is built so its trades are even under a known curve — a spread of 6 and a depth share of 0.3 —
in a category league of ten teams of thirteen and a points league of twelve teams of ten, so a fit can be checked
against the curve that made them.
"""

import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from thefrontoffice.application import pricing
from thefrontoffice.application.pricing import PriceCurves, PricedLeagues, fit_curve, priced_with
from thefrontoffice.application.weighting import fit_weights
from thefrontoffice.domain.errors import PlatformError
from thefrontoffice.domain.models import DEFAULT_CURVE, PastTrade, PerceivedMarket, PriceCurve, SeasonInput, TradeMarket
from thefrontoffice.domain.models.acceptance import Moves
from thefrontoffice.domain.ports import LeagueRef

TRUE = PriceCurve(spread=6.0, depth=0.3)


def _even_for(rank: float, rostered: int, partner: float) -> float:
    """The rank of the second player a side giving `rank` for one at `partner` needs, for the two to be even under
    `TRUE`: his price is what the partner leaves short, over the depth share."""
    price = math.exp(-TRUE.spread * (rank - 1) / rostered)
    short = price - math.exp(-TRUE.spread * (partner - 1) / rostered)
    return 1 + -math.log(short / TRUE.depth) * rostered / TRUE.spread


def _league(rostered: int, stars: list[float], prefix: str) -> PerceivedMarket:
    """A league whose managers made one even two-for-one and one even swap per star."""
    ranks: dict[str, float] = {}
    completed: list[Moves] = []
    for i, star in enumerate(stars):
        partner = star + 6
        ranks |= {f"{prefix}s{i}": star, f"{prefix}p{i}": partner, f"{prefix}d{i}": _even_for(star, rostered, partner)}
        completed.append(((f"{prefix}s{i}",), (f"{prefix}p{i}", f"{prefix}d{i}")))
        ranks |= {f"{prefix}a{i}": star + 20, f"{prefix}b{i}": star + 20.5}
        completed.append(((f"{prefix}a{i}",), (f"{prefix}b{i}",)))
    return PerceivedMarket(ranks=ranks, rostered=rostered, completed=tuple(completed))


CATEGORY = _league(130, [3.0, 9.0, 15.0, 22.0], "c")
POINTS = _league(120, [2.0, 7.0, 12.0, 18.0, 25.0], "p")


def test_too_few_trades_keep_the_hand_set_curve_and_say_how_many() -> None:
    few = PerceivedMarket(ranks={"a": 1.0, "b": 2.0}, rostered=130, completed=((("a",), ("b",)),))

    curve = fit_curve([few])

    assert (curve.spread, curve.depth, curve.fitted) == (DEFAULT_CURVE.spread, DEFAULT_CURVE.depth, False)
    assert (curve.trades, curve.leagues) == (1, 1)


@pytest.mark.parametrize("league", [CATEGORY, POINTS], ids=["category", "points"])
def test_a_leagues_trades_pull_the_curve_toward_the_one_that_made_them_even(league: PerceivedMarket) -> None:
    curve = fit_curve([league])

    assert curve.fitted and curve.trades == len(league.completed) and curve.leagues == 1
    assert DEFAULT_CURVE.spread < curve.spread <= TRUE.spread
    assert TRUE.depth <= curve.depth < DEFAULT_CURVE.depth


def test_trades_across_leagues_are_fit_together_and_pull_further_than_either() -> None:
    alone = fit_curve([CATEGORY])
    pooled = fit_curve([CATEGORY, POINTS])

    assert pooled.trades == alone.trades + len(POINTS.completed) and pooled.leagues == 2
    assert pooled.spread >= alone.spread and pooled.depth <= alone.depth


def test_with_no_shrinking_the_fit_finds_the_curve_its_trades_were_made_on() -> None:
    curve = fit_curve([CATEGORY, POINTS], prior=0)

    assert (curve.spread, curve.depth) == pytest.approx((TRUE.spread, TRUE.depth), abs=0.51)


def test_an_auction_sets_the_spread_its_prices_fall_by() -> None:
    prices = tuple(60 * math.exp(-5.0 * i / 130) for i in range(40))
    auction = PerceivedMarket(ranks={}, rostered=130, draft_prices=prices)

    curve = fit_curve([auction])

    assert curve.fitted and curve.spread == pytest.approx(5.0) and curve.depth == DEFAULT_CURVE.depth


def test_a_short_auction_sets_nothing() -> None:
    short = PerceivedMarket(ranks={}, rostered=130, draft_prices=(50.0, 20.0))

    assert not fit_curve([short]).fitted


def _market(perceived: PerceivedMarket | None) -> TradeMarket:
    season = SeasonInput(teams=(), fixtures=(), scoring=(), spots=0, mine="t.1", week=1)
    return TradeMarket(season=season, options=(), regular_weeks=0, playoff_weeks=0, perceived=perceived)


def test_a_market_is_priced_on_the_curve_where_it_prices_names_and_left_alone_where_not() -> None:
    curve = PriceCurve(spread=5.0, fitted=True, trades=8, leagues=2)

    priced = priced_with(_market(CATEGORY), curve)

    assert priced.perceived is not None and priced.perceived.curve == curve
    assert priced_with(_market(None), curve).perceived is None
    assert priced_with(_market(CATEGORY), None).perceived == CATEGORY


class _Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 7, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def test_the_curve_is_fit_across_every_league_once_and_again_only_once_it_is_old() -> None:
    reads: list[str] = []

    def perceived(league_id: str) -> PerceivedMarket | None:
        reads.append(league_id)
        return {"cat": CATEGORY, "pts": POINTS}.get(league_id)

    source = PricedLeagues(
        key="nba-yahoo",
        leagues=lambda: [LeagueRef("cat", "Cats"), LeagueRef("pts", "Points"), LeagueRef("none", "Unpriced")],
        perceived=perceived,
    )
    clock = _Clock()
    curves = PriceCurves(lambda: [source], clock=clock)

    first = curves.curve()
    clock.now += timedelta(hours=1)
    again = curves.curve()
    clock.now += pricing.FIT_TTL
    curves.curve()

    assert first == again == fit_curve([CATEGORY, POINTS])
    assert sorted(reads) == sorted(["cat", "pts", "none"] * 2)


def test_a_league_or_competition_that_will_not_load_is_left_out_of_the_fit() -> None:
    def failing(league_id: str) -> PerceivedMarket | None:
        if league_id == "bad":
            raise PlatformError("down")
        return CATEGORY

    def unlisted() -> list[LeagueRef]:
        raise PlatformError("down")

    sources = [
        PricedLeagues(key="ok", leagues=lambda: [LeagueRef("good", "G"), LeagueRef("bad", "B")], perceived=failing),
        PricedLeagues(key="gone", leagues=unlisted, perceived=failing),
    ]

    assert PriceCurves(lambda: sources).curve() == fit_curve([CATEGORY])


def test_no_league_to_read_keeps_the_hand_set_curve() -> None:
    assert PriceCurves(lambda: []).curve() == DEFAULT_CURVE


def test_a_leagues_earlier_seasons_are_fit_on_with_it_as_one_league() -> None:
    current = PerceivedMarket(ranks={}, rostered=130, earlier=(CATEGORY,))

    curve = fit_curve([current])

    assert (curve.trades, curve.leagues) == (fit_curve([CATEGORY]).trades, 1)


def test_the_fit_carries_the_weights_fit_under_it() -> None:
    world = _weighed(CATEGORY)
    source = PricedLeagues(key="nba-yahoo", leagues=lambda: [LeagueRef("cat", "Cats")], perceived=lambda _: world)

    curve = PriceCurves(lambda: [source]).curve()

    assert curve.weights == fit_weights([world], fit_curve([world]))
    assert curve.weights.trades == len(world.history)


def _weighed(league: PerceivedMarket) -> PerceivedMarket:
    """`league` with each completed trade as it stood that day, every player in the league on both rosters."""
    history = tuple(
        PastTrade(
            sides=sides,
            teams=("x", "y"),
            ranks=league.ranks,
            rosters=(tuple(league.ranks), tuple(league.ranks)),
        )
        for sides in league.completed
    )
    return replace(league, history=history)
