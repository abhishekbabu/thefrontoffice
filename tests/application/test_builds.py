"""Tests for a league's build — kept, fitted and what it changes: `application/builds.py`."""

import pytest
from support.stores import FakeBuildStore, FakeUntouchable
from support.wiring import FakeCompetition

from thefrontoffice.application.builds import BuildEngine, Builds, applied
from thefrontoffice.domain.errors import InvalidRequestError, UnsupportedError
from thefrontoffice.domain.models import (
    PLAYER_COLUMN,
    Build,
    LeagueSchedule,
    PlayerCard,
    PlayerPage,
    PlayerQuery,
    ScheduleRow,
    TeamNeeds,
)

ODDS = {"FG%": 0.2, "PTS": 0.6, "REB": 0.55, "AST": 0.3, "BLK": 0.6}


def _card(pid: str, **values: float) -> PlayerCard:
    return PlayerCard(player_id=pid, columns={PLAYER_COLUMN: pid.title()}, values=values)


WIRE = [
    # The wire in the competition's order: an assist man first, a big after him.
    _card("dimer", AST=8.0, REB=2.0, BLK=0.1),
    _card("passer", AST=6.0, REB=3.0, BLK=0.2),
    _card("big", AST=1.0, REB=11.0, BLK=2.0),
    _card("wing", AST=2.0, REB=5.0, BLK=0.8),
]

ROSTER = [
    # His value is mostly assists, which a build punting AST gives up.
    _card("guard", AST=9.0, REB=3.0, BLK=0.2),
    _card("center", AST=1.5, REB=12.0, BLK=2.5),
]

NEEDS = TeamNeeds(team_id="t.1", team="Mine", is_mine=True, format="categories", weak=["AST", "REB"])


class _League(FakeCompetition):
    def __init__(self, season: list[ScheduleRow] | None = None) -> None:
        self.season = season or []
        self.asked: list[PlayerQuery] = []

    def schedule(self, league_id: str) -> LeagueSchedule:
        return LeagueSchedule(season=self.season)

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        self.asked.append(query)
        return PlayerPage(players=WIRE, total=len(WIRE))

    def roster(self, league_id: str) -> list[PlayerCard]:
        return ROSTER


class _Odds:
    def __init__(self, odds: dict[str, float] | None = None, *, fails: bool = False) -> None:
        self.odds = odds if odds is not None else ODDS
        self.fails = fails

    def category_odds(self, league_id: str) -> dict[str, float]:
        if self.fails:
            raise UnsupportedError("This league", "a trade search where every category counts in the table")
        return self.odds


class _Needs:
    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        return [NEEDS]


def _engine(
    provider: _League | None = None,
    *,
    odds: _Odds | None = None,
    store: FakeBuildStore | None = None,
    marked: tuple[str, ...] = (),
    needs: bool = True,
) -> BuildEngine:
    return BuildEngine(
        provider or _League(),
        builds=Builds(store or FakeBuildStore(), "nba-yahoo"),
        marks=FakeUntouchable(*marked),
        odds=odds if odds is not None else _Odds(),
        needs=_Needs() if needs else None,
    )


SEASON = [
    ScheduleRow(label="Week 1", week=1, categories={"FG%": "lost", "PTS": "won", "AST": "lost"}),
    ScheduleRow(label="Week 2", week=2, categories={"FG%": "lost", "PTS": "won", "AST": "won"}),
]


# ── the plan ────────────────────────────────────────────────────────────


def test_a_plan_fits_the_weeks_left_and_names_the_leagues_categories() -> None:
    plan = _engine().plan("L1")

    assert plan.categories == list(ODDS)
    assert plan.source == "forecast"
    assert plan.fits[0].punted == ["FG%", "AST"]
    assert plan.build == Build()


def test_a_plan_without_the_weeks_left_fits_the_season_so_far() -> None:
    plan = _engine(_League(SEASON), odds=_Odds({})).plan("L1")

    assert (plan.categories, plan.source) == (["FG%", "PTS", "AST"], "season")
    assert plan.fits[0].punted == ["FG%"]


def test_a_plan_whose_weeks_left_cannot_be_read_fits_the_season_so_far() -> None:
    plan = _engine(_League(SEASON), odds=_Odds(fails=True)).plan("L1")

    assert plan.source == "season"


def test_a_points_league_has_an_empty_plan() -> None:
    plan = _engine(_League([ScheduleRow(label="Week 1", week=1, result="101-99")]), odds=_Odds({})).plan("L1")

    assert (plan.categories, plan.fits, plan.changes) == ([], [], [])


def test_the_profile_reads_the_season() -> None:
    profile = _engine(_League(SEASON)).profile("L1")

    assert [(t.name, t.won, t.lost) for t in profile.totals] == [("FG%", 0, 2), ("PTS", 2, 0), ("AST", 1, 1)]


# ── choosing ────────────────────────────────────────────────────────────


def test_a_chosen_build_is_kept_for_the_league_and_read_back() -> None:
    store = FakeBuildStore()
    engine = _engine(store=store)

    engine.choose("L1", Build(punted=["AST", "FG%"]))

    assert engine.plan("L1").build == Build(punted=["FG%", "AST"])
    assert applied(Builds(store, "nba-yahoo"), "L1").punted == ["FG%", "AST"]
    assert applied(Builds(store, "nba-yahoo"), "L2").punted == []


def test_a_build_punting_a_category_the_league_does_not_score_is_refused() -> None:
    with pytest.raises(InvalidRequestError, match="DD"):
        _engine().choose("L1", Build(punted=["DD"]))


def test_a_build_punting_half_the_categories_or_more_is_refused() -> None:
    with pytest.raises(InvalidRequestError, match="more than half"):
        _engine().choose("L1", Build(punted=["FG%", "AST", "BLK"]))


def test_a_points_league_takes_no_build() -> None:
    with pytest.raises(InvalidRequestError):
        _engine(odds=_Odds({})).choose("L1", Build(punted=["RB"]))


def test_without_builds_kept_none_is_applied() -> None:
    assert applied(None, "L1") == Build()


# ── what a build changes ────────────────────────────────────────────────


def test_punting_assists_lifts_a_rebounder_up_the_wire_ranked_by_your_needs() -> None:
    plan = _engine().choose("L1", Build(punted=["AST"]))

    # By AST and REB: big, dimer, passer, wing. By REB alone: big, wing, passer, dimer.
    adds = [change for change in plan.changes if change.kind == "add"]
    assert [(a.player_id, a.places) for a in adds] == [("wing", 2)]


def test_punting_assists_names_the_player_whose_value_rests_on_them_to_sell() -> None:
    plan = _engine().choose("L1", Build(punted=["AST"]))

    sells = [change for change in plan.changes if change.kind == "sell"]
    assert [(s.player_id, s.categories) for s in sells] == [("guard", ["AST"])]


def test_an_untouchable_is_never_named_to_sell() -> None:
    plan = _engine(marked=("guard",)).choose("L1", Build(punted=["AST"]))

    assert all(change.player_id != "guard" for change in plan.changes)


def test_no_punt_changes_nothing_and_reads_no_wire() -> None:
    provider = _League()

    plan = _engine(provider).plan("L1")

    assert plan.changes == []
    assert provider.asked == []


def test_without_your_needs_a_build_names_no_changes() -> None:
    plan = _engine(needs=False).choose("L1", Build(punted=["AST"]))

    assert plan.changes == []
