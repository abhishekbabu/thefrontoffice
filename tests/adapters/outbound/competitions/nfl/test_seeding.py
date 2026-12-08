"""Tests for whether a club's seed is settled before a week, and its rest risk: `nfl/seeding.py`."""

from dataclasses import replace

from support.nfl_backups import OPEN, SETTLED, playoff_week

from thefrontoffice.adapters.outbound.competitions.nfl.seeding import REST_IF_SETTLED, rest, settling
from thefrontoffice.adapters.outbound.platforms.espn.types import Standing


def test_a_club_four_games_up_with_four_to_play_has_all_but_settled_its_seed_before_week_17() -> None:
    found = settling(playoff_week(standings=SETTLED), "SF", 17)

    assert found is not None and found.settled > 0.9
    assert found.chaser is not None and found.chaser.club == "CHI"


def test_a_club_one_game_up_has_settled_nothing() -> None:
    found = settling(playoff_week(standings=OPEN), "SF", 17)

    assert found is not None and found.settled < 0.2


def test_the_earlier_the_week_the_less_settled_the_seed() -> None:
    state = playoff_week(standings=SETTLED)
    chances = [found.settled for week in (15, 16, 17) if (found := settling(state, "SF", week))]

    assert chances == sorted(chances) and chances[0] < chances[-1]


def test_a_tie_with_no_games_left_to_break_it_is_not_settled() -> None:
    """The tiebreakers are not read: level is not ahead."""
    level = {
        "SF": Standing(club="SF", conference="NFC", wins=13, losses=4, seed=1),
        "CHI": Standing(club="CHI", conference="NFC", wins=13, losses=4, seed=2),
    }
    state = replace(playoff_week(standings=level), fixtures={})

    found = settling(state, "SF", 18)

    assert found is not None and found.settled == 0.0


def test_a_club_that_has_clinched_the_first_seed_is_settled() -> None:
    clinched = {**OPEN, "SF": replace(OPEN["SF"], clincher="*")}

    found = settling(playoff_week(standings=clinched), "SF", 16)

    assert found is not None and found.settled == 1.0


def test_a_club_that_could_still_catch_the_one_above_has_not_settled_its_seed() -> None:
    """CHI, far ahead of the third seed, is a game behind SF with four to play."""
    three = {**OPEN, "DET": Standing(club="DET", conference="NFC", wins=6, losses=7, seed=3)}

    found = settling(playoff_week(standings=three), "CHI", 17)

    assert found is not None and found.settled < 0.2


def test_a_club_outside_the_playoff_seeds_has_no_seed_to_settle() -> None:
    out = {"SF": replace(SETTLED["SF"], seed=9)}

    assert settling(playoff_week(standings=out), "SF", 17) is None
    assert rest(playoff_week(standings=out), "SF", 17) == 0.0


def test_a_settled_club_rests_its_starters_more_the_later_the_week_and_never_before_week_16() -> None:
    state = playoff_week(standings=SETTLED)

    assert rest(state, "SF", 15) == 0.0
    assert 0 < rest(state, "SF", 16) < rest(state, "SF", 17) <= REST_IF_SETTLED[17]


def test_the_seed_is_described_by_the_record_and_how_settled_it_is() -> None:
    settled = settling(playoff_week(standings=SETTLED), "SF", 17)
    open_ = settling(playoff_week(standings=OPEN), "SF", 17)
    last = settling(playoff_week(standings={"SF": SETTLED["SF"]}), "SF", 17)

    assert settled is not None and "12-1" in settled.describe()
    assert open_ is not None and "CHI" in open_.describe()
    assert last is not None and last.chaser is None and "12-1" in last.describe()
