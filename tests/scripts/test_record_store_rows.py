from datetime import UTC, datetime, timedelta
from pathlib import Path

import record_store_rows as recorder

from thefrontoffice import bootstrap

STORED = datetime(2026, 12, 8, 7, 50, 44, 175292, tzinfo=UTC)


def _source(directory: Path, rows: dict[str, object]) -> Path:
    cache, _ = bootstrap.cache_of_its_own(directory)
    for key, value in rows.items():
        cache.set(key, value, now=STORED)
    return directory


def test_ids_names_and_sentences_become_stand_ins_but_codes_dates_and_numbers_stay() -> None:
    stand_ins = recorder.StandIns()

    kept = stand_ins.value(
        {"478.p.6169": {"status": "GTD", "call": "sell_high", "player": "Real Name", "then": 31.5, "day": "2026-12-08"}}
    )

    assert kept == {
        "text 1": {"status": "GTD", "call": "sell_high", "player": "text 2", "then": 31.5, "day": "2026-12-08"}
    }
    assert stand_ins.key("moves:nba-yahoo:478.l.69598") == "moves:nba-yahoo:90000"
    assert stand_ins.string("478.l.69598") == "90000"
    assert stand_ins.dict_key("1392681395310039040") == "90001"
    assert stand_ins.string("forecasts:nfl-sleeper:1392681395310039040") == "forecasts:nfl-sleeper:90001"


def test_a_row_is_of_its_kind_by_its_head_and_competition() -> None:
    assert recorder.kind("moves:nba-yahoo:1") == "moves:nba-yahoo"
    assert recorder.kind("nba-status:2026-12-08") == "nba-status"
    assert recorder.kind("ranks:1:2026-12-08") == "ranks"


def test_the_newest_row_of_each_kind_is_copied_anonymised_keeping_when_it_was_stored(tmp_path: Path) -> None:
    source = _source(
        tmp_path / "source",
        {"moves:nba-yahoo:478.l.1": [{"title": "Add Someone"}], "moves:nba-yahoo:478.l.2": [], "nba-injuries": {}},
    )

    written = recorder.record(source, tmp_path / "target", recorder.StandIns())

    copied, _ = bootstrap.cache_of_its_own(tmp_path / "target")
    assert len(written) == 2
    hit = copied.lookup(written[0], timedelta(days=3650))
    assert hit is not None and hit.stored_at == STORED


def test_main_records_both_caches(tmp_path: Path) -> None:
    items = _source(tmp_path / "items", {"nba-injuries": {}})
    answers = _source(
        tmp_path / "answers", {"scout:nba-yahoo:478.l.1": {"answer": {}, "inputs": "x", "answered_at": "y"}}
    )

    assert recorder.main(["--items", str(items), "--answers", str(answers)], fixture=tmp_path / "fixture") == 0
    assert (tmp_path / "fixture" / "answers" / "cache.sqlite3").exists()
