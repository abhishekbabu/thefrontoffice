"""Tests for sell high, hold or buy low, as every competition reads it: `competitions/market_reads.py`."""

from datetime import date

from thefrontoffice.adapters.outbound.competitions.market_reads import (
    LATELY_COLUMN,
    Figures,
    read,
    with_call,
    with_reads,
)
from thefrontoffice.domain.models import (
    MARKET_COLUMN,
    ExpectedReturn,
    PlayerCard,
    PlayerDetail,
    RoleDependence,
    RoleTeammate,
)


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


def test_a_call_twice_the_margin_is_strong_and_one_margin_is_a_lean() -> None:
    assert _strong(Figures(recent=26.0, season=18.0, prior=17.0))
    assert not _strong(Figures(recent=23.0, season=18.0, prior=17.0))
    assert _strong(Figures(recent=10.0, season=18.0, prior=19.0))
    assert not _strong(Figures(recent=14.0, season=18.0, prior=19.0))
    assert _strong(Figures(recent=2.5, season=0.0), margin=1.0)
    assert not _strong(Figures(recent=1.5, season=0.0), margin=1.0)


def test_a_dated_role_is_a_strong_sell_only_where_his_run_is_hot_too() -> None:
    assert _strong(Figures(recent=23.0, season=18.0), _role())
    assert not _strong(Figures(recent=18.0, season=18.0), _role())


def test_his_run_reads_up_or_down_against_his_season_alone() -> None:
    """Against this season only: a run over a better last season still reads up."""
    assert _trend(Figures(recent=24.0, season=18.0, prior=30.0)) == "up"
    assert _trend(Figures(recent=12.0, season=18.0)) == "down"
    assert _trend(Figures(recent=19.0, season=18.0)) == "flat"


def _trend(figures: Figures) -> str | None:
    found = read(figures, None, "pts")
    return found.trend if found else None


def _strong(figures: Figures, role: RoleDependence | None = None, margin: float | None = None) -> bool:
    found = read(figures, role, "pts", margin)
    return found is not None and found.strong


def test_each_row_carries_its_run_beside_the_anchor_and_only_a_strong_call_in_the_market_column() -> None:
    row = PlayerCard(player_id="a", columns={"Player": "A", "Proj": "9.1", "Status": ""})
    lean = PlayerCard(player_id="b", columns={"Player": "B", "Proj": "8.0", "Status": ""})
    other = PlayerCard(player_id="c", columns={"Player": "C", "Proj": "7.0", "Status": "O"})
    figures = {"a": Figures(recent=26.0, season=18.0, prior=17.0), "b": Figures(recent=23.0, season=18.0, prior=17.0)}

    [strong, leaning, unread] = with_reads([row, lean, other], figures, "pts", anchor="Proj")

    assert list(strong.columns) == ["Player", "Proj", LATELY_COLUMN, "Status", MARKET_COLUMN]
    assert strong.columns[LATELY_COLUMN].startswith("26.0") and strong.values[LATELY_COLUMN] == 26.0
    assert strong.tones[LATELY_COLUMN] == "good" and "17.0" in strong.notes[LATELY_COLUMN]
    assert strong.columns[MARKET_COLUMN] and "17.0" in strong.notes[MARKET_COLUMN]
    assert leaning.market is not None and leaning.market.call == "sell_high"
    assert leaning.columns[MARKET_COLUMN] == "" and MARKET_COLUMN not in leaning.notes
    assert unread.market is None and unread.columns[LATELY_COLUMN] == unread.columns[MARKET_COLUMN] == ""


def test_rows_with_no_call_to_make_come_back_as_they_were() -> None:
    row = PlayerCard(player_id="a", columns={"Player": "A"})

    assert with_reads([row], {"a": Figures(recent=None, season=18.0)}, "pts") == [row]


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
