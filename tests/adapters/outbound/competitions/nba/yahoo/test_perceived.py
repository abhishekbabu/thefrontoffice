"""Tests for how a Yahoo basketball league's managers see its players: `nba/yahoo/perceived.py`.

The league opens on Tuesday 20 October; each matchup week is seven days. Team t.1 holds p1 and a, t.2 holds p2, p3
and b; a and b are traded on 5 November, in week 3, after two weeks over.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from support.nba import FakeYahoo, make_player, yahoo_league
from support.stores import FakeRankLog

from thefrontoffice.adapters.outbound.competitions.nba.rules import BLOCKS, PACIFIC, POINTS
from thefrontoffice.adapters.outbound.competitions.nba.yahoo import perceived
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooUnavailableError
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Average,
    MatchupSide,
    MovedPlayer,
    Pairing,
    YahooLine,
    YahooPick,
    YahooSignals,
    YahooTransaction,
)
from thefrontoffice.domain.models import TeamNeeds

PTS = POINTS.yahoo_stat
OPENED = date(2026, 10, 20)
TODAY = OPENED + timedelta(days=48)
TRADED = date(2026, 11, 5)
LEAGUE = yahoo_league("466.l.1")


def _week(week: int) -> Pairing:
    start = OPENED + timedelta(days=7 * (week - 1))
    return Pairing(
        start=start,
        end=start + timedelta(days=6),
        mine=MatchupSide("t.1", "My Team", "", {}),
        opponent=MatchupSide("t.2", "Their Team", "", {}),
    )


def _trade(day: date = TRADED) -> YahooTransaction:
    at = int(datetime(day.year, day.month, day.day, 12, tzinfo=PACIFIC).astimezone(UTC).timestamp())
    moved = (
        MovedPlayer("a", "A", "PF", "LAL", "trade", "My Team", "Their Team", source_key="t.1"),
        MovedPlayer("b", "B", "PF", "LAL", "trade", "Their Team", "My Team", source_key="t.2"),
    )
    return YahooTransaction(kind="trade", timestamp=at, players=moved)


def _yahoo() -> FakeYahoo:
    yahoo = FakeYahoo(roster=[make_player("P One", key="p1"), make_player("Al A", key="a")])
    yahoo.others = {
        "t.2": [make_player("P Two", key="p2"), make_player("P Three", key="p3"), make_player("Bo B", key="b")]
    }
    yahoo.season_weeks = {week: _week(week) for week in range(1, 6)}
    yahoo.moves = [_trade()]
    yahoo.ranked = {
        "a": YahooSignals("a", original_rank=30, season_rank=40, average_pick=50.0),
        "b": YahooSignals("b", original_rank=90, season_rank=70, average_pick=60.0),
        "p1": YahooSignals("p1", original_rank=5, season_rank=6, average_pick=7.0),
    }
    # Season totals over the 48 days so far: 14.6, 6.25 and 2.1 points a day.
    yahoo.totals = {key: YahooLine(stats={PTS: total}) for key, total in (("p1", "700"), ("p2", "300"), ("p3", "100"))}
    # Each week over before the trade, on the team that traded him: 20 and 5 points a day.
    yahoo.played = {
        "t.1": [make_player("Al A", key="a", stats={PTS: "140"})],
        "t.2": [make_player("Bo B", key="b", stats={PTS: "35"})],
    }
    return yahoo


def _rosters(yahoo: FakeYahoo) -> dict[str, list]:
    return yahoo.rosters(["t.1", "t.2"])


def _perceived(yahoo: FakeYahoo, log: FakeRankLog | None = None, weights: dict[str, float] | None = None):
    found = perceived.perceived(
        yahoo, LEAGUE, _rosters(yahoo), 13, log=log or FakeRankLog(), weights=weights, today=TODAY
    )
    assert found is not None
    return found


def test_todays_rank_is_the_median_of_yahoos_rank_the_seasons_and_the_leagues_own_pick() -> None:
    yahoo = _yahoo()
    yahoo.picks = [YahooPick(pick=12, player_key="a"), YahooPick(pick=140, player_key="p3")]

    market = _perceived(yahoo)

    assert market.ranks["a"] == 30.0  # 30, 40 and the league's 12th pick, not Yahoo's 50th
    assert market.ranks["b"] == 70.0  # undrafted here: Yahoo's average pick of 60 stands in
    assert market.rostered == 13 * 2 and market.draft_prices == ()


def test_todays_signals_are_kept_for_the_trades_still_to_come() -> None:
    log = FakeRankLog()

    _perceived(_yahoo(), log)

    assert log.kept[("466.l.1", TODAY)]["a"] == [30.0, 40.0, 50.0]


def test_an_auction_drafts_prices_are_carried_and_a_draft_that_will_not_load_falls_back_on_yahoos_pick() -> None:
    yahoo = _yahoo()
    yahoo.picks = [YahooPick(pick=1, player_key="p1", cost=61.0), YahooPick(pick=2, player_key="a", cost=4.0)]
    assert _perceived(yahoo).draft_prices == (61.0, 4.0)

    yahoo.draft_error = YahooUnavailableError("down")
    assert _perceived(yahoo).ranks["a"] == 40.0


@pytest.mark.parametrize("weights", [None, {PTS: 1.0}], ids=["category", "points"])
def test_a_past_trade_is_priced_on_his_season_up_to_it_in_the_leagues_scoring(weights: dict[str, float] | None) -> None:
    market = _perceived(_yahoo(), weights=weights)

    # a: 20 a day leads the pool; b: 5 a day beats only p3's 2.1. Yahoo's O-rank of that day is not known.
    assert market.completed == ((("a",), ("b",)),)
    assert market.completed_ranks == ({"a": (1.0 + 50.0) / 2, "b": (3.0 + 60.0) / 2},)


def test_a_past_trade_whose_day_was_kept_is_priced_on_what_was_kept() -> None:
    log = FakeRankLog({("466.l.1", TRADED - timedelta(days=1)): {"a": [10.0, 12.0, 14.0]}})

    market = _perceived(_yahoo(), log)

    assert market.completed_ranks == ({"a": 12.0},)


def test_a_trade_before_any_week_was_over_has_only_the_draft_to_go_on() -> None:
    yahoo = _yahoo()
    yahoo.moves = [_trade(OPENED + timedelta(days=3))]

    assert _perceived(yahoo).completed_ranks == ({"a": 50.0, "b": 60.0},)


def test_weeks_that_will_not_load_leave_the_season_out_and_the_draft_in() -> None:
    yahoo = _yahoo()
    yahoo.matchups_error = YahooUnavailableError("down")

    assert _perceived(yahoo).completed_ranks == ({"a": 50.0, "b": 60.0},)


def test_ranks_that_will_not_load_leave_trades_to_be_read_on_weeks_alone() -> None:
    yahoo = _yahoo()
    yahoo.signals_error = YahooUnavailableError("down")

    assert perceived.perceived(yahoo, LEAGUE, _rosters(yahoo), 13, log=FakeRankLog(), weights=None, today=TODAY) is None


def test_summed_weeks_add_counts_and_both_sides_of_shots_leaving_rates_out() -> None:
    weeks = [{"12": "10", "9004003": "4/9", "5": ".444"}, {"12": "6", "9004003": "3/5", "5": ".600"}]

    assert perceived.summed(weeks) == {"12": "16", "9004003": "7/14"}


def test_a_line_is_paced_a_day_at_a_time_leaving_its_rates() -> None:
    line = perceived.paced({PTS: "70", "9004003": "7/14"}, 7)

    assert line["PTS"] == 10.0 and line["FG%"] == 0.5


def test_a_surname_drops_a_suffix() -> None:
    assert perceived.surname("Michael Porter Jr.") == "Porter"
    assert perceived.surname("Kel'el Ware") == "Ware"
    assert perceived.surname("") == ""


# ── beside the names ─────────────────────────────────────────────────────


AGES = {"Al A": 22, "P One": 34}
NEEDS = [TeamNeeds(team_id="t.2", team="Their Team", format="categories", weak=["BLK", "PTS", "AST", "REB"])]


def _weighed(
    yahoo: FakeYahoo, weights: dict[str, float] | None = None, returns: dict[str, date] | None = None
) -> perceived.Beside:
    return perceived.weighed(
        yahoo,
        _rosters(yahoo),
        weights=weights,
        returns=returns or {},
        ages=AGES.get,
        needs=NEEDS,
        weeks_left=10,
        today=TODAY,
    )


def test_each_name_carries_the_weeks_he_is_out_by_the_report_or_an_il_stint() -> None:
    yahoo = _yahoo()
    yahoo.others["t.2"][0] = replace(yahoo.others["t.2"][0], slot="IL")

    beside = _weighed(yahoo, returns={"a": TODAY + timedelta(days=14)})

    assert beside.factors["a"].out_weeks == 2.0
    assert beside.factors["p2"].out_weeks == perceived.OUT_UNSAID
    assert beside.factors["b"].out_weeks == 0.0 and beside.weeks_left == 10


def test_each_name_carries_his_age_and_where_his_month_places_him() -> None:
    yahoo = _yahoo()
    yahoo.lines = {
        Average.LAST_MONTH: {
            "p1": YahooLine(stats={PTS: "30", BLOCKS.yahoo_stat: "0.2"}),
            "a": YahooLine(stats={PTS: "12", BLOCKS.yahoo_stat: "3.0"}),
            "b": YahooLine(stats={PTS: "20", BLOCKS.yahoo_stat: "0.4"}),
        }
    }

    beside = _weighed(yahoo)

    assert (beside.factors["a"].age, beside.factors["p1"].age, beside.factors["b"].age) == (22, 34, None)
    assert beside.factors["p1"].form_rank is not None and beside.factors["p3"].form_rank is None
    assert "BLK" in beside.factors["a"].fills and "BLK" not in beside.factors["b"].fills
    assert beside.needs == {"t.2": frozenset({"BLK", "PTS", "AST"})}


def test_in_a_points_league_a_name_worth_more_than_the_middle_fills_the_positions_he_plays() -> None:
    yahoo = _yahoo()
    yahoo.lines = {
        Average.LAST_MONTH: {
            "p1": YahooLine(stats={PTS: "30"}),
            "a": YahooLine(stats={PTS: "20"}),
            "b": YahooLine(stats={PTS: "5"}),
        }
    }

    beside = _weighed(yahoo, weights={PTS: 1.0})

    assert beside.factors["p1"].fills == frozenset({"PF"})
    assert beside.factors["b"].fills == frozenset()


def test_a_month_that_will_not_load_leaves_form_out() -> None:
    yahoo = _yahoo()
    yahoo.averages_error = YahooUnavailableError("down")

    beside = _weighed(yahoo)

    assert all(found.form_rank is None and not found.fills for found in beside.factors.values())
