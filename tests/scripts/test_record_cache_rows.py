import json
import sqlite3
import zlib
from pathlib import Path

import record_cache_rows as recorder


def test_each_row_holds_the_json_python_writes_compressed(tmp_path: Path) -> None:
    expected = recorder.record(tmp_path / "cache")

    with sqlite3.connect(tmp_path / "cache" / "cache.sqlite3") as db:
        stored = {key: zlib.decompress(blob).decode() for key, blob in db.execute("SELECT key, value FROM entries")}
    assert stored == {key: row["json"] for key, row in expected["rows"].items()}
    assert expected["rows"]["null"]["json"] == "null"
    assert expected["rows"]["ints"]["stored_at"] == "2026-12-08T07:50:44+00:00"
    assert [key for key, row in expected["rows"].items() if not row["exact"]] == list(recorder.READ_ONLY)


def test_the_old_cache_file_is_named_and_shaped_as_the_old_cache_wrote_it(tmp_path: Path) -> None:
    expected = recorder.record(tmp_path / "cache")

    written = json.loads((tmp_path / "cache" / expected["legacy"]["file"]).read_text(encoding="utf-8"))
    assert written == recorder.LEGACY
    assert expected["legacy"]["file"].startswith("wire-NFL-Sleeper-1001-42-")


def test_a_timestamp_parse_utc_refuses_is_recorded_as_none(tmp_path: Path) -> None:
    parsed = {case["text"]: case["utc"] for case in recorder.record(tmp_path / "cache")["timestamps"]}

    assert parsed["2026-12-08 07:50:44"] == "2026-12-08T07:50:44+00:00"
    assert parsed["yesterday"] is None


def test_main_writes_the_cache_and_what_it_holds_beside_it(tmp_path: Path) -> None:
    assert recorder.main(tmp_path) == 0
    assert (tmp_path / "cache" / "cache.sqlite3").exists()
    assert set(json.loads((tmp_path / "expected.json").read_text(encoding="utf-8"))) == {"rows", "legacy", "timestamps"}
