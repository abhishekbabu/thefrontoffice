"""The Free Hit's fifteen: the week's best eleven the squad's money buys, over the cheapest legal bench."""

from collections import Counter

from support.fpl import player

from thefrontoffice.adapters.outbound.competitions.premier_league.freehit import SQUAD_SHAPE, best_fifteen
from thefrontoffice.adapters.outbound.competitions.premier_league.rules import MAX_PER_CLUB, best_lineup
from thefrontoffice.adapters.outbound.platforms.fpl.types import Player

CLUBS = ["ARS", "LIV", "MCI", "CHE", "TOT", "NEW", "AVL", "BHA"]


def squad() -> list[Player]:
    """A legal fifteen at £5.0m each, two a club, worth 2 points a man."""
    shape = [pos for pos, n in SQUAD_SHAPE.items() for _ in range(n)]
    return [player(i + 1, pos, 2.0, cost=50, team=CLUBS[i % len(CLUBS)]) for i, pos in enumerate(shape)]


def fillers() -> list[Player]:
    """Four of each position at £4.0m, worth a point each: the bench money is freed by."""
    shape = [pos for pos in SQUAD_SHAPE for _ in range(4)]
    return [player(500 + i, pos, 1.0, cost=40, team=CLUBS[i % len(CLUBS)]) for i, pos in enumerate(shape)]


def value(p: Player) -> float:
    return p.expected_this


def test_with_nobody_better_on_the_market_the_free_hit_fields_the_squad() -> None:
    mine = squad()

    assert {p.id for p in best_fifteen(mine, [], 0, value, {})} == {p.id for p in mine}


def test_it_buys_the_weeks_best_inside_the_money_and_the_squads_rules() -> None:
    mine = squad()
    stars = [player(100 + i, "MID", 10.0 + i, cost=60, team="WOL") for i in range(4)]
    pricey = player(200, "FWD", 30.0, cost=400, team="FUL")

    fifteen = best_fifteen(mine, [*stars, pricey, *fillers()], 10, value, {})

    assert len(fifteen) == 15
    assert Counter(p.position for p in fifteen) == SQUAD_SHAPE
    assert max(Counter(p.team for p in fifteen).values()) <= MAX_PER_CLUB
    assert sum(p.cost for p in fifteen) <= 15 * 50 + 10
    assert 200 not in {p.id for p in fifteen}
    assert {101, 102, 103} <= {p.id for p in fifteen}
    assert best_lineup(fifteen, value).points > best_lineup(mine, value).points


def test_an_overspent_eleven_is_downgraded_where_it_loses_least_a_pound() -> None:
    """Three forwards cost £8.5m past the money: £5.0m two-pointers make way for £4.0m one-pointers, a point lost
    for each £1.0m, rather than a forward, ten points for £5.0m."""
    mine = squad()
    forwards = [player(300, "FWD", 12.0, cost=90, team="WOL"), player(301, "FWD", 11.5, cost=55, team="FUL")]
    forwards.append(player(302, "FWD", 11.8, cost=90, team="BRE"))

    fifteen = best_fifteen(mine, [*forwards, *fillers()], 0, value, {})

    assert {300, 301, 302} <= {p.id for p in fifteen}
    assert sum(p.cost for p in fifteen) <= 15 * 50


def test_the_squads_own_players_count_at_what_they_sell_for() -> None:
    mine = squad()
    star = player(400, "MID", 20.0, cost=70, team="WOL")

    cheap = best_fifteen(mine, [star], 20, value, {p.id: 45 for p in mine})
    dear = best_fifteen(mine, [star], 20, value, {p.id: 50 for p in mine})

    assert 400 not in {p.id for p in cheap}
    assert 400 in {p.id for p in dear}
