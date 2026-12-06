"""Tests for sell high, hold or buy low, as every competition reads it: `competitions/market_reads.py`."""

from datetime import date

from thefrontoffice.adapters.outbound.competitions.market_reads import (
    MARKET_COLUMN,
    Figures,
    read,
    with_call,
    with_reads,
)
from thefrontoffice.domain.models import ExpectedReturn, PlayerCard, PlayerDetail, RoleDependence, RoleTeammate


def _role(direction: str = "boosted", back: date | None = date(2026, 12, 12)) -> RoleDependence:
    returning = ExpectedReturn(day=back, firm=True, source="ESPN") if back else None
    return RoleDependence.model_validate(
        {
            "direction": direction,
            "teammates": [RoleTeammate(name="Schröder", expected_return=returning)],
            "back": False,
            "measure": "pts",
            "label": "Without Schröder",
            "figures": "24.0/game in 6 games · 15.0 with",
        }
    )


def _call(figures: Figures, role: RoleDependence | None = None, margin: float | None = None) -> str | None:
    found = read(figures, role, "pts", margin)
    return found.call if found else None


def test_a_run_well_over_his_season_and_his_last_is_a_price_to_sell() -> None:
    assert _call(Figures(recent=24.0, season=18.0, prior=17.0)) == "sell_high"


def test_a_run_back_up_to_last_seasons_level_is_held() -> None:
    """Over his slow start, but no more than he gave all last season: his level, not a streak."""
    assert _call(Figures(recent=24.0, season=18.0, prior=23.0)) == "hold"


def test_a_slump_under_a_level_he_held_last_season_is_a_price_to_buy() -> None:
    assert _call(Figures(recent=12.0, season=18.0, prior=19.0)) == "buy_low"


def test_a_slump_toward_a_worse_last_season_is_his_level_not_a_bargain() -> None:
    assert _call(Figures(recent=12.0, season=18.0, prior=11.0)) == "hold"


def test_a_role_he_has_only_until_a_dated_return_is_sold_whatever_the_run() -> None:
    assert _call(Figures(recent=18.0, season=18.0), _role()) == "sell_high"


def test_a_role_with_no_return_dated_or_one_behind_a_teammate_is_no_reason_to_sell() -> None:
    assert _call(Figures(recent=18.0, season=18.0), _role(back=None)) == "hold"
    assert _call(Figures(recent=18.0, season=18.0), _role("behind")) == "hold"


def test_a_value_centred_on_the_pool_is_read_by_its_margin() -> None:
    assert _call(Figures(recent=0.6, season=-0.6), margin=1.0) == "sell_high"
    assert _call(Figures(recent=-1.2, season=0.0, prior=0.2), margin=1.0) == "buy_low"
    assert _call(Figures(recent=0.2, season=-0.2), margin=1.0) == "hold"


def test_no_call_without_his_run_or_a_season_that_scored() -> None:
    assert _call(Figures(recent=None, season=18.0)) is None
    assert _call(Figures(recent=4.0, season=0.0)) is None


def test_each_row_carries_its_call_in_a_column_with_the_figures_on_hover() -> None:
    row = PlayerCard(player_id="a", columns={"Player": "A"})
    other = PlayerCard(player_id="b", columns={"Player": "B"})

    [called, untouched] = with_reads([row, other], {"a": Figures(recent=24.0, season=18.0, prior=17.0)}, "pts")

    assert called.market is not None and called.market.call == "sell_high"
    assert called.columns[MARKET_COLUMN] and "17.0" in called.notes[MARKET_COLUMN]
    assert untouched == other


def _detail(available: bool = False, dependences: list[RoleDependence] | None = None) -> PlayerDetail:
    return PlayerDetail(
        player_id="p", name="P", position="PG", team="LAL", available=available, dependences=dependences or []
    )


def test_a_held_players_drawer_reads_on_the_role_that_matters_most() -> None:
    found = with_call(_detail(dependences=[_role(), _role("behind")]), Figures(recent=18.0, season=18.0), "pts")

    assert found.market is not None and (found.market.call, found.market.inflated) == ("sell_high", True)


def test_a_drawer_with_no_call_to_make_is_left_bare() -> None:
    hot = Figures(recent=24.0, season=18.0)

    assert with_call(_detail(available=True), hot, "pts").market is None
    assert with_call(_detail(), None, "pts").market is None
    assert with_call(_detail(), Figures(recent=None, season=18.0), "pts").market is None
