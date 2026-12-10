import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import record_fpl_goldens as recorder

from thefrontoffice.adapters.outbound.cache import DiskCache

REAL_ENTRY = 4_242_424
THEIRS = 5_555_555
REAL_LEAGUE = 777_777
NOW = datetime(2026, 12, 8, 8, 0, 0, 123_000, tzinfo=UTC)
REAL = (
    "Real Team",
    "Real Person",
    "Their Team",
    "Their Name",
    "Real League",
    str(REAL_ENTRY),
    str(THEIRS),
    str(REAL_LEAGUE),
)


def _source(tmp_path: Path, *, private: bool = True) -> tuple[Path, Path]:
    """The caches the app would have filled for a real entry in a head-to-head league: its table, ties and squad."""
    fpl, items = DiskCache(tmp_path / "fpl"), DiskCache(tmp_path / "items")
    fpl.set(
        f"entry_{REAL_ENTRY}",
        {
            "id": REAL_ENTRY,
            "name": "Real Team",
            "player_first_name": "Real",
            "player_last_name": "Person",
            "summary_overall_rank": 314_159,
            "leagues": {
                "classic": [{"id": 314, "name": "Overall", "league_type": "s", "entry_rank": 314_159}],
                "h2h": [
                    {"id": REAL_LEAGUE, "name": "Real League", "league_type": "x" if private else "s", "entry_rank": 1}
                ],
            },
        },
        now=NOW,
    )
    rows = [
        {"entry": REAL_ENTRY, "entry_name": "Real Team", "player_name": "Real Person", "rank": 1, "matches_won": 3},
        {"entry": THEIRS, "entry_name": "Their Team", "player_name": "Their Name", "rank": 2},
    ]
    fpl.set(f"standings_leagues-h2h_{REAL_LEAGUE}", {"standings": {"results": rows}}, now=NOW)
    tie = {"event": 14, "entry_1_entry": REAL_ENTRY, "entry_1_name": "Real Team", "entry_1_points": 50}
    tie |= {
        "entry_2_entry": THEIRS,
        "entry_2_name": "Their Team",
        "entry_2_points": 40,
        "entry_2_player_name": "Their Name",
    }
    stranger = {"event": 14, "entry_1_entry": 9, "entry_2_entry": 8}
    fpl.set(f"h2h_{REAL_LEAGUE}_14", {"results": [tie, stranger]}, now=NOW)
    fpl.set(f"h2h_season_{REAL_LEAGUE}", {"results": [tie]}, now=NOW)
    fpl.set("h2h_99_14", {"results": []}, now=NOW)
    fpl.set("standings_leagues-classic_99", {"standings": {"results": []}}, now=NOW)
    fpl.set("entry_9", {"id": 9}, now=NOW)
    events = [{"id": 14, "is_current": True, "deadline_time": "2026-12-05T11:00:00Z"}]
    teams = [{"id": 1, "short_name": "ARS", "name": "Arsenal"}]
    elements = [{"id": 1, "web_name": "Saka", "team": 1, "element_type": 3, "now_cost": 100, "ep_next": "5.0"}]
    fpl.set("bootstrap", {"events": events, "teams": teams, "elements": elements}, now=NOW)
    picks = {
        "picks": [{"element": 1, "position": 1, "multiplier": 2}],
        "entry_history": {"bank": 5, "overall_rank": 314_159},
    }
    fpl.set(f"picks_{REAL_ENTRY}_14", picks, now=NOW)
    fpl.set(f"picks_{THEIRS}_14", picks, now=NOW)
    fpl.set("picks_9_14", picks, now=NOW)
    fpl.set(f"history_{REAL_ENTRY}", {"current": [{"event": 14, "points": 50, "rank": 3}], "chips": []}, now=NOW)
    fpl.set(f"transfers_{REAL_ENTRY}", [{"element_in": 1, "element_out": 2, "event": 3, "entry": REAL_ENTRY}], now=NOW)
    fpl.set("transfers_9", [], now=NOW)
    fpl.set("history_9", {}, now=NOW)
    items.set("fpl-xp:2026:15", {"1": 5.0}, now=NOW)
    items.set("pins:leagues", ["not FPL's"], now=NOW)
    return tmp_path / "fpl", tmp_path / "items"


def _record(tmp_path: Path) -> dict[str, Any]:
    fpl, items = _source(tmp_path)
    return recorder.record(fpl, items, REAL_ENTRY, None, tmp_path / "out", NOW, online=False)["reads"]


def test_every_read_is_recorded_at_its_v2_path_over_stand_ins(tmp_path: Path) -> None:
    golden = _record(tmp_path)

    endpoints = {case["endpoint"] for case in golden["cases"]}
    assert {"leagues.list", "league.teams", "league.roster", "players.search", "freeAgents.page"} <= endpoints
    teams = next(case for case in golden["cases"] if case["path"].endswith(f"/leagues/{recorder.LEAGUE}/teams"))
    assert teams["status"] == 200
    assert [(team["team_id"], team["is_mine"]) for team in teams["body"]] == [
        (str(recorder.MINE), True),
        (str(recorder.MINE + 1), False),
    ]
    assert all(case["path"].startswith(recorder.V2) for case in golden["cases"])
    assert golden["recorded_at"] == NOW.isoformat()
    assert json.loads((tmp_path / "out" / "reads" / "golden.json").read_text(encoding="utf-8")) == golden


def test_nothing_real_reaches_the_fixture_or_the_answers(tmp_path: Path) -> None:
    _record(tmp_path)

    written = [(tmp_path / "out" / "reads" / "golden.json").read_text(encoding="utf-8")]
    for cache in ("fpl", "items"):
        written.append(json.dumps(recorder.read_rows(tmp_path / "out" / "reads" / cache)))
    text = "\n".join(written)
    for real in (*REAL, "314159", "Overall"):
        assert real not in text
    assert "Saka" in text


def test_the_drawer_set_opens_the_squad_and_an_id_nobody_has_in_a_fixture_of_its_own(tmp_path: Path) -> None:
    fpl, items = _source(tmp_path)
    goldens = recorder.record(fpl, items, REAL_ENTRY, None, tmp_path / "out", NOW, online=False, names=("drawer",))

    cases = goldens["drawer"]["cases"]
    assert {case["endpoint"] for case in cases} == {"league.outlook", "players.detail", "players.compare"}
    assert any(case["path"].endswith("/players/1") for case in cases)
    assert any(case["path"].endswith("/players/999999") and case["status"] == 404 for case in cases)
    assert (tmp_path / "out" / "drawer" / "golden.json").exists()
    assert not (tmp_path / "out" / "reads").exists()


def test_the_fixture_holds_only_the_rows_the_reads_touched(tmp_path: Path) -> None:
    _record(tmp_path)

    fpl = recorder.read_rows(tmp_path / "out" / "reads" / "fpl")
    items = recorder.read_rows(tmp_path / "out" / "reads" / "items")
    assert f"entry_{recorder.MINE}" in fpl
    assert not any(key.endswith("_9_14") or key in {"entry_9", "history_9", "transfers_9"} for key in fpl)
    assert set(items) <= {"fpl-xp:2026:15"}


def test_the_squad_a_drawer_opens_on_is_the_latest_picked(tmp_path: Path) -> None:
    fpl, _ = _source(tmp_path)
    rows = recorder.read_rows(fpl) | {f"picks_{REAL_ENTRY}_3": {"picks": [{"element": 9}]}}

    assert recorder.squad_players(rows, REAL_ENTRY) == ["1"]
    assert recorder.squad_players(rows, 1) == []


def test_a_stranger_in_a_tie_is_left_out_of_the_disguise(tmp_path: Path) -> None:
    fpl, _ = _source(tmp_path)
    rows = recorder.read_rows(fpl)
    ids = recorder.stand_ins(rows, REAL_ENTRY, REAL_LEAGUE)
    disguised = recorder.disguise(rows, ids)

    tie = disguised[f"h2h_{recorder.LEAGUE}_14"]["results"]
    assert [match["entry_2_entry"] for match in tie] == [recorder.MINE + 1]
    assert "entry_9" not in disguised
    assert disguised[f"picks_{recorder.MINE}_14"]["entry_history"] == {
        "bank": 5,
        "value": None,
        "event_transfers": None,
        "event_transfers_cost": None,
        "points_on_bench": None,
    }
    assert disguised[f"transfers_{recorder.MINE}"] == [
        {"element_in": 1, "element_in_cost": None, "element_out": 2, "event": 3, "time": None}
    ]
    assert disguised[f"entry_{recorder.MINE}"]["leagues"]["classic"][0]["entry_rank"] == 0


def test_an_entry_in_no_private_league_or_none_cached_is_refused(tmp_path: Path) -> None:
    fpl, items = _source(tmp_path / "public", private=False)
    with pytest.raises(recorder.RecordError, match="no private league"):
        recorder.record(fpl, items, REAL_ENTRY, None, tmp_path / "out", NOW, online=False)
    with pytest.raises(recorder.RecordError, match="Nothing cached for entry"):
        recorder.record(fpl, items, 1, None, tmp_path / "out", NOW, online=False)
    with pytest.raises(recorder.RecordError, match="none of entry"):
        recorder.record(fpl, items, REAL_ENTRY, 31_337, tmp_path / "out", NOW, online=False)


def test_a_league_with_no_table_cached_is_refused(tmp_path: Path) -> None:
    fpl, items = _source(tmp_path)
    DiskCache(fpl).forget(lambda key: key.startswith("standings_"))
    with pytest.raises(recorder.RecordError, match="table"):
        recorder.record(fpl, items, REAL_ENTRY, None, tmp_path / "out", NOW, online=False)


def test_main_says_what_to_set_without_an_entry(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / ".env").write_text("", encoding="utf-8")
    assert recorder.main(["--source", str(tmp_path), "--offline"]) == 1
    assert "FPL_ENTRY_ID" in capsys.readouterr().out


def test_main_records_from_the_checkout_it_is_pointed_at(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _source(tmp_path)
    (tmp_path / ".env").write_text(
        f"FPL_ENTRY_ID={REAL_ENTRY}\nFPL_CACHE_DIR=fpl\nITEM_STATE_DIR=items\n", encoding="utf-8"
    )
    monkeypatch.setattr(recorder, "FIXTURE", tmp_path / "out")
    monkeypatch.setattr(recorder, "ROOT", tmp_path)

    assert recorder.main(["--source", str(tmp_path), "--offline"]) == 0
    assert "Recorded" in capsys.readouterr().out
    assert (tmp_path / "out" / "reads" / "golden.json").exists()
    assert recorder.main(["--source", str(tmp_path), "--offline", "--league", "31337"]) == 1


def test_the_weeks_set_reads_the_gameweeks_around_the_one_being_played() -> None:
    found = recorder.weeks(recorder.Where("1", "1002", ["7"], current=2))

    weeks = [case.v2.rsplit("/", 1)[-1] for case in found if case.endpoint == "week.week"]
    assert weeks == ["2", "3", "4", "99"]
    assert {case.endpoint for case in found} == {"week.week", "week.games", "week.schedule", "players.trends"}
    assert [case.v1 for case in found if case.endpoint == "week.schedule"][0].endswith("/grid")


def test_the_weeks_set_is_recorded_beside_the_reads(tmp_path: Path) -> None:
    fpl, items = _source(tmp_path)
    goldens = recorder.record(fpl, items, REAL_ENTRY, None, tmp_path / "out", NOW, online=False, names=["weeks"])

    assert set(goldens) == {"weeks"}
    assert (tmp_path / "out" / "weeks" / "golden.json").exists()
    assert {case["endpoint"] for case in goldens["weeks"]["cases"]} >= {"week.week", "week.schedule"}


def test_the_season_set_reads_the_league_and_one_with_no_table() -> None:
    found = recorder.season(recorder.Where("1", "1002", ["7"]))

    assert [(case.endpoint, case.v2.split("/leagues/")[1]) for case in found] == [
        ("season.season", "1/season"),
        ("league.managers", "1/teams/managers"),
        ("season.season", f"{recorder.ABSENT}/season"),
        ("league.managers", f"{recorder.ABSENT}/teams/managers"),
    ]


def test_the_week_set_is_recorded_over_stores_made_up_for_it(tmp_path: Path) -> None:
    fpl, items = _source(tmp_path)
    goldens = recorder.record(fpl, items, REAL_ENTRY, None, tmp_path / "out", NOW, online=False, names=["week"])

    assert [case["endpoint"] for case in goldens["week"]["cases"]] == ["week.current", "week.current"]
    assert (tmp_path / "out" / "week" / "golden.json").exists()


def test_the_week_s_stores_mark_its_first_items_and_plan_a_move_for_today() -> None:
    where = recorder.Where("1", "1002", ["7", "8"])
    rows = {"bootstrap": {"elements": [{"id": 7}, {"id": 20}, {"id": 21}]}, "player_summary_20": {}}
    answered = [{"body": {"actions": [{"key": "a", "fingerprint": "f"}, {"key": "b", "fingerprint": "g"}]}}]

    seeded = recorder.week_stores(where, answered, rows, NOW)

    key = recorder.KEY
    assert seeded[f"untouchables:{key}:squad:{recorder.MINE}"] == ["7"]
    assert seeded[f"watchlist:{key}:1"] == ["20"]
    planned = seeded[f"plans:{key}:1"][0]
    assert (planned["drop_id"], planned["add_id"], planned["day"]) == ("8", "20", NOW.date().isoformat())
    assert seeded[f"items:{key}:1"]["a"]["dismissed_as"] == "f"
    assert seeded[f"items:{key}:1"]["b"]["snoozed_until"] is not None
    assert recorder.week_stores(where, answered, {}, NOW) == {}


def test_the_moves_set_reads_moves_made_and_planned_and_the_build_for_both_leagues() -> None:
    found = recorder.moves(recorder.Where("1", "1002", ["7"]))

    assert {case.endpoint for case in found} == {
        "moves.made",
        "moves.planned",
        "season.profile",
        "season.build",
        "season.buys",
    }
    assert {case.v2.split("/leagues/")[1].split("/")[0] for case in found} == {"1", recorder.ABSENT}


def test_the_moves_stores_hold_a_made_move_a_pending_one_and_plans_to_read_against_the_rosters() -> None:
    where = recorder.Where("1", "1002", ["7", "8", "9"], current=15)
    rows = {"bootstrap": {"elements": [{"id": 7}, {"id": 20}]}}

    seeded = recorder.moves_stores(where, [], rows, NOW)

    logged = seeded[f"moves:{recorder.KEY}:1"]
    assert [(move["made_at"] is not None, move["week"]) for move in logged] == [(True, 15), (True, None), (False, None)]
    assert [plan["drop_id"] for plan in seeded[f"plans:{recorder.KEY}:1"]] == ["9", "999999", "9", "9", "9"]
    assert recorder.moves_stores(recorder.Where("1", None, ["7"]), [], rows, NOW) == {}


def test_the_luck_set_reads_luck_and_accuracy_over_weeks_forecast_before_and_during_them() -> None:
    where = recorder.Where("1", "1002", ["7"], current=15)

    assert {case.endpoint for case in recorder.luck(where)} == {"season.luck", "season.accuracy"}
    kept = recorder.luck_stores(where, [], {}, NOW)[f"forecasts:{recorder.KEY}:1"]
    assert [(week["week"], week["begun"], week["result"]) for week in kept] == [
        (12, False, None),
        (13, False, None),
        (14, True, None),
    ]


def test_the_planner_set_reads_the_moves_suggested_in_the_league_and_one_with_no_table() -> None:
    found = recorder.planner(recorder.Where("1", "1002", ["7"]))

    assert [(case.endpoint, case.v1.rsplit("/", 1)[-1]) for case in found] == [
        ("moves.suggested", "planner"),
        ("moves.suggested", "planner"),
    ]
    assert [case.v2.split("/leagues/")[1] for case in found] == [
        "1/moves/suggested",
        f"{recorder.ABSENT}/moves/suggested",
    ]


def test_the_marks_set_reads_the_lists_and_the_market_by_needs_with_a_mark_kept_per_league() -> None:
    where = recorder.Where("1", "1002", ["7", "8"])
    rows = {"bootstrap": {"elements": [{"id": 7}, {"id": 20}]}, "player_summary_20": {}}

    assert {case.endpoint for case in recorder.marks(where)} == {
        "marks.untouchables",
        "marks.watchlist",
        "freeAgents.page",
    }
    seeded = recorder.marks_stores(where, [{"body": {"actions": []}}], rows, NOW)
    assert seeded[f"untouchables:{recorder.KEY}:1"] == ["999999", "8"]
    assert recorder.marks_stores(where, [], {}, NOW) == {}
