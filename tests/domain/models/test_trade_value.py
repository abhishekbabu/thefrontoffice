"""Tests for a player's price: `domain/models/trade_value.py`."""

from thefrontoffice.domain.models import MarketRead


def test_a_call_names_the_figures_it_rests_on_and_only_those_read() -> None:
    full = MarketRead(call="sell_high", recent=24.1, season=18.0, prior=17.2, inflated=True, measure="pts")
    bare = MarketRead(call="hold", recent=1.0, season=1.0, measure="value")

    assert full.label == "Sell high"
    assert all(part in full.reasons for part in ("24.1 pts", "18.0", "17.2", "teammate"))
    assert "last season" not in bare.reasons and "teammate" not in bare.reasons


def test_a_call_reads_as_form_while_the_league_takes_no_trades() -> None:
    hot = MarketRead(call="sell_high", recent=24.1, season=18.0, measure="pts")
    cold = MarketRead(call="buy_low", recent=10.0, season=18.0, measure="pts")
    hot_form = hot.model_copy(update={"trading": False})
    cold_form = cold.model_copy(update={"trading": False})

    assert {hot_form.label, cold_form.label}.isdisjoint({hot.label, cold.label})
    assert hot_form.label != cold_form.label
