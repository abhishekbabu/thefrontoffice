"""Tests for putting the engines' figures into words: `adapters/inbound/presenting.py`."""

import re

import pytest
from support.simulation import odds_split

from thefrontoffice.adapters.inbound import presenting
from thefrontoffice.application.week import SeasonView, WeekView, WirePage
from thefrontoffice.domain.models import (
    Action,
    Forecast,
    LeagueSchedule,
    MarginRange,
    PickupChance,
    PlayerCard,
    PlayerPage,
    PlayerQuery,
    PlayoffOdds,
    ScheduleRow,
    StandingRow,
    Stat,
    Summary,
    TeamOdds,
)


def _forecast(win: float) -> Forecast:
    return Forecast(win=win, margin=MarginRange(low=-36, median=-10, high=-6), simulations=1)


# ── the week ────────────────────────────────────────────────────────────


def _week_at(win: float) -> Summary:
    return presenting.week(WeekView(summary=Summary(headline=[Stat(label="Week", value="7")]), forecast=_forecast(win)))


def test_the_chance_of_winning_leads_the_providers_header() -> None:
    assert [s.label for s in _week_at(0.01).headline] == ["Win chance", "Week"]  # the margin rides with the chance


def test_a_long_shot_week_is_flagged_as_a_warning() -> None:
    assert _week_at(0.01).headline[0].tone == "warning"


def test_a_week_with_nothing_simulated_is_the_providers_alone() -> None:
    week = Summary(headline=[Stat(label="Week", value="7")])

    assert presenting.week(WeekView(summary=week)) == week


def test_the_week_header_carries_the_playoff_chance_and_what_this_week_is_worth() -> None:
    forecast = Forecast(win=0.5, margin=MarginRange(low=-1, median=0, high=1), simulations=1)

    summary = presenting.week(WeekView(summary=Summary(), forecast=forecast, odds=odds_split(0.9, 0.5)))

    [_, stat] = summary.headline
    assert stat.label == "Playoffs"
    assert _percents(stat.value) == [90, 50]  # after a win, then a loss; the 70% between them is not repeated


def test_a_playoff_chance_with_no_split_is_the_chance_alone() -> None:
    odds = PlayoffOdds(spots=1, teams=[], playoffs=0.42, simulations=1)

    [stat] = presenting.week(WeekView(summary=Summary(), odds=odds)).headline

    assert _percents(stat.value) == [42]


def _percents(text: str) -> list[int]:
    return [int(figure) for figure in re.findall(r"(\d+)%", text)]


def test_the_table_carries_each_teams_chance_on_its_row() -> None:
    schedule = LeagueSchedule(
        standings=[StandingRow(rank=1, name="A", team_id="a"), StandingRow(rank=2, name="Z", team_id="z")]
    )
    odds = PlayoffOdds(spots=1, teams=[TeamOdds(team_id="a", name="A", playoffs=0.61)], playoffs=0.61, simulations=1)

    attached = presenting.season(SeasonView(schedule=schedule, odds=odds))
    a, z = attached.standings

    assert (a.playoffs, z.playoffs) == ("61%", "")


def test_the_seasons_header_weighs_this_week_as_the_weeks_header_does() -> None:
    """One chance shown two ways on two pages reads as a bug in one of them."""
    odds = PlayoffOdds(spots=1, teams=[], playoffs=0.88, with_win=0.96, with_loss=0.79, simulations=1)

    headline = presenting.season(SeasonView(schedule=LeagueSchedule(), odds=odds, win=0.01)).headline

    # A one-in-a-hundred win weighs the 79% after a loss, not the season's 88%.
    assert {s.label: s.value for s in headline}["Playoffs"] == "79%"


def test_each_week_still_to_decide_carries_your_chance_of_winning_it() -> None:
    """The week being played reads the week's own forecast, as its header does; the weeks after, the season's."""
    odds = PlayoffOdds(spots=1, playoffs=0.5, simulations=1, weeks={7: 0.4, 8: 0.7})
    season = [
        ScheduleRow(label="Week 6", week=6, result="5-4", outcome="won"),
        ScheduleRow(label="Week 7", week=7, is_current=True),
        ScheduleRow(label="Week 8", week=8),
        ScheduleRow(label="Week 9", week=9, playoffs=True),
    ]

    rows = presenting.season(SeasonView(schedule=LeagueSchedule(season=season), odds=odds, win=0.12)).season

    assert [row.win for row in rows] == [None, 0.12, 0.7, None]


# ── the wire ────────────────────────────────────────────────────────────


class _Wire:
    """A page of free agents with what each is priced at, and the query it was asked."""

    def __init__(self, *ids: str, chances: list[PickupChance] | None = None, priced: bool = True) -> None:
        self.page = PlayerPage(
            players=[
                PlayerCard(player_id=pid, columns={"Player": pid, "Fits": "+1.0", "Opponent": "MIA"}) for pid in ids
            ]
        )
        self.chances = chances or []
        self.priced = priced
        self.asked: list[PlayerQuery] = []

    def wire(self, league_id: str, query: PlayerQuery) -> WirePage:
        self.asked.append(query)
        return WirePage(page=self.page, chances=self.chances, priced=self.priced)


def _wire(source: _Wire, query: PlayerQuery | None = None) -> PlayerPage:
    return presenting.wire(source, "L1", query or PlayerQuery())


def test_a_priced_page_shows_the_chance_beside_the_fit_and_a_dash_for_the_rest() -> None:
    page = _wire(_Wire("a", "b", chances=[PickupChance(player_id="a", win_change=0.019, title="Start A")]))

    a, b = page.players
    assert list(a.columns) == ["Player", "Fits", presenting.WIN_COLUMN, "Opponent"]
    assert (a.columns[presenting.WIN_COLUMN], a.values[presenting.WIN_COLUMN]) == ("+1.9%", 0.019)
    assert b.columns[presenting.WIN_COLUMN] == "—" and presenting.WIN_COLUMN not in b.values


def test_ordering_by_the_chance_keeps_the_unpriced_last_either_way() -> None:
    chances = [
        PickupChance(player_id="a", win_change=-0.01, title=""),
        PickupChance(player_id="c", win_change=0.02, title=""),
    ]

    for descending, expected in ((True, ["c", "a", "b"]), (False, ["a", "c", "b"])):
        query = PlayerQuery(sort=presenting.WIN_COLUMN, descending=descending)
        page = _wire(_Wire("a", "b", "c", chances=chances), query)
        assert [p.player_id for p in page.players] == expected


def test_sorting_by_the_chance_asks_the_competition_for_its_own_ranking() -> None:
    """The chance is priced for one page, so it cannot rank the pool the page is cut from."""
    source = _Wire("a")

    _wire(source, PlayerQuery(sort=presenting.WIN_COLUMN))
    _wire(source, PlayerQuery(sort="Proj"))

    assert [q.sort for q in source.asked] == ["", "Proj"]


def test_a_change_too_small_to_tell_from_noise_reads_as_none() -> None:
    assert [presenting.win_change(c) for c in (0.028, -0.004, 0.0001)] == ["+2.8%", "−0.4%", "no change"]


def test_each_priced_item_says_what_it_does_to_the_chance_in_words_and_tone() -> None:
    actions = [
        Action(kind="lineup", urgency="now", title="Start A", reason="r", win_change=0.028),
        Action(kind="lineup", urgency="now", title="Start B", reason="r", win_change=-0.004),
        Action(kind="lineup", urgency="now", title="Start C", reason="r"),
    ]
    week = presenting.week(WeekView(summary=Summary(actions=actions)))

    assert week.actions is not None
    gain, cost, unpriced = week.actions
    assert gain.chance is not None and (gain.chance.value, gain.chance.tone) == ("+2.8% to win", "good")
    assert cost.chance is not None and (cost.chance.value, cost.chance.tone) == ("−0.4% to win", "warning")
    assert unpriced.chance is None


@pytest.mark.parametrize(
    "source",
    [
        _Wire("a", chances=[PickupChance(player_id="a", win_change=0.002, title="")]),
        _Wire("a", chances=[PickupChance(player_id="a", win_change=-0.004, title="")]),
        _Wire("a"),
        _Wire("a", chances=[PickupChance(player_id="a", win_change=0.05, title="")], priced=False),
    ],
    ids=["small-gain", "small-loss", "nothing-priced", "never-priced"],
)
def test_a_page_where_no_pickup_moves_the_chance_noticeably_has_no_chance_column(source: _Wire) -> None:
    """A column of "no change" and ±0.2% is one to read past."""
    assert presenting.WIN_COLUMN not in _wire(source).players[0].columns


def test_sorting_by_the_chance_keeps_its_column_however_small() -> None:
    chances = [PickupChance(player_id="a", win_change=0.001, title="")]
    page = _wire(_Wire("a", chances=chances), PlayerQuery(sort=presenting.WIN_COLUMN))

    assert page.players[0].values[presenting.WIN_COLUMN] == 0.001


def test_your_row_in_the_table_reads_the_chance_the_header_does() -> None:
    """The header weighs this week by its forecast; your row is the same chance, so it reads the same."""
    schedule = LeagueSchedule(
        standings=[
            StandingRow(rank=1, name="Me", team_id="me", is_mine=True),
            StandingRow(rank=2, name="Them", team_id="them"),
        ]
    )
    odds = PlayoffOdds(
        spots=1,
        teams=[TeamOdds(team_id="me", name="Me", playoffs=0.88), TeamOdds(team_id="them", name="Them", playoffs=0.4)],
        playoffs=0.88,
        with_win=0.96,
        with_loss=0.79,
        simulations=1,
    )

    attached = presenting.season(SeasonView(schedule=schedule, odds=odds, win=0.99))
    header = {s.label: s.value for s in attached.headline}["Playoffs"]

    assert [row.playoffs for row in attached.standings] == [header, "40%"]


def test_a_provisional_forecast_says_so_beside_the_chance() -> None:
    forecast = _forecast(0.55).model_copy(update={"provisional": True})
    summary = presenting.week(WeekView(summary=Summary(), forecast=forecast))

    assert "provisional" in summary.headline[0].value
    assert "provisional" not in _week_at(0.55).headline[0].value
