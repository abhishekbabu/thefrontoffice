"""Tests for shopping one of your players: `application/shopping.py`.

Seasons are built by hand, as the counters' tests build them: three teams racing for one place.
"""

import pytest
from support.stores import FakeBuildStore, FakeUntouchable

from thefrontoffice.application.builds import Builds
from thefrontoffice.application.shopping import TARGETS_SHOWN, ShopEngine
from thefrontoffice.domain.errors import TradingClosedError
from thefrontoffice.domain.models import (
    Build,
    CategoryFit,
    Fixture,
    PerceivedMarket,
    PriceCurve,
    SeasonInput,
    Shopping,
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

LOW, HIGH = (
    CategoryFit(name="AST", before=0.3, standing="lost", change=0.05),
    CategoryFit(name="PTS", before=0.7, standing="safe", change=-0.01),
)


def _target(
    mine: float, *, team: str = "b", get: str = "y", theirs: float = 1.0, give: tuple[str, ...] = ("x",)
) -> TradeOption:
    """X for `get` from `team`, moving your mean to `mine` in every week left."""
    return TradeOption(
        team_id=team,
        giving=tuple(f"{pid.upper()} (SF)" for pid in give),
        receiving=(f"{get.upper()} (SF)",),
        giving_ids=give,
        receiving_ids=(get,),
        points=mine - 100,
        their_points=theirs,
        scoring=tuple(TeamWeek(t, w, m, 20.0) for t, m in (("a", mine), (team, 100.0)) for w in (10, 11, 12)),
        fit=(HIGH, LOW),
        their_margins=(("FT%", 0.06),),
    )


class _Shop:
    def __init__(self, *options: TradeOption, closed: bool = False, perceived: PerceivedMarket | None = None) -> None:
        self.options = options
        self.closed = closed
        self.perceived = perceived
        self.asked: list[tuple[str, str | None]] = []

    def shop_market(
        self, league_id: str, player_id: str, team_id: str | None = None, build: Build | None = None
    ) -> TradeMarket | None:
        self.asked.append((player_id, team_id))
        self.build = build
        if self.closed:
            return None
        return TradeMarket(
            season=RACE,
            options=self.options,
            regular_weeks=3,
            playoff_weeks=0,
            measure="categories",
            perceived=self.perceived,
        )


NEEDS = TeamNeeds(team_id="b", team="B", format="categories", weak=["FT%"], spare=["AST"])


def _shop(provider: _Shop, *, marked: tuple[str, ...] = (), team: str | None = None) -> Shopping:
    engine = ShopEngine(provider, marks=FakeUntouchable(*marked), needs=lambda _: [NEEDS])
    return engine.shop("L1", "x", team)


def test_targets_come_back_accepts_first_each_called_as_an_offer_and_pitched_on_their_needs() -> None:
    found = _shop(_Shop(_target(90, get="bad"), _target(108, get="good"), _target(115, get="best", team="c")))

    assert [t.idea.receiving_ids for t in found.targets] == [["best"], ["good"], ["bad"]]
    assert [t.call for t in found.targets] == ["accept", "accept", "decline"]
    assert found.player == "X (SF)" and found.measure == "categories"
    assert found.targets[1].pitch and "FT%" in found.targets[1].pitch[0]


def test_each_target_lists_your_categories_weakest_first() -> None:
    [target] = _shop(_Shop(_target(110))).targets

    assert [f.name for f in target.fit] == ["AST", "PTS"]


def test_two_ways_to_get_the_same_player_are_one_target_the_better_for_you() -> None:
    found = _shop(_Shop(_target(104), _target(112, give=("x", "z"))))

    [target] = found.targets
    assert target.idea.giving_ids == ["x", "z"]


def test_a_trade_the_other_sides_lineup_loses_on_is_no_target() -> None:
    assert _shop(_Shop(_target(115, theirs=-0.5))).targets == []


def test_a_trade_the_other_side_gains_nothing_from_is_a_maybe_listed_after_the_likely() -> None:
    found = _shop(_Shop(_target(115, get="even", theirs=0.0), _target(108, get="gains")))

    assert [t.idea.receiving_ids for t in found.targets] == [["gains"], ["even"]]
    assert [t.idea.acceptance.likelihood for t in found.targets if t.idea.acceptance] == ["likely", "maybe"]


def test_a_target_whose_names_they_would_never_give_is_dropped() -> None:
    star = PerceivedMarket(ranks={"x": 60.0, "star": 5.0, "peer": 58.0}, rostered=130)
    found = _shop(_Shop(_target(120, get="star"), _target(106, get="peer"), perceived=star))

    assert [t.idea.receiving_ids for t in found.targets] == [["peer"]]


def test_a_shop_lists_a_bounded_number_of_targets() -> None:
    many = [_target(101 + n, get=f"p{n}") for n in range(TARGETS_SHOWN + 3)]

    assert len(_shop(_Shop(*many)).targets) == TARGETS_SHOWN


def test_one_team_is_asked_for_when_named() -> None:
    provider = _Shop(_target(110))

    _shop(provider, team="b")

    assert provider.asked == [("x", "b")]


def test_an_untouchable_is_never_shopped_and_nothing_is_searched() -> None:
    provider = _Shop(_target(110))

    found = _shop(provider, marked=("x",))

    assert found.untouchable and found.targets == [] and provider.asked == []


def test_a_league_taking_no_trades_refuses_to_shop() -> None:
    with pytest.raises(TradingClosedError):
        _shop(_Shop(closed=True))


def test_a_shop_is_priced_under_the_leagues_build_and_says_so() -> None:
    store = FakeBuildStore()
    Builds(store, "nba-yahoo").save("L1", Build(punted=["FG%"]))
    provider = _Shop()
    engine = ShopEngine(provider, marks=FakeUntouchable(), needs=lambda _: [NEEDS], builds=Builds(store, "nba-yahoo"))

    shopping = engine.shop("L1", "x")

    assert provider.build == Build(punted=["FG%"])
    assert shopping.punted == ["FG%"]


def test_a_target_is_judged_on_the_curve_fit_across_every_league() -> None:
    """A flat enough curve keeps a star they would give on a hand-set one."""
    star = PerceivedMarket(ranks={"x": 60.0, "star": 5.0, "peer": 58.0}, rostered=130)
    flat = PriceCurve(spread=0.5, trades=20, leagues=3, fitted=True)
    provider = _Shop(_target(120, get="star"), _target(106, get="peer"), perceived=star)

    found = ShopEngine(provider, marks=FakeUntouchable(), needs=lambda _: [NEEDS], curve=lambda: flat).shop("L1", "x")

    assert ["star"] in [t.idea.receiving_ids for t in found.targets]
