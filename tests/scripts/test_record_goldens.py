import sqlite3
from pathlib import Path

import pytest
import record_goldens as recorder

SCHEMAS: dict[str, object] = {
    "Team": {
        "type": "object",
        "properties": {
            "team_id": {"type": "string"},
            "tone": {"enum": ["good", "bad"]},
            "since": {"anyOf": [{"type": "string", "format": "date-time"}, {"type": "null"}]},
            "points": {"type": "number"},
            "players": {"type": "array", "items": {"type": "string"}},
            "by_player": {"type": "object", "additionalProperties": {"type": "integer"}},
        },
    }
}
TEAM = {"$ref": "#/components/schemas/Team"}


def _disguise(per_array: int = 2) -> recorder.Disguise:
    return recorder.Disguise(SCHEMAS, per_array)


def test_a_disguise_keeps_the_shape_and_hides_what_it_says() -> None:
    disguised = _disguise()(
        {
            "team_id": "Real Team",
            "tone": "good",
            "since": "2026-12-01T00:00:00+00:00",
            "points": 12.5,
            "players": ["Real Player", "Other", "Third"],
            "by_player": {"Real Player": 3},
        },
        TEAM,
    )

    assert disguised["tone"] == "good"
    assert disguised["since"] == "2026-12-01T00:00:00+00:00"
    assert disguised["points"] == 12.5
    assert len(disguised["players"]) == 2
    assert "Real" not in str(disguised)


def test_a_disguise_gives_a_string_the_same_token_wherever_it_recurs_and_keeps_empty_and_null() -> None:
    disguise = _disguise()
    team = disguise({"team_id": "x", "since": None, "players": ["x", ""], "by_player": {"x": 1}}, TEAM)

    assert team["players"] == [team["team_id"], ""]
    assert list(team["by_player"]) == [team["team_id"]]
    assert team["since"] is None


def test_two_recordings_never_share_a_token() -> None:
    assert _disguise().token("Real Team") != _disguise().token("Real Team")


def test_a_path_finds_the_route_template_it_matches() -> None:
    spec = {"paths": {"/api/a/{key}/b": {"get": {}}, "/api/a/{key}": {"post": {}}}}

    assert recorder._template(spec, "/api/a/7/b") == "/api/a/{key}/b"
    with pytest.raises(KeyError):
        recorder._template(spec, "/api/a/7")


def test_a_copy_reads_each_database_through_its_backup_and_skips_its_journal(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    with sqlite3.connect(source / "cache.sqlite3") as db:
        db.execute("CREATE TABLE entries (key TEXT, value TEXT)")
        db.execute("INSERT INTO entries VALUES ('k', 'v')")
    (source / "cache.sqlite3-wal").write_bytes(b"")
    (source / "token.json").write_text("{}")

    recorder.copy_dir(source, tmp_path / "copy")
    recorder.copy_dir(tmp_path / "missing", tmp_path / "none")

    with sqlite3.connect(tmp_path / "copy" / "cache.sqlite3") as db:
        assert db.execute("SELECT value FROM entries").fetchall() == [("v",)]
    assert sorted(path.name for path in (tmp_path / "copy").iterdir()) == ["cache.sqlite3", "token.json"]
    assert not (tmp_path / "none").exists()


def test_every_platform_is_asked_its_login_sync_and_capture() -> None:
    endpoints = [case.endpoint for case in recorder.system_cases(["yahoo"])]

    assert {"system.inbox", "platforms.loginState", "platforms.capturePlan"} <= set(endpoints)
