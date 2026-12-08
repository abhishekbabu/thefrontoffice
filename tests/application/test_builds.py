"""Tests for a league's build — kept, fitted and what it changes: `application/builds.py`."""

from datetime import UTC, datetime

import pytest
from support.stores import FakeAnswers, FakeBuildStore, FakeUntouchable
from support.wiring import FakeCompetition

from thefrontoffice.application.builds import BuildEngine, Builds, applied
from thefrontoffice.domain.errors import InvalidRequestError, TeamNotFoundError, TradingClosedError, UnsupportedError
from thefrontoffice.domain.models import (
    PLAYER_COLUMN,
    Build,
    CategoryFit,
    LeagueSchedule,
    OfferCall,
    PlayerCard,
    PlayerPage,
    PlayerQuery,
    ScheduleRow,
    Shopping,
    ShopTarget,
    TeamNeeds,
    TradeIdea,
    TradeWindow,
)

ODDS = {"FG%": 0.2, "PTS": 0.6, "REB": 0.55, "AST": 0.3, "BLK": 0.6}


def _card(pid: str, **values: float) -> PlayerCard:
    return PlayerCard(player_id=pid, columns={PLAYER_COLUMN: pid.title()}, values=values)


WIRE = [
    # The wire in the competition's order: an assist man first, a big after him.
    _card("dimer", AST=8.0, REB=2.0, BLK=0.1),
    _card("passer", AST=6.0, REB=3.0, BLK=0.2),
    _card("big", AST=1.0, REB=11.0, BLK=2.0),
    _card("wing", AST=2.0, REB=5.0, BLK=0.8),
]

ROSTER = [
    # His value is mostly assists, which a build punting AST gives up.
    _card("guard", AST=9.0, REB=3.0, BLK=0.2),
    _card("center", AST=1.5, REB=12.0, BLK=2.5),
]

NEEDS = TeamNeeds(team_id="t.1", team="Mine", is_mine=True, format="categories", weak=["AST", "REB"])


class _League(FakeCompetition):
    def __init__(self, season: list[ScheduleRow] | None = None) -> None:
        self.season = season or []
        self.asked: list[PlayerQuery] = []

    def schedule(self, league_id: str) -> LeagueSchedule:
        return LeagueSchedule(season=self.season)

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        self.asked.append(query)
        return PlayerPage(players=WIRE, total=len(WIRE))

    def roster(self, league_id: str) -> list[PlayerCard]:
        return self.mine

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        return self.theirs

    mine: list[PlayerCard] = ROSTER
    theirs: list[PlayerCard] = [_card("wing", REB=6.0)]


class _Odds:
    def __init__(self, odds: dict[str, float] | None = None, *, fails: bool = False) -> None:
        self.odds = odds if odds is not None else ODDS
        self.fails = fails

    def category_odds(self, league_id: str) -> dict[str, float]:
        if self.fails:
            raise UnsupportedError("This league", "a trade search where every category counts in the table")
        return self.odds


class _Needs:
    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        return [NEEDS]


def _engine(
    provider: _League | None = None,
    *,
    odds: _Odds | None = None,
    store: FakeBuildStore | None = None,
    marked: tuple[str, ...] = (),
    needs: bool = True,
    window: TradeWindow | None = None,
) -> BuildEngine:
    return BuildEngine(
        provider or _League(),
        builds=Builds(store or FakeBuildStore(), "nba-yahoo"),
        marks=FakeUntouchable(*marked),
        odds=odds if odds is not None else _Odds(),
        needs=_Needs() if needs else None,
        window=(lambda _: window) if window is not None else None,
    )


SEASON = [
    ScheduleRow(label="Week 1", week=1, categories={"FG%": "lost", "PTS": "won", "AST": "lost"}),
    ScheduleRow(label="Week 2", week=2, categories={"FG%": "lost", "PTS": "won", "AST": "won"}),
]


# ── the plan ────────────────────────────────────────────────────────────


def test_a_plan_fits_the_weeks_left_and_names_the_leagues_categories() -> None:
    plan = _engine().plan("L1")

    assert plan.categories == list(ODDS)
    assert plan.source == "forecast"
    assert plan.fits[0].punted == ["FG%", "AST"]
    assert plan.build == Build()


def test_a_plan_without_the_weeks_left_fits_the_season_so_far() -> None:
    plan = _engine(_League(SEASON), odds=_Odds({})).plan("L1")

    assert (plan.categories, plan.source) == (["FG%", "PTS", "AST"], "season")
    assert plan.fits[0].punted == ["FG%"]


def test_a_plan_whose_weeks_left_cannot_be_read_fits_the_season_so_far() -> None:
    plan = _engine(_League(SEASON), odds=_Odds(fails=True)).plan("L1")

    assert plan.source == "season"


def test_a_points_league_has_an_empty_plan() -> None:
    plan = _engine(_League([ScheduleRow(label="Week 1", week=1, result="101-99")]), odds=_Odds({})).plan("L1")

    assert (plan.categories, plan.fits, plan.changes) == ([], [], [])


def test_the_profile_reads_the_season() -> None:
    profile = _engine(_League(SEASON)).profile("L1")

    assert [(t.name, t.won, t.lost) for t in profile.totals] == [("FG%", 0, 2), ("PTS", 2, 0), ("AST", 1, 1)]


# ── choosing ────────────────────────────────────────────────────────────


def test_a_chosen_build_is_kept_for_the_league_and_read_back() -> None:
    store = FakeBuildStore()
    engine = _engine(store=store)

    engine.choose("L1", Build(punted=["AST", "FG%"]))

    assert engine.plan("L1").build == Build(punted=["FG%", "AST"])
    assert applied(Builds(store, "nba-yahoo"), "L1").punted == ["FG%", "AST"]
    assert applied(Builds(store, "nba-yahoo"), "L2").punted == []


def test_a_build_punting_a_category_the_league_does_not_score_is_refused() -> None:
    with pytest.raises(InvalidRequestError, match="DD"):
        _engine().choose("L1", Build(punted=["DD"]))


def test_a_build_punting_half_the_categories_or_more_is_refused() -> None:
    with pytest.raises(InvalidRequestError, match="more than half"):
        _engine().choose("L1", Build(punted=["FG%", "AST", "BLK"]))


def test_a_points_league_takes_no_build() -> None:
    with pytest.raises(InvalidRequestError):
        _engine(odds=_Odds({})).choose("L1", Build(punted=["RB"]))


def test_without_builds_kept_none_is_applied() -> None:
    assert applied(None, "L1") == Build()


# ── what a build changes ────────────────────────────────────────────────


def test_punting_assists_lifts_a_rebounder_up_the_wire_ranked_by_your_needs() -> None:
    plan = _engine().choose("L1", Build(punted=["AST"]))

    # By AST and REB: big, dimer, passer, wing. By REB alone: big, wing, passer, dimer.
    adds = [change for change in plan.changes if change.kind == "add"]
    assert [(a.player_id, a.places) for a in adds] == [("wing", 2)]


def test_punting_assists_names_the_player_whose_value_rests_on_them_to_sell() -> None:
    plan = _engine().choose("L1", Build(punted=["AST"]))

    sells = [change for change in plan.changes if change.kind == "sell"]
    assert [(s.player_id, s.categories) for s in sells] == [("guard", ["AST"])]


CLOSED = TradeWindow(open=False, closed_because="deadline_passed")


def test_with_trades_closed_a_sell_the_wire_outranks_is_a_drop_candidate() -> None:
    plan = _engine(window=CLOSED).choose("L1", Build(punted=["AST"]))

    assert [(c.kind, c.player_id) for c in plan.changes if c.kind in ("sell", "drop")] == [("drop", "guard")]


class _ThinWire(_League):
    """A wire with nobody who rebounds as he does: under a punt of assists, no free agent ranks above him."""

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        thin = [_card("shooter", AST=1.0, REB=0.5, BLK=0.0)]
        return PlayerPage(players=thin, total=len(thin))


def test_with_trades_closed_a_sell_no_free_agent_outranks_is_not_named() -> None:
    open_plan = _engine(_ThinWire()).choose("L1", Build(punted=["AST"]))
    closed_plan = _engine(_ThinWire(), window=CLOSED).choose("L1", Build(punted=["AST"]))

    assert [c.kind for c in open_plan.changes if c.player_id == "guard"] == ["sell"]
    assert [c for c in closed_plan.changes if c.player_id == "guard"] == []


class _Shooters(_League):
    """Two of yours shooting .600: a specialist on two shots a night, a big on twelve — as the competition reads
    them, the big's FG% moves a team's rate and the specialist's does not."""

    def roster(self, league_id: str) -> list[PlayerCard]:
        rare = _card("specialist", REB=3.0, **{"FG%": 0.6}).model_copy(update={"standing": {"FG%": 0.1, "REB": -0.5}})
        big = _card("big", REB=10.0, **{"FG%": 0.6}).model_copy(update={"standing": {"FG%": 2.0, "REB": 0.4}})
        return [rare, big]


def test_a_sell_reads_a_percentage_by_its_impact_not_the_bare_rate() -> None:
    plan = _engine(_Shooters(), odds=_Odds({"FG%": 0.3, "REB": 0.6, "AST": 0.3, "PTS": 0.6, "BLK": 0.6})).choose(
        "L1", Build(punted=["FG%"])
    )

    sells = [change.player_id for change in plan.changes if change.kind == "sell"]
    assert sells == ["big"]


def test_an_untouchable_is_never_named_to_sell() -> None:
    plan = _engine(marked=("guard",)).choose("L1", Build(punted=["AST"]))

    assert all(change.player_id != "guard" for change in plan.changes)


def test_no_punt_changes_nothing_and_reads_no_wire() -> None:
    provider = _League()

    plan = _engine(provider).plan("L1")

    assert plan.changes == []
    assert provider.asked == []


def test_without_your_needs_a_build_names_no_changes() -> None:
    plan = _engine(needs=False).choose("L1", Build(punted=["AST"]))

    assert plan.changes == []


# ── what a build buys ───────────────────────────────────────────────────


def _target(call: OfferCall, name: str, gives: str = "guard") -> ShopTarget:
    idea = TradeIdea(
        team_id="t.2",
        team="Lizzo",
        giving=[gives.title()],
        receiving=[name],
        giving_ids=[gives],
        receiving_ids=[name.lower()],
        playoffs=0.6,
        playoffs_change=0.04,
        their_playoffs_change=0.01,
        points=0.3,
        their_points=0.2,
        total=3.0,
    )
    fit = [
        CategoryFit(name="REB", before=0.55, standing="close", change=0.06),
        CategoryFit(name="BLK", before=0.6, standing="close", change=0.03),
        CategoryFit(name="PTS", before=0.6, standing="close", change=-0.02),
    ]
    return ShopTarget(call=call, idea=idea, fit=fit)


class _Shop:
    """Each player's shop, by id: the targets a trade giving him finds; nobody named finds none."""

    def __init__(self, targets: dict[str, list[ShopTarget]] | None = None, *, closed: bool = False) -> None:
        self.targets = targets or {}
        self.closed = closed
        self.asked: list[str] = []

    def __call__(self, league_id: str, player_id: str) -> Shopping:
        self.asked.append(player_id)
        if self.closed:
            raise TradingClosedError()
        return Shopping(player_id=player_id, targets=self.targets.get(player_id, []))


DIMERS = [
    _card(pid, AST=float(assists), REB=2.0, BLK=0.1)
    for pid, assists in (("guard", 11), ("point", 10), ("combo", 9), ("backup", 8.5))
]
"""Four of yours whose value is all assists, best first: each one a build punting AST would sell."""


def _buying(
    shop: _Shop,
    *,
    answers: FakeAnswers | None = None,
    day: int = 7,
    league: _League | None = None,
    window: TradeWindow | None = None,
) -> BuildEngine:
    store = FakeBuildStore()
    Builds(store, "nba-yahoo").save("L1", Build(punted=["AST"]))
    return BuildEngine(
        league or _League(),
        builds=Builds(store, "nba-yahoo"),
        marks=FakeUntouchable(),
        odds=_Odds(),
        needs=_Needs(),
        shop=shop,
        window=(lambda _: window) if window is not None else None,
        answers=answers,
        clock=lambda: datetime(2026, 12, day, tzinfo=UTC),
    )


def test_a_build_buys_the_first_target_the_other_side_takes_for_its_player_to_sell() -> None:
    shop = _Shop({"guard": [_target("decline", "Bad"), _target("accept", "Wing")]})

    (buy,) = _buying(shop).buys("L1").buys

    assert shop.asked == ["guard"]
    assert (buy.kind, buy.name, buy.team, buy.team_id, buy.gives) == ("buy", "Wing", "Lizzo", "t.2", "Guard")
    assert buy.categories == ["REB", "BLK"]


def test_a_buy_tries_the_next_player_to_sell_where_the_first_has_no_taker() -> None:
    league = _League()
    league.mine = DIMERS
    shop = _Shop({"combo": [_target("accept", "Wing", gives="combo")]})

    (buy,) = _buying(shop, league=league).buys("L1").buys

    assert shop.asked == ["guard", "point", "combo"]
    assert buy.gives == "Combo"


def test_a_buy_searches_three_players_to_sell_at_most() -> None:
    league = _League()
    league.mine = DIMERS
    shop = _Shop({"backup": [_target("accept", "Wing", gives="backup")]})

    assert _buying(shop, league=league).buys("L1").buys == []
    assert shop.asked == ["guard", "point", "combo"]


def test_a_buy_is_kept_while_both_rosters_and_the_day_hold() -> None:
    shop, answers = _Shop({"guard": [_target("accept", "Wing")]}), FakeAnswers()

    _buying(shop, answers=answers).buys("L1")
    _buying(shop, answers=answers).buys("L1")
    _buying(shop, answers=answers, day=8).buys("L1")

    assert shop.asked == ["guard", "guard"]


def test_a_move_on_your_roster_searches_the_buy_again_the_same_day() -> None:
    shop, answers, league = _Shop({"guard": [_target("accept", "Wing")]}), FakeAnswers(), _League()
    _buying(shop, answers=answers, league=league).buys("L1")

    league.mine = [*ROSTER, _card("added", REB=4.0)]
    _buying(shop, answers=answers, league=league).buys("L1")

    assert shop.asked == ["guard", "guard"]


def test_a_move_on_the_partners_roster_searches_the_buy_again_the_same_day() -> None:
    shop, answers, league = _Shop({"guard": [_target("accept", "Wing")]}), FakeAnswers(), _League()
    _buying(shop, answers=answers, league=league).buys("L1")

    league.theirs = []
    _buying(shop, answers=answers, league=league).buys("L1")

    assert shop.asked == ["guard", "guard"]


class _Unread(_League):
    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        raise TeamNotFoundError(team_id=team_id)


def test_a_buy_whose_rosters_will_not_load_is_not_kept() -> None:
    shop, answers = _Shop({"guard": [_target("accept", "Wing")]}), FakeAnswers()

    _buying(shop, answers=answers, league=_Unread()).buys("L1")
    (buy,) = _buying(shop, answers=answers, league=_Unread()).buys("L1").buys

    assert buy.name == "Wing"
    assert shop.asked == ["guard", "guard"]


def test_no_trade_worth_offering_or_trading_closed_buys_nothing() -> None:
    assert _buying(_Shop({"guard": [_target("decline", "Bad")]})).buys("L1").buys == []
    assert _buying(_Shop(closed=True)).buys("L1").buys == []


def test_a_closed_trade_window_buys_nothing_and_shops_no_one() -> None:
    shop, answers = _Shop({"guard": [_target("accept", "Wing")]}), FakeAnswers()
    closed = TradeWindow(open=False, closed_because="deadline_passed")

    assert _buying(shop, answers=answers, window=closed).buys("L1").buys == []
    assert shop.asked == []
    assert _buying(shop, answers=answers, window=TradeWindow(open=True)).buys("L1").buys != []


def test_no_punt_or_no_shop_buys_nothing() -> None:
    assert _engine().buys("L1").buys == []
    shop = _Shop({"guard": [_target("accept", "Wing")]})
    engine = _buying(shop)
    engine.builds.save("L1", Build())
    assert engine.buys("L1").buys == []
    assert shop.asked == []
