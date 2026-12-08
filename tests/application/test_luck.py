from dataclasses import replace
from datetime import date

import pytest

from thefrontoffice.application.luck import (
    LuckEngine,
    all_play,
    benched,
    efficiency,
    fortune,
    result,
    season_luck,
)
from thefrontoffice.domain.models import (
    BenchedStart,
    LineupPeriod,
    MissedGames,
    PlayedWeek,
    ScoredCategory,
    SeasonResults,
    TeamScore,
    WinLoss,
)

PTS = ScoredCategory(name="PTS", made="12")
REB = ScoredCategory(name="REB", made="15")
TO = ScoredCategory(name="TO", made="19", fewer_wins=True)
CATEGORIES = (PTS, REB, TO)
NAMES = {"a": "Alpha", "b": "Bravo", "c": "Charlie", "d": "Delta"}


def points_week(week: int, a: float, b: float, c: float, d: float) -> PlayedWeek:
    """A points week of a against b and c against d."""
    return PlayedWeek(
        week=week,
        scores=(
            TeamScore(team_id="a", opponent="b", points=a),
            TeamScore(team_id="b", opponent="a", points=b),
            TeamScore(team_id="c", opponent="d", points=c),
            TeamScore(team_id="d", opponent="c", points=d),
        ),
    )


def cats(pts: float, reb: float, to: float) -> dict[str, float]:
    return {"PTS": pts, "REB": reb, "TO": to}


class _Provider:
    def __init__(self, results: SeasonResults) -> None:
        self.results = results
        self.asked: list[str] = []

    def season_results(self, league_id: str) -> SeasonResults:
        self.asked.append(league_id)
        return self.results


# ── one week against one team ──────────────────────────────────────────


def test_a_points_week_is_won_on_the_higher_score() -> None:
    assert result(TeamScore("a", points=101), TeamScore("b", points=99), ()) == "win"
    assert result(TeamScore("a", points=90), TeamScore("b", points=99), ()) == "loss"
    assert result(TeamScore("a", points=99), TeamScore("b", points=99), ()) == "tie"


def test_a_category_week_is_won_on_categories_won_with_turnovers_won_by_fewer() -> None:
    # a wins PTS, loses REB, and wins TO by committing fewer: 2-1.
    mine, theirs = TeamScore("a", categories=cats(500, 200, 60)), TeamScore("b", categories=cats(480, 220, 70))

    assert result(mine, theirs, CATEGORIES) == "win"
    assert result(theirs, mine, CATEGORIES) == "loss"


def test_a_category_level_counts_for_neither_side() -> None:
    mine, theirs = TeamScore("a", categories=cats(500, 200, 60)), TeamScore("b", categories=cats(500, 220, 60))

    assert result(mine, theirs, CATEGORIES) == "loss"


def test_nothing_to_compare_is_no_result() -> None:
    assert result(TeamScore("a"), TeamScore("b", points=3), ()) is None
    assert result(TeamScore("a", categories={"PTS": 1}), TeamScore("b", categories={"REB": 2}), CATEGORIES) is None


# ── all-play ───────────────────────────────────────────────────────────


def test_all_play_plays_every_other_team_on_points() -> None:
    week = points_week(1, a=120, b=100, c=110, d=100)

    found = all_play(week, ())

    assert found["a"] == WinLoss(wins=3)
    assert found["c"] == WinLoss(wins=2, losses=1)
    assert found["b"] == WinLoss(losses=2, ties=1)
    assert found["d"] == WinLoss(losses=2, ties=1)


def test_all_play_plays_every_other_team_on_categories() -> None:
    week = PlayedWeek(
        week=1,
        scores=(
            TeamScore("a", "b", categories=cats(500, 250, 50)),  # best at everything
            TeamScore("b", "a", categories=cats(400, 200, 60)),
            TeamScore("c", "d", categories=cats(300, 150, 70)),
        ),
    )

    found = all_play(week, CATEGORIES)

    assert found == {"a": WinLoss(wins=2), "b": WinLoss(wins=1, losses=1), "c": WinLoss(losses=2)}


# ── luck ───────────────────────────────────────────────────────────────


def test_a_team_losing_to_the_one_team_that_beats_it_is_unlucky() -> None:
    # Alpha is second best every week but plays the best team twice: 0-2 at a 4-2 all-play.
    weeks = (points_week(1, a=110, b=120, c=90, d=80), points_week(2, a=110, b=120, c=90, d=80))

    luck = season_luck(SeasonResults(mine="a", names=NAMES, weeks=weeks))
    alpha = next(t for t in luck.teams if t.team_id == "a")

    assert alpha.mine
    assert alpha.record == WinLoss(losses=2)
    assert alpha.all_play == WinLoss(wins=4, losses=2)
    assert alpha.expected_wins == pytest.approx(4 / 3, abs=0.01)
    assert alpha.luck == pytest.approx(-4 / 3, abs=0.01)
    assert luck.fortune == "unlucky"
    assert (luck.weeks, luck.through) == (2, 2)


def test_teams_list_luckiest_first() -> None:
    weeks = (points_week(1, a=110, b=120, c=90, d=80),)

    luck = season_luck(SeasonResults(mine="a", names=NAMES, weeks=weeks))

    assert [t.team_id for t in luck.teams][0] == "c"  # third best, and won
    assert [t.luck for t in luck.teams] == sorted((t.luck or 0.0 for t in luck.teams), reverse=True)


def test_a_category_season_reads_luck_from_categories() -> None:
    week = PlayedWeek(
        week=3,
        scores=(
            TeamScore("a", "b", categories=cats(400, 200, 60)),
            TeamScore("b", "a", categories=cats(500, 250, 50)),
            TeamScore("c", "d", categories=cats(300, 150, 70)),
            TeamScore("d", "c", categories=cats(200, 100, 80)),
        ),
    )

    luck = season_luck(SeasonResults(mine="c", names=NAMES, weeks=(week,), categories=CATEGORIES))
    charlie = next(t for t in luck.teams if t.mine)

    assert charlie.record == WinLoss(wins=1)
    assert charlie.all_play == WinLoss(wins=1, losses=2)
    assert charlie.luck == pytest.approx(2 / 3, abs=0.01)
    assert luck.fortune == "lucky"


def test_a_league_without_head_to_heads_has_all_play_and_no_luck() -> None:
    week = PlayedWeek(week=1, scores=(TeamScore("a", points=60), TeamScore("b", points=50)))

    luck = season_luck(SeasonResults(mine="a", names={"a": "Alpha", "b": "Bravo"}, weeks=(week,)))

    assert luck.fortune is None
    assert luck.teams[0].all_play == WinLoss(wins=1)
    assert luck.teams[0].record is None and luck.teams[0].luck is None


def test_a_team_with_no_week_played_is_listed_at_nothing() -> None:
    luck = season_luck(SeasonResults(mine="a", names={"a": "Alpha"}, weeks=()))

    assert luck.teams[0].all_play == WinLoss()
    assert luck.through is None and luck.lineup is None


@pytest.mark.parametrize(
    ("wins_over", "expected"), [(0.5, "lucky"), (0.49, "even"), (-0.49, "even"), (-0.5, "unlucky")]
)
def test_fortune_turns_at_half_a_win(wins_over: float, expected: str) -> None:
    assert fortune(wins_over) == expected


# ── lineups ────────────────────────────────────────────────────────────


def test_efficiency_is_what_your_lineups_got_over_the_best_ones() -> None:
    periods = [LineupPeriod(week=1, scored=9, best=10), LineupPeriod(week=1, scored=10, best=10)]

    found = efficiency(periods, "starts")

    assert (found.scored, found.best, found.share) == (19, 20, 0.95)


def test_efficiency_of_nothing_has_no_share() -> None:
    assert efficiency([], "pts").share is None


def test_the_bench_is_summed_by_week_and_player_the_most_first() -> None:
    def row(week: int, pid: str, lost: float, day: int) -> BenchedStart:
        return BenchedStart(week=week, player_id=pid, player=pid.upper(), lost=lost, day=date(2026, 11, day))

    periods = [
        LineupPeriod(week=5, scored=8, best=9, benched=(row(5, "x", 1, 3),)),
        LineupPeriod(week=5, scored=8, best=9, benched=(row(5, "x", 1, 4),)),
        LineupPeriod(week=3, scored=8, best=9.5, benched=(row(3, "y", 1.5, 1),)),
    ]

    rows = benched(periods)

    assert [(r.week, r.player_id, r.lost, r.times, r.day) for r in rows] == [
        (5, "x", 2, 2, None),
        (3, "y", 1.5, 1, date(2026, 11, 1)),
    ]


def test_a_season_carries_its_lineups_in_their_unit() -> None:
    lineups = (
        LineupPeriod(week=1, scored=90, best=100, benched=(BenchedStart(week=1, player_id="x", player="X", lost=10),)),
    )

    luck = season_luck(SeasonResults(mine="a", names=NAMES, weeks=(), lineups=lineups, unit="pts"))

    assert luck.lineup is not None and luck.lineup.unit == "pts" and luck.lineup.share == 0.9
    assert [r.player_id for r in luck.benched] == ["x"]


def test_the_engine_reads_the_provider_for_the_league_asked() -> None:
    provider = _Provider(SeasonResults(mine="a", names=NAMES, weeks=(points_week(1, 1, 2, 3, 4),)))

    luck = LuckEngine(provider).luck("L1")

    assert provider.asked == ["L1"]
    assert luck.weeks == 1


# ── the median game ────────────────────────────────────────────────────


def test_a_league_playing_its_median_counts_a_second_result_each_week() -> None:
    # Alpha loses to the best team but scores in the top half: 1-1 rather than 0-1.
    weeks = (points_week(1, a=110, b=120, c=90, d=80),)

    luck = season_luck(SeasonResults(mine="a", names=NAMES, weeks=weeks, median=True))
    alpha = next(t for t in luck.teams if t.mine)

    assert alpha.record == WinLoss(wins=1, losses=1)
    assert alpha.expected_wins == pytest.approx(4 / 3, abs=0.01)
    assert alpha.luck == pytest.approx(1 - 4 / 3, abs=0.01)


def test_without_the_median_a_week_is_one_result() -> None:
    weeks = (points_week(1, a=110, b=120, c=90, d=80),)

    alpha = next(t for t in season_luck(SeasonResults(mine="a", names=NAMES, weeks=weeks)).teams if t.mine)

    assert alpha.record == WinLoss(losses=1)


# ── what the lineups cost ──────────────────────────────────────────────


def test_a_points_week_the_best_lineups_would_have_won_is_a_cost() -> None:
    weeks = (points_week(1, a=95, b=100, c=1, d=2), points_week(2, a=120, b=100, c=1, d=2))
    lineups = (LineupPeriod(week=1, scored=95, best=110), LineupPeriod(week=2, scored=120, best=121))

    luck = season_luck(SeasonResults(mine="a", names=NAMES, weeks=weeks, lineups=lineups))

    assert [(c.week, c.was, c.could, c.categories) for c in luck.costs] == [(1, "loss", "win", [])]
    assert luck.lineup is not None and luck.lineup.categories is None


def test_a_cost_from_an_inferred_lineup_says_so() -> None:
    weeks = (points_week(1, a=95, b=100, c=1, d=2), points_week(2, a=95, b=100, c=1, d=2))
    lineups = (
        LineupPeriod(week=1, scored=95, best=110, inferred=True),
        LineupPeriod(week=2, scored=95, best=110),
    )

    luck = season_luck(SeasonResults(mine="a", names=NAMES, weeks=weeks, lineups=lineups))

    assert [(c.week, c.inferred) for c in luck.costs] == [(1, True), (2, False)]


def test_a_category_week_counts_the_categories_the_best_lineups_would_have_won() -> None:
    mine = TeamScore("a", "b", categories=cats(400, 200, 50))
    theirs = TeamScore("b", "a", categories=cats(450, 210, 60))
    # The best lineups add points and rebounds, and turnovers with them.
    best = TeamScore("a", "b", categories=cats(460, 220, 65))
    week = PlayedWeek(week=4, scores=(mine, theirs), best=best)
    lineups = (LineupPeriod(week=4, scored=30, best=33),)

    luck = season_luck(
        SeasonResults(mine="a", names=NAMES, weeks=(week,), categories=CATEGORIES, lineups=lineups, unit="starts")
    )

    (cost,) = luck.costs
    assert (cost.was, cost.could, sorted(cost.categories)) == ("loss", "win", ["PTS", "REB"])
    assert luck.lineup is not None and luck.lineup.categories == 1  # won 2 of 3, not 1: one turnover lost


def test_a_category_week_never_rescored_has_no_category_count() -> None:
    week = PlayedWeek(
        week=4, scores=(TeamScore("a", "b", categories=cats(1, 1, 1)), TeamScore("b", "a", categories=cats(2, 2, 2)))
    )

    luck = season_luck(
        SeasonResults(mine="a", names=NAMES, weeks=(week,), categories=CATEGORIES, lineups=(), unit="starts")
    )

    assert luck.costs == [] and luck.lineup is not None and luck.lineup.categories is None


def test_an_armband_row_is_kept_apart_from_the_same_players_bench_row() -> None:
    rows = (
        BenchedStart(week=2, player_id="x", player="X", lost=4),
        BenchedStart(week=2, player_id="x", player="X", lost=6, armband=True),
    )

    found = benched([LineupPeriod(week=2, scored=1, best=11, benched=rows)])

    assert [(r.armband, r.lost) for r in found] == [(True, 6), (False, 4)]


# ── what injuries cost ─────────────────────────────────────────────────


def _missed(week: int, player: str, missed: int, started: int, lost: float = 0.0) -> MissedGames:
    return MissedGames(week=week, player_id=player.lower(), player=player, missed=missed, started=started, lost=lost)


def test_a_points_season_counts_what_a_healthy_roster_adds_a_week_and_the_weeks_it_turns() -> None:
    lost = replace(points_week(1, 90, 100, 1, 2), healthy=TeamScore("a", opponent="b", points=110))
    kept = replace(points_week(2, 120, 100, 1, 2), healthy=TeamScore("a", opponent="b", points=130))
    found = season_luck(
        SeasonResults(
            mine="a",
            names=NAMES,
            weeks=(lost, kept),
            missed=(
                _missed(1, "Jackson", 3, 3, 12.5),
                _missed(2, "Jackson", 2, 1, 4),
                _missed(2, "Holmgren", 4, 4, 20),
            ),
        )
    ).injuries

    assert found is not None
    assert (found.unit, found.weeks, found.lost) == ("pts", 2, 15)
    assert [(c.week, c.was, c.could) for c in found.flipped] == [(1, "loss", "win")]
    # Summed over his weeks; level on starts, the one out more games first.
    assert [(a.player, a.missed, a.started, a.lost) for a in found.absences] == [
        ("Jackson", 5, 4, 16.5),
        ("Holmgren", 4, 4, 20),
    ]


def test_a_category_season_counts_the_categories_a_healthy_roster_wins_a_week() -> None:
    def week(n: int, healthy: dict[str, float]) -> PlayedWeek:
        return PlayedWeek(
            week=n,
            scores=(
                TeamScore("a", opponent="b", categories=cats(480, 200, 60)),
                TeamScore("b", opponent="a", categories=cats(500, 220, 50)),
            ),
            healthy=TeamScore("a", opponent="b", categories=healthy),
        )

    # Week 1 turns PTS and REB for one more TO, which it loses still: 0-3 to 2-1. Week 2 turns nothing.
    weeks = (week(1, cats(510, 230, 62)), week(2, cats(480, 200, 60)))
    found = season_luck(
        SeasonResults(mine="a", names=NAMES, weeks=weeks, categories=CATEGORIES, missed=(_missed(1, "Jackson", 3, 2),))
    ).injuries

    assert found is not None
    assert (found.unit, found.weeks, found.lost) == ("cats", 2, 1)
    assert [(c.week, c.was, c.could, c.categories) for c in found.flipped] == [(1, "loss", "win", ["PTS", "REB"])]
    assert [(a.player, a.lost) for a in found.absences] == [("Jackson", None)]


def test_a_week_a_healthy_roster_would_have_lost_is_no_flip() -> None:
    worse = replace(points_week(1, 100, 90, 1, 2), healthy=TeamScore("a", opponent="b", points=80))

    found = season_luck(SeasonResults(mine="a", names=NAMES, weeks=(worse,), missed=())).injuries

    assert found is not None and found.flipped == [] and found.absences == []


def test_injuries_are_unread_where_the_provider_cannot_say_who_was_out() -> None:
    assert season_luck(SeasonResults(mine="a", names=NAMES, weeks=(points_week(1, 1, 2, 3, 4),))).injuries is None


def test_injuries_count_nothing_where_you_played_nobody() -> None:
    alone = PlayedWeek(week=1, scores=(TeamScore("a", points=90),), healthy=TeamScore("a", points=100))

    assert season_luck(SeasonResults(mine="a", names=NAMES, weeks=(alone,), missed=())).injuries is None
