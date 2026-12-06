"""Tests for a projection source's record on one player: `competitions/accuracy.py`."""

import pytest

from thefrontoffice.adapters.outbound.competitions.accuracy import RECENT_GAMES, records, track_record


def test_a_record_reads_his_last_games_alone() -> None:
    """Twenty-point misses long ago say nothing of how the source reads him now."""
    old = [(30.0, 10.0)] * 4
    recent = [(12.0, 10.0), (8.0, 10.0)] * (RECENT_GAMES // 2)

    record = track_record("Sleeper", old + recent)

    assert record is not None
    assert (record.games, record.miss, record.lean) == (RECENT_GAMES, pytest.approx(2.0), pytest.approx(0.0))


def test_a_source_running_low_on_him_leans_over() -> None:
    record = track_record("Sleeper", [(12.0, 10.0), (15.0, 10.0)])

    assert record is not None
    assert record.lean == pytest.approx(0.35)


def test_a_game_it_projected_nothing_for_counts_for_nothing() -> None:
    assert track_record("Sleeper", [(9.0, 0.0)]) is None
    record = track_record("Sleeper", [(9.0, 0.0), (10.0, 8.0)])
    assert record is not None and record.games == 1


def test_a_drawer_lists_a_record_once_a_game_was_projected_and_none_before() -> None:
    assert [r.games for r in records("Sleeper", [(10.0, 8.0)])] == [1]
    assert records("Sleeper", []) == []
