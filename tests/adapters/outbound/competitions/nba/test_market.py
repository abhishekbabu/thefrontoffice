"""Tests for the basketball trades worth offering: `nba/market.py`.

Leagues here are built by hand: who plays which nights, and what a game of each
player gives. Two slots a night, so a third player on the same nights as two
better ones sits — the lineup fit most basketball trades are made of.
"""

from dataclasses import replace
from datetime import date, timedelta

import pytest
from support.nba import make_player

from thefrontoffice.adapters.outbound.competitions.nba.market import (
    THEIR_GAIN,
    League,
    Week,
    build,
    counter,
    odds,
    offer,
    shop,
)
from thefrontoffice.adapters.outbound.competitions.nba.rules import BLOCKS
from thefrontoffice.adapters.outbound.competitions.nba.strength import POINTS, Profile, Scored, Totals, Uncertainty
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooPlayer
from thefrontoffice.domain.errors import PlayerNotFoundError, TeamNotFoundError
from thefrontoffice.domain.models import Offer, Stat, TeamRecord, TradeMarket, TradeOption, standing

EARLY, LATE = "early", "late"
"""Clubs that play the first three nights of every week, and the next three."""

VALUES = {"m1": 30.0, "m2": 30.0, "m3": 20.0, "b1": 25.0, "b2": 15.0, "b3": 5.0, "c1": 10.0, "fa": 8.0}
"""A game of each, in fantasy points: yours (m), your partner's (b), the third team's (c), a free agent."""

EXACT = Uncertainty(missed=0.0, form={}, rate={}, game={})
"""A week that is exactly its games: what a trade's arithmetic here is checked under."""

CLUBS = {"m1": EARLY, "m2": EARLY, "m3": EARLY, "b1": LATE, "b2": LATE, "b3": LATE, "c1": EARLY, "fa": LATE}


def _player(key: str, slot: str = "BN", status: str = "") -> YahooPlayer:
    return make_player(key.upper(), position="SF", team=CLUBS[key], key=key, selected_position=slot, status=status)


def _nights(week: int, club: str) -> frozenset[date]:
    monday = date(2026, 11, 16) + timedelta(weeks=week - 5)
    first = 0 if club == EARLY else 3
    return frozenset(monday + timedelta(days=first + n) for n in range(3))


def _week(week: int, pairs: list[tuple[str, str]], keys: list[str]) -> Week:
    return Week(week=week, days={key: _nights(week, CLUBS[key]) for key in keys}, pairs=pairs)


def _points(value: float) -> Profile:
    return Profile(value=value, mean={POINTS: value}, variance={POINTS: 4.0})


def _league(
    rosters: dict[str, list[YahooPlayer]] | None = None,
    *,
    wire: list[YahooPlayer] | None = None,
    roster_size: int = 0,
    profiles: dict[str, Profile] | None = None,
    categories: tuple[Scored, ...] = (),
    current: int = 5,
    banked: dict[str, Totals] | None = None,
    uncertainty: Uncertainty = EXACT,
) -> League:
    rosters = rosters or {
        "a": [_player("m1"), _player("m2"), _player("m3")],
        "b": [_player("b1"), _player("b2"), _player("b3")],
        "c": [_player("c1")],
    }
    wire = wire or []
    keys = [p.player_key for players in [*rosters.values(), wire] for p in players]
    pairs = {5: [("a", "c")], 6: [("a", "b")], 7: [("a", "c")], 8: []}
    return League(
        mine="a",
        teams=[TeamRecord(team, team.upper(), 2, 2, 0, 0.0) for team in rosters],
        rosters=rosters,
        profiles=profiles or {key: _points(VALUES[key]) for key in keys},
        weeks=[_week(week, pairs[week], keys) for week in range(current, 9)],
        playoff_start=8,
        spots=2,
        slots=2,
        roster_size=roster_size,
        categories=categories,
        banked=banked or {},
        wire=wire,
        seed=1,
        uncertainty=uncertainty,
    )


def _market(league: League) -> TradeMarket:
    market = build(league)
    assert market is not None
    return market


def _trade(market: TradeMarket, give: str, get: str) -> TradeOption | None:
    return next((o for o in market.options if o.giving == (f"{give} (SF)",) and o.receiving == (f"{get} (SF)",)), None)


# ── what a trade does ───────────────────────────────────────────────────


def test_a_player_your_lineup_sits_is_traded_for_one_who_plays_your_empty_nights() -> None:
    """M3 sits behind two better players on the same nights; B2 plays the nights you field nobody."""
    trade = _trade(_market(_league()), "M3", "B2")

    assert trade is not None
    assert trade.points == pytest.approx(3 * 15.0)
    assert trade.playoff_points == pytest.approx(3 * 15.0)


def test_the_other_side_gains_too_or_the_trade_is_not_offered() -> None:
    """B gets nights it fields nobody on for a player it can replace; without that gain it says no."""
    market = _market(_league())
    trade = _trade(market, "M3", "B2")

    assert trade is not None and trade.their_points >= THEIR_GAIN["points"]
    assert all(o.their_points >= THEIR_GAIN["points"] for o in market.options)


def test_a_trade_that_only_moves_points_from_them_to_you_is_not_offered() -> None:
    """B3 never starts for B, and gaining him helps you; giving nothing B can use for him is no trade."""
    rosters = {
        "a": [_player("m1"), _player("m2"), _player("m3")],
        "b": [_player("b1"), _player("b2"), _player("b3")],
        "c": [_player("c1")],
    }
    profiles = {key: _points(VALUES[key]) for key in VALUES} | {"m3": _points(0.0)}

    market = _market(_league(rosters, profiles=profiles))

    assert _trade(market, "M3", "B2") is None


def test_an_untouchable_player_is_never_given_away() -> None:
    market = _market(replace(_league(), untouchable=frozenset({"m3"})))

    assert market.options
    assert not any("m3" in o.giving_ids for o in market.options)


def test_a_player_on_an_injured_slot_neither_moves_nor_is_moved_for() -> None:
    rosters = {
        "a": [_player("m1"), _player("m2"), _player("m3", slot="IL", status="O")],
        "b": [_player("b1"), _player("b2", slot="IL", status="O"), _player("b3")],
        "c": [_player("c1")],
    }

    market = _market(_league(rosters))

    named = {name for o in market.options for name in (*o.giving, *o.receiving)}
    assert not named & {"M3 (SF)", "B2 (SF)"}


PAIRED = {key: _points(VALUES[key]) for key in VALUES} | {"m2": _points(18.0), "m3": _points(18.0)}
"""Neither of M2 and M3 alone is worth B1 over the free agent; the two together are."""


def _two_for_one(market: TradeMarket) -> TradeOption:
    return next(o for o in market.options if o.giving == ("M2 (SF)", "M3 (SF)") and o.receiving == ("B1 (SF)",))


def test_a_full_roster_taking_two_for_one_drops_its_least_valuable_player() -> None:
    """B holds three of three: given M2 and M3 for B1, it cuts B3, whose three late nights it then goes without."""
    roomy = _two_for_one(_market(_league(wire=[_player("fa")], profiles=PAIRED)))
    full = _two_for_one(_market(_league(wire=[_player("fa")], profiles=PAIRED, roster_size=3)))

    assert roomy.their_points - full.their_points == pytest.approx(3 * VALUES["b3"])


def test_a_trade_names_its_players_by_id_too_in_the_same_order() -> None:
    trade = _two_for_one(_market(_league(wire=[_player("fa")], profiles=PAIRED)))

    assert (trade.giving_ids, trade.receiving_ids) == (("m2", "m3"), ("b1",))


def test_a_two_for_one_names_the_free_agent_for_the_spot_it_frees() -> None:
    market = _market(_league(wire=[_player("fa")], profiles=PAIRED))

    pairs = [o for o in market.options if len(o.giving) == 2]
    assert pairs
    assert {o.pickup for o in pairs} == {"FA (SF)"}
    assert all(o.pickup == "" for o in market.options if len(o.giving) == 1)


def test_a_points_trade_carries_both_teams_weeks_after_this_one() -> None:
    trade = _trade(_market(_league()), "M3", "B2")

    assert trade is not None
    assert {(row.team_id, row.week) for row in trade.scoring} == {(t, w) for t in "ab" for w in (6, 7)}
    assert trade.fixtures == ()


# ── the season it is measured against ───────────────────────────────────


def test_the_season_is_the_regular_season_left_with_this_weeks_banked_points() -> None:
    market = _market(_league(banked={"a": Totals(mean={POINTS: 100.0})}))

    season = market.season
    assert {(f.week, f.home, f.away) for f in season.fixtures} == {(5, "a", "c"), (6, "a", "b"), (7, "a", "c")}
    this_week = {row.team_id: row.mean for row in season.scoring if row.week == 5}
    assert this_week["a"] == pytest.approx(100.0 + 3 * 60.0)
    assert (season.mine, season.week, season.spots) == ("a", 5, 2)
    assert season.strength_error > 0
    assert season.chance_error == season.chance_drift == 0.0


def test_the_market_counts_the_weeks_a_trade_changes_and_its_scale() -> None:
    market = _market(_league())

    assert (market.regular_weeks, market.playoff_weeks, market.measure) == (2, 1, "points")
    assert market.least_their_gain == THEIR_GAIN["points"]


def test_once_the_regular_season_is_over_there_is_no_market() -> None:
    assert build(_league(current=8)) is None


# ── a league won on categories ──────────────────────────────────────────


def _blocks(value: float) -> Profile:
    return Profile(value=value, mean={BLOCKS.label: value / 10}, variance={BLOCKS.label: 1.0})


def _category_league() -> League:
    """Blocks alone, C far ahead of you on them, so the nights a trade adds move your chance of the week."""
    values = VALUES | {"c1": 50.0, "m3": 28.0}
    return _league(profiles={key: _blocks(value) for key, value in values.items()}, categories=(Scored(BLOCKS.label),))


def test_a_category_season_is_settled_on_each_sides_chance_of_the_week() -> None:
    season = _market(_category_league()).season

    assert season.fixtures and all(f.chances is not None for f in season.fixtures)
    assert season.scoring == () and season.strength_error == 0.0
    # The doubt about each side's real strength is carried on its chances instead, and grows with the weeks ahead.
    assert season.chance_error > 0 and season.chance_drift > 0


def test_a_category_trade_is_counted_in_categories_expected_and_replaces_the_chances_of_its_weeks() -> None:
    market = _market(_category_league())
    trade = _trade(market, "M3", "B2")

    assert market.measure == "categories"
    assert trade is not None and 0 < trade.points <= 1
    assert {(f.week, f.home, f.away) for f in trade.fixtures} == {(6, "a", "b"), (7, "a", "c")}
    assert trade.scoring == ()


def test_a_playoff_week_is_measured_against_the_field() -> None:
    """Nobody is drawn for week 8 yet, so it counts against B and C alike."""
    trade = _trade(_market(_category_league()), "M3", "B2")

    assert trade is not None and trade.playoff_points is not None


def test_a_category_trade_under_a_build_punting_the_category_it_moves_gains_you_nothing() -> None:
    """Blocks alone: a build giving them up counts none of your weeks, so no trade can gain you anything."""
    punted = replace(_category_league(), punted=frozenset({BLOCKS.label}))

    assert _trade(_market(_category_league()), "M3", "B2") is not None
    assert _market(punted).options == ()


def test_the_odds_are_your_chance_of_each_category_over_the_regular_weeks_left() -> None:
    """C is far ahead on blocks, B behind: weeks 6 and 7 against B and C average out under even, and never certain."""
    (chance,) = odds(_category_league())

    assert 0.0 < chance < 1.0


def test_in_the_last_regular_week_the_odds_are_that_weeks() -> None:
    league = _category_league()

    assert len(odds(replace(league, weeks=league.weeks[2:]))) == 1


def test_a_points_league_or_a_season_over_has_no_odds() -> None:
    assert odds(_league()) == []
    assert odds(replace(_category_league(), weeks=_category_league().weeks[-1:])) == []


ROUNDED = ("BLK", "STL", "REB")


def _all_round(value: float) -> Profile:
    """A game giving a tenth of `value` in each of three counts."""
    return Profile(value=value, mean=dict.fromkeys(ROUNDED, value / 10), variance=dict.fromkeys(ROUNDED, 4.0))


def _chance_of_week_5(spreads: Uncertainty) -> float:
    profiles = {key: _all_round(value) for key, value in VALUES.items()}
    categories = tuple(Scored(label) for label in ROUNDED)
    league = _league(profiles=profiles, categories=categories, uncertainty=spreads)
    fixture = next(f for f in _market(league).season.fixtures if f.week == 5)
    assert fixture.chances is not None
    return fixture.chances[0]


def test_a_side_ahead_in_every_category_is_less_sure_of_the_week_when_they_move_together() -> None:
    """You lead C in all three; a week your roster plays more lifts all three at once, as one it plays less sinks
    them, so the week is a sweep or a wipe-out more often than independent categories would be."""
    independent = _chance_of_week_5(EXACT)
    together = _chance_of_week_5(replace(EXACT, loadings=dict.fromkeys(ROUNDED, 0.7)))

    assert 0.5 < together < independent


def test_a_trade_says_its_players_pricing_and_the_trade_talk_of_the_one_you_would_take_on() -> None:
    """M3 for B2: both priced off their blend; B2 in trade talk is said, M3's talk is no matter — he is moving."""
    league = replace(
        _league(),
        form={"m3": Stat(label="M3", value="priced 9.0 · Slump"), "b2": Stat(label="B2", value="priced 15.0 · Hot")},
        talk={"b2": "Fri 21 Nov: B2 a trade candidate", "m3": "Fri 21 Nov: M3 on the block"},
    )

    trade = _trade(_market(league), "M3", "B2")

    assert trade is not None
    lines = {line.label: line.value for line in trade.form}
    assert lines["M3"] == "priced 9.0 · Slump"
    assert "Hot" in lines["B2"] and "B2 a trade candidate" in lines["B2"]


def test_a_player_you_would_take_on_in_trade_talk_is_said_with_no_pricing_line_of_his_own() -> None:
    league = replace(_league(), talk={"b2": "Fri 21 Nov: B2 a trade candidate"})

    trade = _trade(_market(league), "M3", "B2")

    assert trade is not None
    assert [(line.label, "B2 a trade candidate" in line.value) for line in trade.form] == [("B2", True)]


# ── an offer received ───────────────────────────────────────────────────


def _offered(league: League, give: list[str], get: list[str], team: str = "b") -> TradeOption:
    market = offer(league, Offer(team_id=team, giving_ids=give, receiving_ids=get))
    assert market is not None
    [option] = market.options
    return option


def test_an_offer_is_priced_however_bad_it_is_for_you() -> None:
    """M1 plays every early night you start; B3 is worth a sixth of him. No search offers it; an offer is priced."""
    option = _offered(_league(), ["m1"], ["b3"])

    assert option.points < 0 and option.playoff_points is not None and option.playoff_points < 0
    assert (option.giving_ids, option.receiving_ids) == (("m1",), ("b3",))


def test_an_offer_is_priced_as_the_search_prices_the_same_trade() -> None:
    found = _trade(_market(_league()), "M3", "B2")

    assert found is not None
    assert _offered(_league(), ["m3"], ["b2"]) == found


def test_taking_two_for_one_into_a_full_roster_drops_your_least_valuable_player() -> None:
    """You hold three of three: B1 and B2 for M1 leaves you one over, so M3 goes, and his nights with him."""
    roomy = _offered(_league(), ["m1"], ["b1", "b2"])
    full = _offered(_league(roster_size=3), ["m1"], ["b1", "b2"])

    assert full.points < roomy.points


def test_an_offer_from_a_team_not_in_the_league_or_your_own_is_refused() -> None:
    for team in ("z", "a"):
        with pytest.raises(TeamNotFoundError):
            offer(_league(), Offer(team_id=team, giving_ids=["m1"], receiving_ids=["b1"]))


def test_an_offer_naming_a_player_on_the_wrong_side_is_refused_naming_him() -> None:
    with pytest.raises(PlayerNotFoundError) as refused:
        offer(_league(), Offer(team_id="b", giving_ids=["b1"], receiving_ids=["c1"]))

    assert refused.value.names == ["b1", "c1"]


def test_once_the_regular_season_is_over_no_offer_is_priced() -> None:
    assert offer(_league(current=8), Offer(team_id="b", giving_ids=["m1"], receiving_ids=["b1"])) is None


def test_a_category_offer_says_how_it_moves_each_category_against_the_weeks_opponents() -> None:
    """Blocks alone, C far ahead: B2's late nights add blocks you take too few of."""
    [fit] = _offered(_category_league(), ["m3"], ["b2"]).fit

    assert fit.name == BLOCKS.label and fit.standing == standing(fit.before)
    assert 0 < fit.before < 1 and fit.change > 0


def test_a_points_offer_has_no_category_fit() -> None:
    assert _offered(_league(), ["m3"], ["b2"]).fit == ()


# ── countering an offer ─────────────────────────────────────────────────


def _countered(league: League, give: list[str], get: list[str]) -> TradeMarket:
    market = counter(league, Offer(team_id="b", giving_ids=give, receiving_ids=get))
    assert market is not None
    return market


def test_an_offer_is_countered_with_trades_both_sides_gain_on() -> None:
    """M1 for B3 helps neither of you; asking B2 on top, or adding M3 for B2, is a counter both gain on."""
    market = _countered(_league(), ["m1"], ["b3"])

    assert market.options
    assert all(o.their_points >= THEIR_GAIN["points"] for o in market.options)
    assert all("m1" in o.giving_ids and "b3" in o.receiving_ids for o in market.options)


def test_no_counter_gives_an_untouchable() -> None:
    market = _countered(replace(_league(), untouchable=frozenset({"m3"})), ["m1"], ["b3"])

    assert not any("m3" in o.giving_ids for o in market.options)


def test_a_category_counter_says_how_it_moves_the_other_sides_categories() -> None:
    market = _countered(_category_league(), ["m3"], ["b2"])

    assert market.options
    assert all([name for name, _ in o.their_margins] == [BLOCKS.label] for o in market.options)


def test_once_the_regular_season_is_over_no_counter_is_searched() -> None:
    assert counter(_league(current=8), Offer(team_id="b", giving_ids=["m1"], receiving_ids=["b1"])) is None


# ── shopping a player ───────────────────────────────────────────────────


def _shopped(league: League, player: str, team: str | None = None) -> TradeMarket:
    market = shop(league, player, team)
    assert market is not None
    return market


def test_a_shopped_player_is_offered_only_in_trades_giving_him_that_their_weeks_lose_nothing_on() -> None:
    """M3 sits behind M1 and M2; the search's trade of him for B2 is his to make."""
    market = _shopped(_league(), "m3")

    assert market.options
    assert all("m3" in o.giving_ids for o in market.options)
    assert all(o.their_points > -THEIR_GAIN["points"] for o in market.options)
    assert _trade(market, "M3", "B2") == _offered(_league(), ["m3"], ["b2"])


def test_shopping_one_team_searches_only_its_roster() -> None:
    market = _shopped(_league(), "m3", "b")

    assert market.options
    assert {o.team_id for o in market.options} == {"b"}


def test_a_category_shop_says_how_each_trade_moves_both_sides_categories() -> None:
    market = _shopped(_category_league(), "m3")

    assert market.options
    assert all([f.name for f in o.fit] == [BLOCKS.label] for o in market.options)
    assert all([name for name, _ in o.their_margins] == [BLOCKS.label] for o in market.options)


def test_shopping_a_player_not_on_your_roster_or_with_a_team_not_in_the_league_is_refused() -> None:
    with pytest.raises(PlayerNotFoundError):
        shop(_league(), "b1")
    for team in ("z", "a"):
        with pytest.raises(TeamNotFoundError):
            shop(_league(), "m3", team)


def test_shopping_a_player_on_an_injured_slot_is_refused() -> None:
    hurt = _league({"a": [_player("m1"), _player("m2"), _player("m3", slot="IL")], "b": [_player("b2")]})

    with pytest.raises(PlayerNotFoundError):
        shop(hurt, "m3")


def test_once_the_regular_season_is_over_no_player_is_shopped() -> None:
    assert shop(_league(current=8), "m3") is None


def test_a_third_centre_is_priced_as_the_bench_he_sits_on_not_a_start() -> None:
    """Three centres where the lineup takes one C and one SF: the third never starts, so trading him for an SF
    who plays the same nights gains every one of them — a gain counting slots alone cannot see."""

    def player(key: str, position: str) -> YahooPlayer:
        return make_player(key.upper(), position=position, team=CLUBS[key], key=key, selected_position="BN")

    rosters = {
        "a": [player("m1", "C"), player("m2", "C"), player("m3", "C")],
        "b": [player("b1", "SF"), player("b2", "SF"), player("b3", "SF")],
        "c": [player("c1", "SF")],
    }

    def trade(lineup: tuple[str, ...]) -> TradeOption | None:
        market = _market(replace(_league(rosters), lineup=lineup))
        return next((o for o in market.options if o.giving == ("M3 (C)",) and o.receiving == ("C1 (SF)",)), None)

    by_count, seated = trade(()), trade(("C", "SF"))

    assert by_count is None
    assert seated is not None and seated.points == pytest.approx(3 * 10.0)
