"""Tests for a category league's build, profile and fit: `domain/models/builds.py`."""

import pytest

from thefrontoffice.domain.models import (
    FITS_SHOWN,
    MAX_PUNTED,
    Build,
    ScheduleRow,
    TeamNeeds,
    category_profile,
    fits,
)

NINE = {
    "FG%": 0.15,
    "FT%": 0.55,
    "3PTM": 0.6,
    "PTS": 0.6,
    "REB": 0.55,
    "AST": 0.25,
    "ST": 0.45,
    "BLK": 0.65,
    "TO": 0.5,
}
"""A team losing FG% and AST most weeks, ST a little under even, and the rest a little over."""


# ── the fit ─────────────────────────────────────────────────────────────


def test_the_best_fit_punts_the_categories_you_already_lose() -> None:
    best, *_ = fits(NINE)

    assert best.punted == ["FG%", "AST"]
    assert best.kept == 7
    assert best.wins == pytest.approx(sum(NINE.values()) - 0.15 - 0.25)
    assert best.rate == pytest.approx(best.wins / 7)


def test_a_fit_ranks_by_the_share_of_kept_categories_won() -> None:
    ranked = fits(NINE)

    assert len(ranked) == FITS_SHOWN
    assert [fit.rate for fit in ranked] == sorted((fit.rate for fit in ranked), reverse=True)
    assert all(len(fit.punted) <= MAX_PUNTED for fit in ranked)


def test_a_category_taken_half_the_time_or_more_is_never_punted() -> None:
    punted = {name for fit in fits(NINE) for name in fit.punted}

    assert punted <= {"FG%", "AST", "ST"}


def test_a_team_winning_everything_fits_no_punt() -> None:
    (only,) = fits(dict.fromkeys(NINE, 0.7))

    assert (only.punted, only.kept) == ([], 9)
    assert only.wins == pytest.approx(6.3)


def test_a_tie_in_fit_goes_to_the_build_giving_up_less() -> None:
    # Punting a category won exactly at your rate elsewhere changes no share.
    best, *_ = fits({"A": 0.4, "B": 0.4})

    assert best.punted == []


def test_a_league_with_no_categories_has_no_fit() -> None:
    assert fits({}) == []


# ── the build ───────────────────────────────────────────────────────────


def test_a_build_weighs_a_punted_category_at_nought() -> None:
    build = Build(punted=["AST"])

    assert (build.weight("AST"), build.weight("PTS")) == (0.0, 1.0)


def test_a_build_keeps_only_the_categories_the_league_scores_in_its_order() -> None:
    assert Build(punted=["AST", "DD", "FG%"]).within(list(NINE)) == Build(punted=["FG%", "AST"])


def test_a_build_drops_its_punted_categories_from_your_needs() -> None:
    needs = TeamNeeds(team_id="t.1", team="Mine", format="categories", weak=["AST", "ST", "FG%"])

    assert Build(punted=["FG%", "AST"]).needs(needs).weak == ["ST"]


def test_a_build_leaves_a_points_leagues_needs_alone() -> None:
    needs = TeamNeeds(team_id="t.1", team="Mine", format="points", weak=["RB", "WR"])

    assert Build(punted=["RB"]).needs(needs) == needs


# ── the profile ─────────────────────────────────────────────────────────


def test_the_profile_counts_each_category_won_lost_and_level_over_the_settled_weeks() -> None:
    profile = category_profile(
        [
            ScheduleRow(label="Week 1", week=1, categories={"FG%": "lost", "AST": "won"}),
            ScheduleRow(label="Week 2", week=2, categories={"FG%": "lost", "AST": "drawn"}),
            ScheduleRow(label="Week 3", week=3, is_current=True),
        ]
    )

    assert [week.week for week in profile.weeks] == [1, 2]
    assert [(t.name, t.won, t.lost, t.tied) for t in profile.totals] == [("FG%", 0, 2, 0), ("AST", 1, 0, 1)]
    assert profile.chances() == {"FG%": 0.0, "AST": 0.75}


def test_a_points_season_has_an_empty_profile() -> None:
    profile = category_profile([ScheduleRow(label="Week 1", week=1, result="101-99", outcome="won")])

    assert (profile.weeks, profile.totals, profile.chances()) == ([], [], {})
