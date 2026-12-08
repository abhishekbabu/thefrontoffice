"""Tests for who on your bench covers a starter who may not play this week: `nfl/insurance.py`."""

from dataclasses import replace

import pytest
from support.nfl import SLEEPER_USER_ID, proj, week_of

from thefrontoffice.adapters.outbound.competitions.nfl.insurance import covering
from thefrontoffice.adapters.outbound.competitions.nfl.week import Week
from thefrontoffice.adapters.outbound.platforms.sleeper.types import (
    PlayerMeta,
    SleeperLeague,
    SleeperRoster,
    WeeklyProjection,
)

LEAGUE = SleeperLeague(
    league_id="L1",
    name="Small",
    season="2026",
    total_rosters=2,
    scoring_format="pts_ppr",
    roster_positions=["RB", "WR", "BN", "BN", "BN"],
)
THURSDAY, SUNDAY, MONDAY = "2026-12-10", "2026-12-13", "2026-12-14"
DAYS = {"DET": SUNDAY, "NYJ": SUNDAY, "SF": SUNDAY, "MIA": THURSDAY, "KC": MONDAY, "GB": SUNDAY}

STARTER = proj("gibbs", "Jahmyr Gibbs", "RB", 26.8, team="DET", opp="TEN")
RECEIVER = proj("golden", "Matthew Golden", "WR", 15.6, team="GB", opp="BUF")
HALL = proj("hall", "Breece Hall", "RB", 11.4, team="NYJ", opp="DEN")
BLACK = proj("black", "Kaelon Black", "RB", 4.1, team="SF", opp="LAR")


def _week(*bench: WeeklyProjection, starter: WeeklyProjection = STARTER, days: dict[str, str] = DAYS) -> Week:
    fielded = [starter, RECEIVER, *bench]
    roster = SleeperRoster(
        roster_id=1,
        owner_id=SLEEPER_USER_ID,
        player_ids=[p.player_id for p in fielded],
        starter_ids=[starter.player_id, RECEIVER.player_id],
    )
    meta = {
        p.player_id: PlayerMeta(player_id=p.player_id, name=p.name, position=p.position, team=p.team) for p in fielded
    }
    return replace(week_of(LEAGUE, roster, fielded, meta), game_days=days)


def _covered(state: Week) -> dict[str, str]:
    return {pid: starter.player_id for pid, starter in covering(state).items()}


@pytest.mark.parametrize("status", ["Questionable", "Doubtful", "Q"])
def test_the_bench_player_worth_most_in_a_starters_slot_covers_him_while_he_is_in_doubt(status: str) -> None:
    state = _week(HALL, BLACK, starter=replace(STARTER, injury_status=status))

    assert _covered(state) == {"hall": "gibbs"}


def test_a_starter_cleared_to_play_needs_no_cover() -> None:
    assert _covered(_week(HALL, BLACK)) == {}


def test_a_bench_player_whose_game_comes_first_locks_before_the_starter_is_known_and_covers_nobody() -> None:
    """Hall on Thursday is set before Sunday's inactives: Black, also Sunday, is the cover."""
    state = _week(replace(HALL, team="MIA", opponent="BUF"), BLACK, starter=replace(STARTER, injury_status="Q"))

    assert _covered(state) == {"black": "gibbs"}


def test_a_bench_player_whose_game_comes_later_covers_the_starter() -> None:
    state = _week(replace(HALL, team="KC", opponent="LV"), BLACK, starter=replace(STARTER, injury_status="Q"))

    assert _covered(state) == {"hall": "gibbs"}


def test_a_bench_player_who_cannot_fill_the_starters_slot_covers_nobody() -> None:
    receiver = proj("wr2", "Bench Receiver", "WR", 20.0, team="NYJ", opp="DEN")

    assert _covered(_week(receiver, starter=replace(STARTER, injury_status="Q"))) == {}


def test_a_starter_whose_game_day_is_unknown_is_covered_by_nobody() -> None:
    state = _week(HALL, starter=replace(STARTER, injury_status="Q"), days={})

    assert _covered(state) == {}


def test_a_starters_handcuff_covers_him_as_well() -> None:
    """The back behind him on his own club's chart inherits his work in the same game."""
    cuff = proj("cuff", "Detroit Backup", "RB", 3.0, team="DET", opp="TEN")
    state = _week(HALL, cuff, starter=replace(STARTER, injury_status="Q"))
    chart = {
        "gibbs": PlayerMeta(player_id="gibbs", name=STARTER.name, position="RB", team="DET", depth_chart_order=1),
        "cuff": PlayerMeta(player_id="cuff", name=cuff.name, position="RB", team="DET", depth_chart_order=2),
    }
    state = replace(state, players={**state.players, **chart})

    assert _covered(state) == {"hall": "gibbs", "cuff": "gibbs"}
