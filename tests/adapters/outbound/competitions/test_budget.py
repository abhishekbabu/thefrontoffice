"""Tests for the rations a league puts on moves: `adapters/outbound/competitions/budget.py`."""

from thefrontoffice.adapters.outbound.competitions import budget


def test_adds_left_never_fall_below_none() -> None:
    assert (budget.adds(used=5, limit=3).amount, budget.adds(used=1, limit=3).amount) == (0, 2)


def test_a_waiver_budget_and_order_each_appear_only_where_the_league_has_them() -> None:
    assert [(b.kind, b.amount) for b in budget.waivers(37, 4)] == [("faab", 37), ("priority", 4)]
    assert budget.waivers(None, 0) == []


def test_free_transfers_carry_the_hit_past_them() -> None:
    assert (budget.transfers(1, 4).amount, budget.transfers(1, 4).hit) == (1, 4)


def test_a_chip_in_play_makes_every_transfer_free() -> None:
    freed = budget.transfers(1, 4, chip="Wildcard")

    assert (freed.amount, freed.hit, freed.chip) == (1, 0, "Wildcard")


def test_chips_appear_only_while_one_is_left_to_play() -> None:
    assert [(b.amount, b.chips) for b in budget.chips(["Free Hit"])] == [(1, ["Free Hit"])]
    assert budget.chips([]) == []
