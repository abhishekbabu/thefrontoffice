"""Tests for how a basketball player reads in a table row, and the drawer's averages beside it: `nba/views.py`.

Covered through the provider, which hands each view Yahoo's averages for the player. The drawer's tabs are
`test_drawer.py`.
"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from support.espn import FakeESPN
from support.nba import FakeNBA, FakeYahoo, make_player, nba_provider, toronto, yahoo_league

from thefrontoffice.adapters.outbound.competitions.dates import day_month
from thefrontoffice.adapters.outbound.competitions.nba.drawer import AS_OF
from thefrontoffice.adapters.outbound.competitions.nba.form import Availability, RecentForm, Role
from thefrontoffice.adapters.outbound.competitions.nba.rules import (
    ASSISTS,
    BLOCKS,
    CATEGORIES,
    FIELD_GOALS,
    POINTS,
    REBOUNDS,
)
from thefrontoffice.adapters.outbound.competitions.nba.views import (
    BACK,
    DOWN,
    FORM,
    GAMES_LEFT,
    UP,
    VALUE,
    by_worth,
    cards,
    cell,
    compared,
    in_lineup,
    lineup,
    priced,
    standing,
)
from thefrontoffice.adapters.outbound.competitions.nba.worth import COLD_SHOOTING, Reading, Shooting, Streak, Swing
from thefrontoffice.adapters.outbound.competitions.worth import HOT_LABEL, SLUMP_LABEL
from thefrontoffice.adapters.outbound.platforms.espn.errors import ESPNAPIError
from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport
from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    ScheduledGame,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooAPIError
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Average,
    StatCategory,
    YahooLine,
    YahooPlayer,
)
from thefrontoffice.application.comparing import comparison
from thefrontoffice.domain.errors import PlayerNotFoundError
from thefrontoffice.domain.models import PlayerCard, PlayerQuery


def test_a_roster_card_carries_the_row_and_what_a_row_cannot() -> None:
    """The columns are the table; the id and the tone are what a table needs
    and a column should not be."""
    yahoo = FakeYahoo(roster=[make_player("A B", "PF,C", "LAL", status="O", selected_position="IL")])

    card = nba_provider(yahoo).roster()[0]

    assert card.columns["Player"] == "A B"
    assert card.columns["Slot"] == "IL"
    assert card.player_id
    assert card.ruled_out
    assert card.lineup == "reserve"


def test_a_roster_reads_as_yahoo_lists_it_starters_by_the_leagues_slot_order_then_bench_then_injured() -> None:
    def row(name: str, slot: str) -> PlayerCard:
        return PlayerCard(player_id=name, columns={"Player": name, "Slot": slot}, lineup=lineup(slot))

    # Ranked by value as they arrive: the bench's best first, which the bench keeps.
    rows = [
        row("il", "IL"),
        row("bench-best", "BN"),
        row("util", "Util"),
        row("c", "C"),
        row("bench", "BN"),
        row("pg", "PG"),
    ]

    ordered = in_lineup(rows, ["PG", "SG", "C", "Util", "BN", "IL"])

    assert [r.player_id for r in ordered] == ["pg", "c", "util", "bench-best", "bench", "il"]


def test_a_roster_card_reads_its_slot_as_starting_or_benched() -> None:
    assert (lineup("PG"), lineup("Util"), lineup("BN"), lineup("IL+"), lineup("")) == (
        "starter",
        "starter",
        "bench",
        "reserve",
        None,
    )


def test_a_game_time_decision_is_flagged_without_being_ruled_out() -> None:
    yahoo = FakeYahoo(roster=[make_player("A B", status="GTD")])

    card = nba_provider(yahoo).roster()[0]

    assert (card.columns["Status"], card.ruled_out) == ("GTD", False)


SEASON_LINE = YahooLine(
    stats={
        "12": "15.7",
        "15": "7.1",
        "16": "3.3",
        "17": "1.1",
        "18": "0.7",
        "10": "0.3",
        "5": "0.536",
        "8": "1.0",
        "19": "1.9",
    }
)
MONTH_LINE = YahooLine(stats={"12": "17.7", "15": "8.7", "16": "4.0", "5": "0.51", "8": "-", "19": "2.3"})


def _averaged(*players: YahooPlayer, season: YahooLine = SEASON_LINE, month: YahooLine = MONTH_LINE) -> FakeYahoo:
    """`players` on your roster, each with these averages over the season and the last month."""
    yahoo = FakeYahoo(roster=list(players))
    yahoo.lines = {
        Average.SEASON: {p.player_key: season for p in players},
        Average.LAST_MONTH: {p.player_key: month for p in players},
    }
    return yahoo


def test_the_drawer_shows_yahoos_season_and_last_month_in_every_category_the_league_scores() -> None:
    yahoo = _averaged(make_player("A B", key="ab"))

    detail = nba_provider(yahoo).player("", "ab")

    groups = {g.title: {s.label: s.value for s in g.stats} for g in detail.groups}
    season, month = groups["Season"], groups["Last 30 days"]
    assert list(season) == [c.label for c in CATEGORIES]
    assert (season["PTS"], season["FG%"], season["FT%"], season["TO"]) == ("15.7", ".536", "1.000", "1.9")
    assert (month["PTS"], month["FT%"], month["STL"]) == ("17.7", "—", "—")
    assert (detail.headline, detail.headline_label) == ("15.7", "pts/game, season")
    assert yahoo.averaged == [(("ab",), (Average.SEASON, Average.LAST_MONTH))]


def test_the_drawer_leaves_out_a_last_month_no_different_from_the_season() -> None:
    """Early in the season the two spans are the same games: one group says it."""
    yahoo = _averaged(make_player("A B", key="ab"), month=SEASON_LINE)

    titles = [g.title for g in nba_provider(yahoo).player("", "ab").groups]

    assert "Season" in titles
    assert "Last 30 days" not in titles


def test_a_line_no_sync_has_carried_since_it_went_stale_says_the_day_it_was_printed() -> None:
    printed = datetime(2026, 11, 23, 6, 0, tzinfo=UTC)  # 22 Nov in Pacific, the league's own day
    yahoo = _averaged(make_player("A B", key="ab"), season=replace(SEASON_LINE, as_of=printed))

    groups = {g.title: {s.label: s.value for s in g.stats} for g in nba_provider(yahoo).player("", "ab").groups}

    assert groups["Season"][AS_OF] == day_month(date(2026, 11, 22))
    assert AS_OF not in groups["Last 30 days"]


def test_the_drawer_heads_with_his_games_left_this_week_and_carries_his_photo_and_owner() -> None:
    player = replace(make_player("A B", key="ab"), image_url="https://cdn/ab.png", owner="My Team", owner_key="t.1")
    detail = nba_provider(FakeYahoo(roster=[player]), nba=FakeNBA(games={"LAL": 3})).player("", "ab")

    assert detail.groups[0].title == "This week"
    assert {s.label: s.value for s in detail.groups[0].stats} == {"G left": "3"}
    assert (detail.image_url, detail.owner, detail.owner_id, detail.available) == (
        "https://cdn/ab.png",
        "My Team",
        "t.1",
        False,
    )


CLEARS = date(2026, 2, 11)
"""A Wednesday inside the fake's matchup week, 9-15 Feb."""


def _clubs_play(*days: int) -> FakeNBA:
    played = [date(2026, 2, day) for day in days]
    slate = [ScheduledGame(week=0, date=day.isoformat(), home="LAL", away="BOS") for day in played]
    return FakeNBA(dated={"LAL": played}, slate=slate)


def test_the_drawer_on_a_player_on_waivers_says_when_he_clears_and_counts_the_games_from_then() -> None:
    waiting = make_player("A B", key="ab", waiver_date=CLEARS)
    yahoo = FakeYahoo(available=[waiting])
    yahoo.priority = 7

    detail = nba_provider(yahoo, nba=_clubs_play(10, 11, 12, 14)).player("", "ab")

    week = {s.label: s.value for s in detail.groups[0].stats}
    assert "Wed 11 Feb" in detail.owner and "#7" in detail.owner
    assert detail.available
    assert week["G left"] == "3"
    assert week["Games"].count("vs BOS") == 3  # the 11th, 12th and 14th


def test_a_free_agent_yahoo_lists_as_one_is_available() -> None:
    free = replace(make_player("A B", key="ab"), owner="Free agent")

    assert nba_provider(FakeYahoo(available=[free]), nba=_clubs_play(10)).player("", "ab").available


def test_the_drawer_on_a_free_agent_counts_every_game_his_club_has_left() -> None:
    free = make_player("A B", key="ab")

    detail = nba_provider(FakeYahoo(available=[free]), nba=_clubs_play(10, 11, 12, 14)).player("", "ab")

    assert "clears" not in detail.owner
    assert {s.label: s.value for s in detail.groups[0].stats}["G left"] == "4"


def test_a_row_whose_line_was_held_past_its_ttl_is_dated_and_a_fresh_one_is_not() -> None:
    printed = datetime(2026, 11, 22, 6, 0, tzinfo=UTC)
    recent = {"held": replace(SEASON_LINE, as_of=printed), "fresh": SEASON_LINE}

    rows = {
        r.player_id: r for r in cards([make_player("H", key="held"), make_player("F", key="fresh")], recent, {}, True)
    }

    assert (rows["held"].as_of, rows["fresh"].as_of) == (printed, None)


def test_a_row_on_waivers_says_when_he_clears_them_and_a_free_agents_says_nothing() -> None:
    waiting = make_player("Waits", waiver_date=CLEARS)
    hurt = make_player("Hurt", status="O", waiver_date=CLEARS)
    free = make_player("Free")

    rows = {
        r.columns["Player"]: r for r in cards([waiting, hurt, free], {}, {"hurt": date(2026, 2, 20)}, by_points=True)
    }

    assert "11 Feb" in rows["Waits"].columns["Status"]
    assert "Wed 11 Feb" in rows["Waits"].notes["Status"]
    assert not rows["Waits"].ruled_out
    assert rows["Hurt"].columns["Status"].startswith("O")
    assert "11 Feb" in rows["Hurt"].columns["Status"]
    assert "20 Feb" in rows["Hurt"].notes["Status"]
    assert "Wed 11 Feb" in rows["Hurt"].notes["Status"]
    assert (rows["Free"].columns["Status"], rows["Free"].notes) == ("", {})


def test_the_drawer_names_his_status_in_words_rather_than_yahoos_code() -> None:
    """'O' alone in a header reads as the figure zero."""
    detail = nba_provider(FakeYahoo(roster=[make_player("A B", key="ab", status="O")])).player("", "ab")

    assert (detail.note, detail.tone) == ("Out", "warning")


def test_a_drawer_without_a_matchup_this_week_has_no_week_group() -> None:
    detail = nba_provider(FakeYahoo(roster=[make_player("A B", key="ab")], matchup_dates=None)).player("", "ab")

    assert "This week" not in [g.title for g in detail.groups]


def test_a_drawer_yahoo_has_no_averages_for_says_so_and_still_opens() -> None:
    yahoo = FakeYahoo(roster=[make_player("A B", key="ab")])
    yahoo.averages_error = YahooAPIError("down")

    detail = nba_provider(yahoo).player("", "ab")

    assert (detail.headline, detail.headline_label) == ("", "No games this season")
    assert {"Season", "Last 30 days"}.isdisjoint(g.title for g in detail.groups)


def test_two_players_compare_with_fewer_turnovers_and_more_of_everything_else_best() -> None:
    yahoo = _averaged(make_player("A B", key="ab"))
    yahoo.roster_players.append(make_player("C D", key="cd"))
    yahoo.lines[Average.SEASON]["cd"] = YahooLine(stats={"12": "12.0", "19": "1.0", "5": ".600"})
    provider = nba_provider(yahoo)

    tables = comparison([provider.player("", "ab"), provider.player("", "cd")]).tables
    [season] = [table for table in tables if table.title == "Season"]

    best = {row.label: row.best for row in season.rows}
    assert (best["PTS"], best["TO"], best["FG%"]) == ([0], [1], [1])


def test_a_category_row_carries_every_category_the_league_scores_as_yahoo_prints_it() -> None:
    """Sorted on its numbers, since as text 9.0 points sits above 20.0; a rate reads '.510', as every page prints it."""
    card = nba_provider(_averaged(make_player("A B"))).roster()[0]

    scored = [c.label for c in CATEGORIES]
    assert [column for column in card.columns if column in scored] == scored
    assert (card.columns["PTS"], card.columns["FG%"], card.columns["FT%"], card.columns["STL"]) == (
        "17.7",
        ".510",
        "—",
        "—",
    )
    assert (card.values["PTS"], card.values["FG%"]) == (17.7, 0.51)
    assert "FT%" not in card.values


def test_a_points_row_carries_fantasy_points_the_three_counts_a_row_has_room_for_and_its_games_left() -> None:
    yahoo = FakeYahoo(roster=[make_player("A B", key="ab")], weights={"12": 1.0})
    yahoo.lines = {Average.LAST_MONTH: {"ab": YahooLine(stats={"12": "17.7", "15": "8.7", "16": "4.0"}, points="30.4")}}

    card = nba_provider(yahoo, league=yahoo_league(scoring_type="headpoint")).roster()[0]

    assert card.values == {"FPTS": 30.4, "PTS": 17.7, "REB": 8.7, "AST": 4.0, GAMES_LEFT: 0.0}
    assert card.roles[GAMES_LEFT] == "games"
    assert "Value" not in card.columns


def test_a_points_table_lists_the_most_fantasy_points_a_game_first() -> None:
    yahoo = FakeYahoo(roster=[make_player("Low", key="low"), make_player("High", key="high")], weights={"12": 1.0})
    yahoo.lines = {Average.LAST_MONTH: {"low": YahooLine(points="10.0"), "high": YahooLine(points="40.0")}}

    roster = nba_provider(yahoo, league=yahoo_league(scoring_type="headpoint")).roster()

    assert [card.columns["Player"] for card in roster] == ["High", "Low"]


def test_a_category_table_carries_each_players_value_a_game_and_lists_the_best_first() -> None:
    """Read on the to-do list's own scale, so the wire and the list agree on a player."""
    yahoo = FakeYahoo(
        roster=[make_player("Bench Guy", key="bench"), make_player("Star Guy", key="star")],
        available=[make_player("Wire Guy", key="wire")],
    )
    nba = FakeNBA(
        stats={
            "Bench Guy": {"recent": RecentForm(games=10, line={"PTS": 4.0, "REB": 2.0})},
            "Star Guy": {"recent": RecentForm(games=10, line={"PTS": 30.0, "REB": 10.0})},
            "Wire Guy": {"recent": RecentForm(games=10, line={"PTS": 12.0, "REB": 5.0})},
        }
    )
    provider = nba_provider(yahoo, nba=nba)

    roster = provider.roster()
    wire = provider.free_agents("", PlayerQuery()).players

    assert [card.columns["Player"] for card in roster] == ["Star Guy", "Bench Guy"]
    assert roster[0].values["Value"] > roster[1].values["Value"]
    assert wire[0].columns["Value"] != "—"


def test_a_table_without_a_matchup_this_week_dashes_its_values() -> None:
    card = nba_provider(FakeYahoo(roster=[make_player("A B")], matchup_dates=None)).roster()[0]

    assert card.columns["Value"] == "—"
    assert "Value" not in card.values


def test_a_table_whose_week_will_not_load_dashes_its_values_and_still_opens() -> None:
    yahoo = FakeYahoo(roster=[make_player("A B")])
    yahoo.wire_error = YahooAPIError("down")

    card = nba_provider(yahoo).roster()[0]

    assert card.columns["Value"] == "—"


def test_the_wire_offers_one_filter_per_position_and_keeps_anybody_eligible_there() -> None:
    yahoo = FakeYahoo(
        available=[
            make_player("Combo Guard", "PG,SG", key="combo"),
            make_player("Big", "PF,C", key="big"),
            make_player("Wing", "SF", key="wing"),
        ]
    )
    yahoo.positions = ["PG", "SG", "G", "SF", "PF", "F", "C", "Util", "BN", "IL"]
    provider = nba_provider(yahoo)

    page = provider.free_agents("", PlayerQuery())

    assert page.positions == ["PG", "SG", "SF", "PF", "C", "G", "F"]
    names = {
        position: {p.columns["Player"] for p in provider.free_agents("", PlayerQuery(position=position)).players}
        for position in ("SG", "C", "F")
    }
    assert names == {"SG": {"Combo Guard"}, "C": {"Big"}, "F": {"Big", "Wing"}}


def test_a_league_without_combined_slots_offers_no_combined_filter() -> None:
    page = nba_provider(FakeYahoo(available=[make_player("Combo Guard", "PG,SG")])).free_agents("", PlayerQuery())

    assert page.positions == ["PG", "SG"]


def test_a_rivals_roster_carries_his_players_averages_too() -> None:
    yahoo = FakeYahoo()
    yahoo.lines = {Average.LAST_MONTH: {"their-team-one": MONTH_LINE}}

    [card] = nba_provider(yahoo).roster_of("", "t.2")

    assert card.columns["PTS"] == "17.7"


def test_the_wire_reads_the_averages_its_own_pages_carry_without_another_request() -> None:
    carried = make_player("Free Man", key="fa", stats={"12": "9.5"}, coverage=Average.LAST_MONTH)
    yahoo = FakeYahoo(available=[carried])

    [card] = nba_provider(yahoo).free_agents("", PlayerQuery()).players

    assert card.columns["PTS"] == "9.5"
    assert yahoo.averaged == []


def test_the_drawer_opens_for_a_player_on_nobodys_roster_or_a_rivals() -> None:
    """The wire and other managers' rosters open the same drawer as your own."""
    yahoo = FakeYahoo(available=[make_player("Free Man", key="fa")])
    provider = nba_provider(yahoo)

    assert provider.player("", "fa").name == "Free Man"
    assert provider.player("", "their-team-one").name == "Their Team One"


def test_a_player_the_league_does_not_know_is_not_found() -> None:
    with pytest.raises(PlayerNotFoundError):
        nba_provider().player("", "nobody")


def test_an_average_is_a_dash_when_there_is_none() -> None:
    """Out of season there is no line to show, and a zero would read as a bad
    one rather than an absent one."""
    yahoo = FakeYahoo(roster=[make_player("A B")])
    yahoo.averages_error = YahooAPIError("down")
    card = nba_provider(yahoo).roster()[0]

    assert card.columns["PTS"] == "—"
    assert "PTS" not in card.values


# ── teammates out ───────────────────────────────────────────────────────

POELTL = make_player("Jakob Poeltl", "C", "TOR", key="poeltl")
BARNES_OUT = [
    InjuryReport(
        name="Scottie Barnes",
        club="TOR",
        status="Out",
        updated=datetime(2026, 11, 18, tzinfo=UTC),
        returns=date(2026, 11, 22),
    )
]


def test_the_wire_carries_whose_absence_a_free_agent_gains_from_with_both_figures() -> None:
    yahoo = FakeYahoo(available=[POELTL, make_player("Somebody Else", key="else")])
    provider = nba_provider(yahoo, nba=FakeNBA(scores=toronto()), espn=FakeESPN(injuries=BARNES_OUT))

    poeltl, other = provider.free_agents("", PlayerQuery()).players

    assert poeltl.dependence is not None
    assert poeltl.dependence.note().startswith("Without Scottie Barnes")
    assert "12.0" in poeltl.dependence.figures
    assert other.dependence is None


def test_a_roster_row_carries_whose_absence_it_hangs_on() -> None:
    provider = nba_provider(
        FakeYahoo(roster=[POELTL]), nba=FakeNBA(scores=toronto()), espn=FakeESPN(injuries=BARNES_OUT)
    )

    [row] = provider.roster()
    assert row.dependence is not None
    [mate] = row.dependence.teammates
    assert (mate.name, row.dependence.direction) == ("Scottie Barnes", "boosted")
    assert mate.expected_return is not None and mate.expected_return.day == date(2026, 11, 22)
    assert row.dependences == [row.dependence]


def test_a_roster_stands_without_dependences_when_the_box_scores_will_not_load() -> None:
    nba = FakeNBA(scores=toronto())
    nba.scores_error = SleeperAPIError("down")
    provider = nba_provider(FakeYahoo(roster=[POELTL]), nba=nba, espn=FakeESPN())

    assert (provider.roster()[0].dependence, provider.roster()[0].dependences) == (None, [])


def test_the_drawer_lists_his_line_without_each_teammate_out() -> None:
    provider = nba_provider(
        FakeYahoo(roster=[POELTL]), nba=FakeNBA(scores=toronto()), espn=FakeESPN(injuries=BARNES_OUT)
    )

    [group] = [g for g in provider.player("", "poeltl").groups if g.title == "Teammates"]

    [row] = group.stats
    assert row.label.startswith("Without Scottie Barnes")
    assert row.tone == "good"
    detail = provider.player("", "poeltl")
    assert [d.label for d in detail.dependences] == [row.label]


def test_a_teammate_who_lately_sat_counts_when_espns_report_will_not_load() -> None:
    espn = FakeESPN(injuries_error=ESPNAPIError("down"))
    provider = nba_provider(FakeYahoo(roster=[POELTL]), nba=FakeNBA(scores=toronto()), espn=espn)

    [group] = [g for g in provider.player("", "poeltl").groups if g.title == "Teammates"]

    assert group.stats[0].label.startswith("With Scottie Barnes")


def test_a_drawer_with_no_teammate_out_has_no_teammates_group() -> None:
    provider = nba_provider(FakeYahoo(roster=[make_player("A B", key="ab")]), nba=FakeNBA(scores=toronto()))

    assert "Teammates" not in [g.title for g in provider.player("", "ab").groups]


READING = Reading(
    player=make_player("A B"),
    line={POINTS.label: 22.1, REBOUNDS.label: 8.3, ASSISTS.label: 4.0, BLOCKS.label: 1.0},
    per_game=41.5,
    games=3,
    average=YahooLine(stats={"12": "12.7", "15": "2.0", "16": "3.3"}, points="30.15"),
)


def test_a_points_league_row_reads_games_left_and_yahoos_fantasy_points_a_game() -> None:
    """Yahoo's figure, as his table row and his drawer show it, not the one the week is weighed on."""
    assert cell(READING, by_points=True) == "3G · 30.15 fpts/g"


def test_a_category_league_row_reads_games_left_and_yahoos_line_a_row_has_room_for() -> None:
    assert cell(READING, by_points=False) == "3G · 12.7p 2.0r 3.3a"


def test_a_row_without_a_schedule_reads_the_game_alone() -> None:
    assert cell(replace(READING, games=None), by_points=True) == "30.15 fpts/g"


def test_a_row_without_yahoos_averages_reads_its_games_alone() -> None:
    assert cell(replace(READING, average=None), by_points=False) == "3G"


def test_a_category_item_names_what_drags_a_player_in_yahoos_figures_or_the_weighed_ones() -> None:
    weak = replace(
        READING,
        line={**(READING.line or {}), "FG%": 0.38, "TO": 2.9},
        weak=(StatCategory("5", "FG%"), StatCategory("19", "TO", fewer_wins=True)),
        average=YahooLine(stats={"5": "0.38"}),
    )

    [player] = compared([("out", "starter", weak)], False)

    figures = {f.label: f for f in player.figures}
    assert figures["Weak in"].value == "FG% .380 · 2.9 TO"
    assert figures["Cat value/g"].hint
    assert "FPTS" not in figures


def test_a_player_weak_nowhere_reads_a_dash() -> None:
    [player] = compared([("out", "starter", READING)], False)

    assert {f.label: f.value for f in player.figures}["Weak in"] == "—"


def test_a_points_item_shows_yahoos_fantasy_points_beside_the_value_it_is_weighed_on() -> None:
    [player] = compared([("in", "bench", READING)], True)

    figures = {f.label: f.value for f in player.figures}
    assert (figures["Pts value/g"], figures["FPTS"]) == ("41.5", "30.15")
    assert "Cat value/g" not in figures


def test_players_compared_carry_the_same_rows_with_a_dash_where_one_has_none() -> None:
    known, unknown = replace(READING, minutes=30.0), replace(READING, per_game=None, games=None)

    rows = [
        [(f.label, f.value) for f in p.figures]
        for p in compared([("in", "bench", known), ("out", "starter", unknown)], True)
    ]

    assert [label for label, _ in rows[0]] == [label for label, _ in rows[1]]
    assert dict(rows[0])["Week"] == "124.5"
    assert dict(rows[1])["Week"] == "—"


def test_a_player_compared_from_a_stale_copy_is_dated_and_a_fresh_one_is_not() -> None:
    printed = datetime(2026, 11, 22, 6, 0, tzinfo=UTC)
    from_average = replace(READING, average=replace(SEASON_LINE, as_of=printed))
    from_row = replace(READING, player=replace(make_player("C D"), as_of=printed))

    stamps = [p.as_of for p in compared([("in", "bench", from_average), ("out", "starter", from_row)], True)]

    assert stamps == [printed, printed]
    assert [p.as_of for p in compared([("in", "bench", READING)], True)] == [None]


def test_games_left_read_as_a_floor_while_the_weeks_schedule_is_not_final() -> None:
    pending = replace(READING, provisional=True)

    assert cell(pending, by_points=True) == "3+G · 30.15 fpts/g"
    [_in] = compared([("in", "bench", pending)], True)
    assert {f.label: f.value for f in _in.figures}["G left"] == "3+"


def test_a_player_compared_carries_when_espn_expects_him_back() -> None:
    hurt, fit = replace(READING, back=date(2026, 12, 3)), READING

    rows = [
        {f.label: f.value for f in p.figures} for p in compared([("in", "bench", hurt), ("out", "starter", fit)], True)
    ]

    assert (rows[0]["Back"], rows[1]["Back"]) == ("~3 Dec", "—")


def _wire(*week: tuple[str, str, float | None, int | None]) -> list[str]:
    """The wire `by_worth` orders, each player `(name, Yahoo status, value a game, games he can play)`."""
    players = [make_player(name, status=status) for name, status, _, _ in week]
    readings = {
        p.player_key: Reading(player=p, line={}, per_game=per, games=games)
        for p, (_, _, per, games) in zip(players, week, strict=True)
    }
    rows = cards(players, {}, {}, by_points=False, readings=readings)
    return [row.columns["Player"] for row in by_worth(rows, readings)]


def test_a_player_ruled_out_this_week_sinks_below_one_who_plays_but_stays_on_the_wire() -> None:
    """Out until after the week, the best value a game adds nothing to it."""
    order = _wire(("Out", "O", 12.6, 0), ("Plays", "", 9.0, 2))

    assert order == ["Plays", "Out"]


def test_a_player_back_in_time_counts_the_games_after_his_return() -> None:
    assert _wire(("Steady", "", 9.0, 1), ("Back Sat", "O", 12.0, 2)) == ["Back Sat", "Steady"]


def test_a_game_time_decision_is_discounted_not_dropped() -> None:
    order = _wire(("Sure", "", 9.5, 3), ("Doubt", "GTD", 10.0, 3), ("Lesser", "", 9.0, 3))

    assert order == ["Sure", "Doubt", "Lesser"]  # 28.5, then 28 (his next game at 0.8), then 27


def test_with_no_games_left_those_who_can_play_still_lead_then_a_games_value() -> None:
    order = _wire(("Out", "O", 12.6, 0), ("Better", "", 9.0, 0), ("Worse", "", 8.0, 0))

    assert order == ["Better", "Worse", "Out"]


def test_a_player_whose_week_cannot_be_read_follows_in_his_own_order() -> None:
    order = _wire(("Unread", "", None, 3), ("Unscheduled", "", 9.0, None), ("Read", "", 5.0, 1))

    assert order == ["Read", "Unscheduled", "Unread"]  # the rest as the table ranks them: by value a game, blanks last


def test_a_wire_row_without_his_minutes_or_his_rostered_share_shows_dashes() -> None:
    """Shown where others on the page have them: a dash, not a nought that reads as nobody rostering him."""
    held = replace(make_player("Held", key="held"), rostered=40.0, rostered_change=1.0)
    [bare, _] = sorted(
        cards([make_player("Bare", key="bare"), held], {}, {}, by_points=False, wire=True),
        key=lambda card: card.player_id,
    )

    assert (bare.columns["Min"], bare.columns["Rost"]) == ("—", "—")
    assert "Min" not in bare.values and "Rost" not in bare.values


SLUMP = Streak(
    hot=False,
    games=5,
    recent=4.1,
    usual=10.2,
    line={},
    ahead={},
    swings=(Swing(StatCategory("5", "FG%"), 0.226, 0.470), Swing(StatCategory("18", "BLK"), 0.4, 1.3)),
)


def test_an_item_carries_a_players_streak_and_a_return_in_doubt() -> None:
    sunk = replace(READING, streak=SLUMP, missed=5)

    [player, steady] = compared([("out", "starter", sunk), ("in", "free agent", READING)], False)

    figures = {f.label: f for f in player.figures}
    assert (figures[FORM].value, figures[FORM].tone) == (SLUMP_LABEL, "warning")
    hint = figures[FORM].hint or ""
    assert "4.1" in hint and ".226" in hint and "1.3" in hint
    assert figures[BACK].tone == "warning" and "5" in figures[BACK].value
    assert {f.label: f.value for f in steady.figures}[FORM] == "—"


def test_a_category_row_marks_a_value_read_on_a_streak_and_says_which() -> None:
    sunk = replace(READING, player=make_player("Sunk", key="sunk"), streak=SLUMP)
    hot = replace(READING, player=make_player("Hot", key="hot"), streak=replace(SLUMP, hot=True, swings=()))
    steady = replace(READING, player=make_player("Steady", key="steady"))
    readings = {r.player.player_key: r for r in (sunk, hot, steady)}

    rows = {r.player_id: r for r in cards([r.player for r in readings.values()], {}, {}, False, readings=readings)}

    assert rows["sunk"].columns[VALUE].endswith(DOWN) and rows["sunk"].notes[VALUE].startswith(SLUMP_LABEL)
    assert rows["hot"].columns[VALUE].endswith(UP) and rows["hot"].notes[VALUE].startswith(HOT_LABEL)
    assert VALUE not in rows["steady"].notes


def test_a_category_row_counts_his_games_left_on_a_roster_and_the_wire_and_folds_its_categories() -> None:
    scored = [StatCategory("12", "PTS"), StatCategory("15", "REB")]
    out = replace(READING, player=make_player("Out", key="out"), games=None)
    readings = {r.player.player_key: r for r in (READING, out)}

    held = {
        r.player_id: r
        for r in cards([r.player for r in readings.values()], {}, {}, False, scored=scored, readings=readings)
    }
    [wire] = cards([READING.player], {}, {}, False, scored=scored, readings=readings, wire=True)

    row = held[READING.player.player_key]
    assert (row.columns[GAMES_LEFT], row.values[GAMES_LEFT]) == ("3", 3.0)
    assert held["out"].columns[GAMES_LEFT] == "—" and GAMES_LEFT not in held["out"].values
    assert row.folded == ["PTS", "REB"] and wire.columns[GAMES_LEFT] == "3"
    assert "30 days" in row.folded_over


def test_a_shooting_collapse_is_its_own_form_row_and_row_note() -> None:
    cold = Shooting(StatCategory("5", "FG%"), now=0.292, usual=0.463, attempts=15.6)
    brick = replace(READING, player=make_player("Brick", key="brick"), shooting=(cold,))

    [player] = compared([("out", "starter", brick)], False)
    [row] = cards([brick.player], {}, {}, False, readings={"brick": brick})

    form = {f.label: f for f in player.figures}[FORM]
    assert (form.value, form.tone) == (COLD_SHOOTING, "warning") and ".292" in (form.hint or "")
    assert COLD_SHOOTING in row.notes[VALUE]


def test_a_trades_pricing_line_carries_every_label_the_week_plan_reads_him_by() -> None:
    day = date(2026, 11, 2)
    often = replace(
        READING,
        per_game=12.0,
        season_value=10.0,
        streak=SLUMP,
        availability=Availability(
            played=12, scheduled=18, spells=((day, day), (date(2026, 11, 20), date(2026, 11, 23)))
        ),
        injury="Left hip, soreness",
        role=Role(games=5, minutes=22.0, window=28.0),
        taking="Kel'el Ware",
        missed=5,
    )

    found = priced(often, by_points=False)

    assert found is not None and found.label == READING.player.name
    for said in (SLUMP_LABEL, "Left hip, soreness", "12 of 18", "Kel'el Ware", "5 straight", f"{10.0 * 12 / 18:.1f}"):
        assert said in found.value
    assert priced(READING, by_points=False) is None


def test_a_wire_rows_standing_weighs_a_percentage_by_its_impact_not_its_rate() -> None:
    """.620 on 3 shots a game moves a team's FG% less than .540 on 12: the second leads, rate notwithstanding."""
    shots = {
        "big": ({FIELD_GOALS.label: 0.620, FIELD_GOALS.attempted: 3.0, BLOCKS.label: 2.0}),
        "guard": ({FIELD_GOALS.label: 0.540, FIELD_GOALS.attempted: 12.0, BLOCKS.label: 0.2}),
        "brick": ({FIELD_GOALS.label: 0.380, FIELD_GOALS.attempted: 10.0, BLOCKS.label: 0.4}),
    }
    readings = {key: replace(READING, player=make_player(key, key=key), line=line) for key, line in shots.items()}
    rows = cards([r.player for r in readings.values()], {}, {}, False, readings=readings, wire=True)
    scored = [StatCategory("5", "FG%"), StatCategory("18", "BLK")]

    read = {row.player_id: row.standing for row in standing(rows, readings, scored)}

    assert read["guard"]["FG%"] > read["big"]["FG%"] > 0 > read["brick"]["FG%"]
    assert read["big"]["BLK"] > read["guard"]["BLK"]


def test_a_points_league_wire_row_has_no_standing() -> None:
    [row] = cards([READING.player], {}, {}, True, readings={READING.player.player_key: READING}, wire=True)

    assert standing([row], {READING.player.player_key: READING}, ()) == [row]


def test_a_points_league_wire_row_counts_his_games_left_as_a_category_row_does() -> None:
    [row] = cards([READING.player], {}, {}, True, readings={READING.player.player_key: READING}, wire=True)

    assert (row.columns[GAMES_LEFT], row.values[GAMES_LEFT], row.roles[GAMES_LEFT]) == ("3", 3.0, "games")
