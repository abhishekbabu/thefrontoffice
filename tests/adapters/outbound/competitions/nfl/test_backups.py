"""Tests for what a back behind his club's first back adds in the fantasy playoffs: `nfl/backups.py`."""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from support.nfl import proj
from support.nfl_backups import BLACK, MCCAFFREY, OPEN, SETTLED, STARTER, playoff_week

from thefrontoffice.adapters.outbound.competitions.injuries import PlayerInjuries
from thefrontoffice.adapters.outbound.competitions.nfl.backups import (
    BACKUP_DISCOUNT,
    IN_DOUBT_MISSES,
    INJURY_RATE,
    backup,
)
from thefrontoffice.adapters.outbound.competitions.nfl.worth import playoff_worth
from thefrontoffice.adapters.outbound.platforms.espn.types import InjuryReport


def test_a_backup_is_worth_his_own_role_plus_the_weeks_his_starter_may_miss() -> None:
    state = playoff_week()

    found = backup(state, BLACK)

    assert found is not None and found.starter.player_id == MCCAFFREY.player_id
    assert found.worth > playoff_worth(state, BLACK)


def test_as_the_lead_back_he_scores_what_he_did_in_the_games_he_had_the_work() -> None:
    found = backup(playoff_week(), BLACK)

    assert found is not None and found.lead == pytest.approx((10.9 + 14.6) / 2)


def test_a_backup_who_never_had_the_work_scores_a_discounted_share_of_the_starters() -> None:
    found = backup(playoff_week(appearances=()), BLACK)

    assert found is not None and found.lead == pytest.approx(19.4 * BACKUP_DISCOUNT)


def test_the_starters_club_settling_its_seed_makes_the_last_week_likelier_to_miss() -> None:
    settled = backup(playoff_week(standings=SETTLED), BLACK)
    open_ = backup(playoff_week(standings=OPEN), BLACK)
    assert settled is not None and open_ is not None

    rested = {m.week: m.rest for m in settled.misses}
    assert rested[15] == 0.0 and rested[17] > 0.2
    assert settled.worth > open_.worth
    assert "wk 17" in settled.note() and "12-1" in settled.note()


def test_an_older_workhorse_gets_hurt_more_often_than_a_young_back() -> None:
    old = backup(playoff_week(standings={}), BLACK)
    young = backup(playoff_week(standings={}, starter=replace(MCCAFFREY, age=24)), BLACK)
    assert old is not None and young is not None

    assert old.misses[0].chance > young.misses[0].chance > INJURY_RATE["RB"]
    assert "%" in old.note()


def test_a_starter_in_doubt_this_week_is_likelier_to_miss_it_than_the_weeks_after() -> None:
    found = backup(playoff_week(starter=replace(MCCAFFREY, injury_status="Doubtful")), BLACK)
    assert found is not None

    assert found.misses[0].chance > IN_DOUBT_MISSES["DOUBTFUL"] > found.misses[1].chance


def test_a_starter_ruled_out_with_a_return_date_misses_every_game_before_it() -> None:
    report = InjuryReport(
        name=MCCAFFREY.name,
        club="SF",
        status="Out",
        updated=datetime(2026, 12, 18, tzinfo=UTC),
        returns=date(2026, 12, 30),
    )
    state = replace(
        playoff_week(starter=replace(MCCAFFREY, injury_status="Out")),
        injuries=PlayerInjuries(by_player={MCCAFFREY.player_id: report}),
    )

    found = backup(state, BLACK)
    assert found is not None

    assert [m.chance for m in found.misses[:2]] == [1.0, 1.0]
    assert found.misses[2].chance < 1.0


def test_a_starter_on_injured_reserve_misses_every_week_left() -> None:
    found = backup(playoff_week(starter=replace(MCCAFFREY, injury_status="IR")), BLACK)

    assert found is not None and all(m.chance == 1.0 for m in found.misses)


def test_a_back_behind_nobody_is_no_backup() -> None:
    assert backup(playoff_week(), STARTER) is None


def test_a_backup_with_nothing_to_read_his_lead_role_from_is_no_backup() -> None:
    state = playoff_week(appearances=())
    state = replace(state, evidence=replace(state.evidence, roles={}))

    assert backup(state, BLACK) is None


def test_a_week_he_does_not_play_adds_nothing() -> None:
    """Not projected in the final: only the weeks he plays count, over the same three weeks."""
    state = playoff_week()
    played = backup(state, BLACK)
    idle = backup(replace(state, projected_weeks={BLACK.player_id: (16,)}), BLACK)
    assert played is not None and idle is not None

    assert idle.worth < played.worth


def test_a_bench_player_is_not_touched_by_backups_of_his_own() -> None:
    receiver = proj("wr9", "Spare Receiver", "WR", 3.0, team="KC", opp="LV")

    assert backup(playoff_week(receiver), receiver) is None
