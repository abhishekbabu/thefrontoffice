"""Tests for what a league rations moves by: `domain/models/moves.py`."""

import pytest

from thefrontoffice.domain.models import MoveBudget


@pytest.mark.parametrize(
    ("budget", "label"),
    [
        (MoveBudget(kind="adds", amount=2, limit=3), "2 of 3 adds left"),
        (MoveBudget(kind="adds", amount=2), "2 adds left"),
        (MoveBudget(kind="faab", amount=37), "$37 FAAB"),
        (MoveBudget(kind="priority", amount=4), "Waiver #4"),
        (MoveBudget(kind="transfers", amount=1, hit=4), "1 FT, next −4"),
        (MoveBudget(kind="transfers", amount=1), "1 FT"),
    ],
)
def test_each_budget_reads_in_its_leagues_own_terms(budget: MoveBudget, label: str) -> None:
    assert budget.label == label


@pytest.mark.parametrize("kind", ["adds", "faab", "transfers"])
def test_a_spent_budget_warns(kind: str) -> None:
    assert MoveBudget.model_validate({"kind": kind, "amount": 0}).tone == "warning"


def test_a_budget_with_moves_left_and_a_waiver_place_do_not_warn() -> None:
    assert MoveBudget(kind="adds", amount=1, limit=3).tone == "neutral"
    assert MoveBudget(kind="priority", amount=12).tone == "neutral"
