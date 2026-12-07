"""Tests for keeping each week's forecast on disk: `storage/forecasts.py`."""

from datetime import UTC, datetime
from pathlib import Path

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.storage.forecasts import DiskForecastStore, DiskReplayStore
from thefrontoffice.domain.models import KeptForecast, ReplayedWeek

SCOPE = "forecasts:nba-yahoo:L1"

WEEK = KeptForecast(
    week=7,
    win=0.62,
    categories={"BLK": 0.35},
    at=datetime(2026, 11, 30, 18, tzinfo=UTC),
    result=1.0,
    category_results={"BLK": 0.0},
)


def test_forecasts_survive_the_round_trip_through_the_file(tmp_path: Path) -> None:
    DiskForecastStore(DiskCache(tmp_path)).save(SCOPE, [WEEK])

    assert DiskForecastStore(DiskCache(tmp_path)).forecasts(SCOPE) == [WEEK]


def test_a_league_with_no_forecast_kept_has_none(tmp_path: Path) -> None:
    assert DiskForecastStore(DiskCache(tmp_path)).forecasts(SCOPE) == []


def test_what_no_longer_reads_as_forecasts_is_none(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path)
    cache.set(SCOPE, [{"week": 7}])

    assert DiskForecastStore(cache).forecasts(SCOPE) == []


def test_replayed_weeks_survive_the_round_trip_and_a_league_with_none_has_none(tmp_path: Path) -> None:
    weeks = [ReplayedWeek(week=2, calls=[(0.6, 1.0), (0.4, 0.5)])]
    DiskReplayStore(DiskCache(tmp_path)).save("replays:nfl-sleeper:L1", weeks)

    assert DiskReplayStore(DiskCache(tmp_path)).weeks("replays:nfl-sleeper:L1") == weeks
    assert DiskReplayStore(DiskCache(tmp_path)).weeks("replays:nfl-sleeper:L2") == []


def test_every_scope_anything_was_saved_under_is_listed_once(tmp_path: Path) -> None:
    store = DiskForecastStore(DiskCache(tmp_path))

    store.save("forecasts:nba-yahoo:L1", [WEEK])
    store.save("forecasts:nba-yahoo:L1", [WEEK])
    store.save("forecasts:nfl-sleeper:L2", [WEEK])

    assert DiskForecastStore(DiskCache(tmp_path)).scopes() == ["forecasts:nba-yahoo:L1", "forecasts:nfl-sleeper:L2"]
