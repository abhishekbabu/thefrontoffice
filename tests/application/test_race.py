"""Tests for the playoff race said in this week's results: `application/race.py`.

Races here are built by hand, in points leagues (a week won outright) and
category leagues (a week that can end level, or one counting every category),
so each test can say what the mathematics must conclude.
"""

import itertools
import random
from collections import Counter

import pytest

from thefrontoffice.application.race import (
    RaceEngine,
    left_to_play,
    minimal_terms,
    playoff_race,
    standing,
    standings_by_outcome,
)
from thefrontoffice.application.season import SeasonEngine
from thefrontoffice.domain.errors import PlatformError
from thefrontoffice.domain.models import (
    Fixture,
    PlayoffRace,
    Race,
    RaceTeam,
    SeasonInput,
    TeamRecord,
    TeamWeek,
)


def _team(team_id: str, wins: int, losses: int, ties: int = 0, points: float = 0.0) -> TeamRecord:
    return TeamRecord(team_id=team_id, name=team_id.upper(), wins=wins, losses=losses, ties=ties, points_for=points)


def _race(
    teams: list[TeamRecord],
    fixtures: list[Fixture],
    *,
    spots: int,
    mine: str = "a",
    byes: int = 0,
    per_fixture: int = 1,
    draws: bool = False,
) -> Race:
    return Race(
        teams=tuple(teams),
        fixtures=tuple(fixtures),
        spots=spots,
        mine=mine,
        week=min((f.week for f in fixtures), default=1),
        byes=byes,
        per_fixture=per_fixture,
        draws=draws,
        tiebreak="points",
    )


def _team_in(race: PlayoffRace, team_id: str) -> RaceTeam:
    return next(team for team in race.teams if team.team_id == team_id)


def _ways(team: RaceTeam) -> dict[tuple[str, str], list[list[tuple[str, bool]]]]:
    """Each scenario's conditions, as (team, wins) pairs, by (place, way)."""
    return {(s.target, s.way): [[(r.team_id, r.wins) for r in c.results] for c in s.conditions] for s in team.scenarios}


# ── a points league's last week ─────────────────────────────────────────────

LAST_WEEK = [Fixture(14, "a", "d"), Fixture(14, "b", "c")]
"""Two places, one week left: A is two wins clear, B and C play for the second, D is a win short of either."""


def _last_week() -> PlayoffRace:
    teams = [_team("a", 8, 4), _team("b", 7, 5), _team("c", 7, 5), _team("d", 6, 6)]
    return playoff_race(_race(teams, LAST_WEEK, spots=2))


def test_a_lead_nobody_can_reach_is_clinched_whatever_this_week_brings() -> None:
    a = _team_in(_last_week(), "a")

    assert a.status == "clinched"
    assert _ways(a)[("playoffs", "clinches")] == [[]]
    # Safe in, it races on for the first seed, which a win settles.
    assert _ways(a)[("first", "clinches")][0] == [("a", True)]


def test_a_winner_take_all_week_clinches_with_a_win_and_ends_with_a_loss() -> None:
    b = _team_in(_last_week(), "b")

    assert b.status == "live" and b.live
    assert _ways(b)[("playoffs", "clinches")] == [[("b", True)]]
    assert _ways(b)[("playoffs", "eliminated")] == [[("b", False)]]


def test_a_team_no_result_can_lift_is_out_already() -> None:
    d = _team_in(_last_week(), "d")

    assert d.status == "eliminated"
    assert _ways(d) == {("playoffs", "eliminated"): [[]]}


def test_the_last_week_is_said_to_be_the_last() -> None:
    race = _last_week()

    assert race.final
    assert [team.team_id for team in race.teams] == ["a", "b", "c", "d"]  # table order


# ── a loss that still clinches, if a rival loses ─────────────────────────────


def _rivals() -> PlayoffRace:
    """Three places: Z is clear, you (M) and X are 7-5, Y 6-6; you play the bottom team, X plays Y."""
    teams = [
        _team("z", 10, 2),
        _team("m", 7, 5),
        _team("x", 7, 5),
        _team("y", 6, 6),
        _team("w", 5, 7),
        _team("v", 1, 11),
    ]
    fixtures = [Fixture(14, "m", "v"), Fixture(14, "x", "y"), Fixture(14, "z", "w")]
    return playoff_race(_race(teams, fixtures, spots=3, mine="m"))


def test_a_win_clinches_and_so_does_the_rival_level_with_you_winning() -> None:
    """X beating Y leaves Y a game behind you whatever you do: the condition needs no result of yours."""
    m = _team_in(_rivals(), "m")

    sure = [c for s in m.scenarios if (s.target, s.way) == ("playoffs", "clinches") for c in s.conditions]
    outright = [[(r.team_id, r.wins) for r in c.results] for c in sure if not c.tiebreak]
    assert outright == [[("m", True)], [("x", True)]]
    assert m.mine and m.line.startswith("You clinch")


def test_a_place_that_holds_only_if_a_level_record_goes_its_way_is_marked_as_the_tiebreak() -> None:
    """Losing while Y beats X leaves you, X and Y level at 7-6 for two places behind Z: points decide it. Every
    other way you are in outright, so the tiebreak's condition is what is left: otherwise, on points."""
    m = _team_in(_rivals(), "m")

    tied = [
        [(r.team_id, r.wins) for r in c.results]
        for s in m.scenarios
        if (s.target, s.way) == ("playoffs", "clinches")
        for c in s.conditions
        if c.tiebreak
    ]
    assert tied == [[]]


def test_a_results_side_is_the_rival_higher_in_the_table() -> None:
    """X against Y is said from X's side, the team level with you, not Y's."""
    m = _team_in(_rivals(), "m")

    named = {r.team_id for s in m.scenarios for c in s.conditions for r in c.results if not r.mine}
    assert named == {"x"}


# ── byes and the first seed ─────────────────────────────────────────────────


def test_a_team_safely_in_races_for_the_bye() -> None:
    """Six places, two byes: A and B are clear of seventh, and their head-to-head decides the second bye."""
    teams = [
        _team("a", 9, 3),
        _team("b", 9, 3),
        _team("c", 8, 4),
        _team("d", 6, 6),
        _team("e", 6, 6),
        _team("f", 6, 6),
        _team("g", 6, 6),
        _team("h", 2, 10),
    ]
    fixtures = [Fixture(14, "a", "b"), Fixture(14, "c", "h"), Fixture(14, "d", "e"), Fixture(14, "f", "g")]
    race = playoff_race(_race(teams, fixtures, spots=6, byes=2))

    a = _team_in(race, "a")
    assert race.byes == 2
    assert a.status == "clinched"
    assert _ways(a)[("bye", "clinches")][0] == [("a", True)]
    assert a.line.startswith("In · a bye")


def test_without_byes_the_first_seed_is_still_raced_for() -> None:
    teams = [_team("a", 9, 3), _team("b", 8, 4), _team("c", 4, 8), _team("d", 3, 9)]
    race = playoff_race(_race(teams, [Fixture(14, "a", "b"), Fixture(14, "c", "d")], spots=2))

    a = _team_in(race, "a")
    assert {s.target for s in a.scenarios} == {"playoffs", "first"}
    assert race.byes == 0


# ── two weeks left ──────────────────────────────────────────────────────────


def test_with_two_weeks_left_a_win_now_clinches_only_what_next_week_cannot_undo() -> None:
    """A is a win ahead of B with two to play: winning now puts A two clear of B's best."""
    teams = [_team("a", 8, 4), _team("b", 7, 5), _team("c", 3, 9), _team("d", 3, 9)]
    fixtures = [Fixture(13, "a", "c"), Fixture(13, "b", "d"), Fixture(14, "a", "d"), Fixture(14, "b", "c")]
    race = playoff_race(_race(teams, fixtures, spots=1))

    a = _team_in(race, "a")
    assert not race.final
    clinch = (
        _ways(a)[("first", "clinches")] if ("first", "clinches") in _ways(a) else _ways(a)[("playoffs", "clinches")]
    )
    assert [("a", True), ("b", False)] in clinch
    assert ("playoffs", "eliminated") not in _ways(a)


# ── category leagues ────────────────────────────────────────────────────────


def test_a_week_that_can_end_level_lets_two_rivals_both_reach_a_mark() -> None:
    """B and C play each other one game short of A: only a drawn week brings both level with A."""
    teams = [_team("a", 5, 1), _team("b", 4, 1, 1), _team("c", 4, 1, 1), _team("d", 0, 6)]
    left = [Fixture(7, "b", "c")]
    values = {t.team_id: 2 * t.wins + t.ties for t in teams}

    can_draw = standing(values, left_to_play(_race(teams, left, spots=2, draws=True), left), "a", 2)
    cannot = standing(values, left_to_play(_race(teams, left, spots=2), left), "a", 2)

    assert (can_draw, cannot) == ("in_on_tiebreak", "in")


def test_a_league_counting_every_category_says_only_what_is_settled() -> None:
    """A week hands out nine results, so it is not one win to condition on: only certainties are said."""
    teams = [_team("a", 60, 30), _team("b", 30, 60), _team("c", 45, 45), _team("d", 45, 45)]
    fixtures = [Fixture(10, "a", "b"), Fixture(10, "c", "d")]
    race = playoff_race(_race(teams, fixtures, spots=1, per_fixture=9, draws=True))

    played, _ = standings_by_outcome(_race(teams, fixtures, spots=1, per_fixture=9, draws=True))
    assert played == []
    assert _team_in(race, "a").status == "clinched"
    assert _team_in(race, "b").status == "eliminated"
    assert all(not c.results for team in race.teams for s in team.scenarios for c in s.conditions)


# ── chances from the simulation ─────────────────────────────────────────────


def test_each_conditions_chance_is_how_often_the_simulated_week_went_that_way() -> None:
    teams = [_team("a", 8, 4), _team("b", 7, 5), _team("c", 7, 5), _team("d", 6, 6)]
    tally = {frozenset({"a", "b"}): 60, frozenset({"d", "c"}): 30, frozenset({"a"}): 10}

    b = _team_in(playoff_race(_race(teams, LAST_WEEK, spots=2), tally=tally), "b")

    clinch = next(s for s in b.scenarios if s.way == "clinches")
    out = next(s for s in b.scenarios if s.way == "eliminated")
    assert clinch.chance == pytest.approx(0.6)
    assert out.chance == pytest.approx(0.3)  # a drawn week is neither


def test_without_a_simulation_no_chance_is_given() -> None:
    b = _team_in(_last_week(), "b")

    assert b.playoffs is None
    assert all(s.chance is None for s in b.scenarios)


# ── the mathematics, against every way the season can go ───────────────────


def _by_hand(values: dict[str, int], fixtures: list[tuple[str, str]], team: str, places: int, draws: bool) -> str:
    """Every completion of the season played, and the standing it implies, the slow way."""
    splits = [(2, 0), (0, 2), *([(1, 1)] if draws else [])]
    level_or_past = past = True
    never_past = never_level = True
    for results in itertools.product(splits, repeat=len(fixtures)):
        final = dict(values)
        for (home, away), (got_home, got_away) in zip(fixtures, results, strict=True):
            final[home] += got_home
            final[away] += got_away
        at_least = sum(1 for other in final if other != team and final[other] >= final[team])
        above = sum(1 for other in final if other != team and final[other] > final[team])
        never_level &= at_least < places
        never_past &= above < places
        past &= above >= places
        level_or_past &= at_least >= places
    if never_level:
        return "in"
    if past:
        return "out"
    if never_past:
        return "in_on_tiebreak"
    if level_or_past:
        return "out_on_tiebreak"
    return "open"


@pytest.mark.parametrize("seed", range(40))
def test_every_standing_matches_playing_out_every_way_the_season_can_go(seed: int) -> None:
    rng = random.Random(seed)
    ids = [f"t{i}" for i in range(rng.choice([4, 6]))]
    draws = seed % 3 == 0
    fixtures: list[Fixture] = []
    for week in range(rng.choice([1, 2, 3])):
        order = ids[:]
        rng.shuffle(order)
        fixtures += [Fixture(week + 2, order[i], order[i + 1]) for i in range(0, len(order), 2)]
    teams = [_team(t, rng.randint(0, 6), 0, rng.randint(0, 1) if draws else 0) for t in ids]
    race = _race(teams, fixtures, spots=rng.randint(1, len(ids) - 1), draws=draws)
    values = {t.team_id: 2 * t.wins + t.ties for t in teams}
    pairs = [(f.home, f.away) for f in fixtures]

    for team, places in itertools.product(ids, {1, 2, race.spots}):
        assert standing(values, left_to_play(race, fixtures), team, places) == _by_hand(
            values, pairs, team, places, draws
        )


def test_the_fewest_conditions_drop_a_result_that_does_not_matter() -> None:
    assert minimal_terms({0b01, 0b11}, set(), 2) == [(0b01, 0b01)]
    assert minimal_terms({0b00, 0b01, 0b10, 0b11}, set(), 2) == [(0, 0)]
    assert minimal_terms(set(), set(), 3) == []


# ── the engine ──────────────────────────────────────────────────────────────


class _Races:
    """A `RaceProvider` and `SeasonProvider` over one race, which a test may make fail or end."""

    def __init__(self, race: Race | None, error: Exception | None = None) -> None:
        self.found = race
        self.error = error

    def race(self, league_id: str) -> Race | None:
        return self.found

    def season_input(self, league_id: str) -> SeasonInput | None:
        if self.error is not None:
            raise self.error
        if self.found is None:
            return None
        return SeasonInput(
            teams=self.found.teams,
            fixtures=self.found.fixtures,
            scoring=tuple(
                TeamWeek(t.team_id, f.week, 100.0, 20.0) for t in self.found.teams for f in self.found.fixtures
            ),
            spots=self.found.spots,
            mine=self.found.mine,
            week=self.found.week,
        )


def _rivals_race() -> Race:
    teams = [
        _team("z", 10, 2),
        _team("m", 7, 5),
        _team("x", 7, 5),
        _team("y", 6, 6),
        _team("w", 5, 7),
        _team("v", 1, 11),
    ]
    fixtures = [Fixture(14, "m", "v"), Fixture(14, "x", "y"), Fixture(14, "z", "w")]
    return _race(teams, fixtures, spots=3, mine="m")


def test_the_engine_reads_each_teams_chance_and_your_split_off_the_season_simulated() -> None:
    provider = _Races(_rivals_race())

    race = RaceEngine(provider, season=SeasonEngine(provider)).race("L1")

    assert race is not None
    assert all(team.playoffs is not None for team in race.teams)
    assert race.with_win is not None and race.with_loss is not None
    m = _team_in(race, "m")
    assert all(s.chance is not None for s in m.scenarios)


def test_a_simulation_that_fails_leaves_the_race_without_chances() -> None:
    provider = _Races(_rivals_race(), error=PlatformError("down"))

    race = RaceEngine(provider, season=SeasonEngine(provider)).race("L1")

    assert race is not None and all(team.playoffs is None for team in race.teams)


def test_a_season_over_has_no_race() -> None:
    provider = _Races(None)

    assert RaceEngine(provider).race("L1") is None
    assert RaceEngine(provider).yours("L1") == ""


def test_your_line_is_said_only_while_this_week_can_settle_it() -> None:
    live = RaceEngine(_Races(_rivals_race())).yours("L1")
    settled = RaceEngine(_Races(_race([_team("a", 9, 0), _team("b", 0, 9)], [Fixture(10, "a", "b")], spots=1))).yours(
        "L1"
    )

    assert live.startswith("You clinch")
    assert settled == ""


def test_a_tally_of_nothing_gives_no_chance() -> None:
    race = playoff_race(_rivals_race(), tally=Counter())

    assert all(s.chance is None for team in race.teams for s in team.scenarios)
