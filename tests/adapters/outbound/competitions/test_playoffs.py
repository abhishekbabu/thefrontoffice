"""Tests for a player's run over the fantasy playoff periods, alike in every competition: `competitions/playoffs.py`."""

import pytest

from thefrontoffice.adapters.outbound.competitions.matchups import MATCHUP_SWING
from thefrontoffice.adapters.outbound.competitions.playoffs import PLAYOFFS_COLUMN, run, tone, with_runs
from thefrontoffice.domain.models import OPPONENT_COLUMN, PlayerCard, PlayoffPeriod

W15 = PlayoffPeriod(label="W15", games=1, detail="@ KC, easiest")
W16 = PlayoffPeriod(label="W16", games=0, detail="bye")


def test_a_run_weighs_each_game_by_its_softness_against_the_usual_games() -> None:
    found = run([W15, W15], [1 + MATCHUP_SWING, 1.0], 2.0, "easiest")

    assert found is not None
    assert (found.games, found.strength) == (2, pytest.approx(1 + MATCHUP_SWING / 2))


def test_a_bye_counts_nought() -> None:
    found = run([W15, W16], [1.0], 2.0, "W16 bye")

    assert found is not None and found.strength == pytest.approx(0.5)
    assert tone(found) == "warning"


def test_more_games_than_the_usual_run_is_a_stronger_one() -> None:
    found = run([PlayoffPeriod(label="W21", games=4)], [1.0] * 4, 3.0, "4 games")

    assert found is not None and tone(found) == "good"


def test_no_periods_left_is_no_run() -> None:
    assert run([], [], 0.0, "") is None


def test_the_column_follows_the_opponent_sorts_by_strength_and_names_each_period_on_hover() -> None:
    card = PlayerCard(player_id="1", columns={"Player": "A", OPPONENT_COLUMN: "KC", "Pts": "9"})
    found = run([W15, W16], [1.0], 2.0, "W16 bye")
    assert found is not None

    [shown, untouched] = with_runs([card, card.model_copy(update={"player_id": "2"})], {"1": found})

    assert list(shown.columns) == ["Player", OPPONENT_COLUMN, PLAYOFFS_COLUMN, "Pts"]
    assert shown.values[PLAYOFFS_COLUMN] == found.strength
    assert shown.notes[PLAYOFFS_COLUMN].split(" · ") == ["W15 @ KC, easiest", "W16 bye"]
    assert PLAYOFFS_COLUMN not in untouched.columns
