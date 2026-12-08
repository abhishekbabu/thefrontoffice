import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
import record_fpl_teams as recorder

from thefrontoffice.adapters.outbound.cache import DiskCache

REAL_ENTRY = 4_242_424
REAL_LEAGUE = 777_777
NOW = datetime(2026, 12, 8, 8, 0, tzinfo=UTC)
"""When the source cache was filled. The replay reads the fixture at the real clock, so it is written then."""


def _source(tmp_path: Path, rows: list[dict[str, object]]) -> DiskCache:
    """A cache holding what the app would have fetched for a real entry, its league and the gameweeks."""
    cache = DiskCache(tmp_path / "source")
    cache.set(
        f"entry_{REAL_ENTRY}",
        {
            "id": REAL_ENTRY,
            "name": "Real Team",
            "player_first_name": "Real",
            "player_last_name": "Person",
            "summary_overall_rank": 123_456,
            "leagues": {
                "classic": [{"id": 314, "name": "Overall", "league_type": "s", "entry_rank": 9}],
                "h2h": [{"id": REAL_LEAGUE, "name": "Real League", "league_type": "x", "entry_rank": 1}],
            },
        },
        now=NOW,
    )
    cache.set(f"standings_leagues-h2h_{REAL_LEAGUE}", {"standings": {"results": rows}}, now=NOW)
    events = [{"id": 14, "is_current": True, "deadline_time": "2026-12-05T11:00:00Z"}]
    cache.set("bootstrap", {"events": events, "elements": [{"id": 1}, {"id": 2}]}, now=NOW)
    return cache


ROWS: list[dict[str, object]] = [
    {"entry": 5_555_555, "entry_name": "Their Team", "player_name": "Their Name", "rank": 2, "total": 9},
    {"entry": REAL_ENTRY, "entry_name": "Real Team", "player_name": "Real Person", "rank": 1, "total": 33},
]


def test_recording_replays_the_python_route_over_stand_ins(tmp_path: Path) -> None:
    golden = recorder.record(_source(tmp_path, ROWS), REAL_ENTRY, None, tmp_path / "out", datetime.now(UTC))

    league, absent = golden["cases"]
    assert league["request"].endswith(f"/leagues/{recorder.LEAGUE}/teams")
    assert league["status"] == 200
    assert [(team["team_id"], team["is_mine"]) for team in league["body"]] == [
        (str(recorder.MINE), True),
        (str(recorder.MINE + 1), False),
    ]
    assert absent["body"] == []
    assert json.loads((tmp_path / "out" / "golden.json").read_text(encoding="utf-8")) == golden


def test_nothing_real_reaches_the_fixture(tmp_path: Path) -> None:
    recorder.record(_source(tmp_path, ROWS), REAL_ENTRY, REAL_LEAGUE, tmp_path / "out", datetime.now(UTC))

    fixture = DiskCache(tmp_path / "out" / "cache")
    written = json.dumps(
        [
            fixture.get(key, recorder.FOREVER)
            for key in (
                f"entry_{recorder.MINE}",
                f"standings_leagues-h2h_{recorder.LEAGUE}",
                "bootstrap",
            )
        ]
    )
    for real in ("Real Team", "Real Person", "Their", "Real League", str(REAL_ENTRY), str(REAL_LEAGUE), "123456"):
        assert real not in written
    assert (tmp_path / "out" / "golden.json").exists()


def test_a_league_the_entry_is_not_in_is_refused(tmp_path: Path) -> None:
    with pytest.raises(recorder.RecordError):
        recorder.record(_source(tmp_path, ROWS), REAL_ENTRY, 1, tmp_path / "out", NOW)


def test_an_entry_never_cached_is_refused(tmp_path: Path) -> None:
    with pytest.raises(recorder.RecordError):
        recorder.record(DiskCache(tmp_path / "empty"), REAL_ENTRY, None, tmp_path / "out", NOW)


def test_offline_points_every_request_at_a_dead_proxy_and_restores_the_environment() -> None:
    before = {name: os.environ.get(name) for name in recorder.PROXIES}

    with recorder.offline():
        assert os.environ["HTTPS_PROXY"] == recorder.UNREACHABLE
        assert "NO_PROXY" not in os.environ

    assert {name: os.environ.get(name) for name in recorder.PROXIES} == before
