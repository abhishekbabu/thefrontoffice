"""Record the Python app's answer to an FPL league's teams, for the TypeScript port to match.

    uv run python scripts/record_fpl_teams.py [--league ID]

Copies what the teams route reads from this machine's FPL cache (the entry, the
league's table, the gameweeks) into a fixture cache, with every manager, team,
league and entry id replaced by a stand-in, since the repository is public.
Then asks the Python app, through its own routes and over that fixture cache
alone (any request to the network raises), for the teams of the stand-in league
and of a league the entry is not in, and writes each answer beside the cache.
The TypeScript test reads the same cache at the instant recorded here.
"""

import argparse
import gc
import json
import os
import sqlite3
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from thefrontoffice import bootstrap
from thefrontoffice.adapters.inbound.web.api import create_app
from thefrontoffice.adapters.outbound.cache import DATABASE, DiskCache
from thefrontoffice.config.settings import AppSettings, settings

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "apps" / "server" / "src" / "fixtures" / "fpl-teams"
KEY = "premier-league-fpl"
MINE = 1001
LEAGUE = 1
ABSENT = "999"
NAMES = ("kestrel XI", "Albion Rovers", "Ötztal FC", "bramble town", "Zebra United", "élan vital")
FOREVER = timedelta(days=3650)

# Only the fields the route reads are copied: a rank or a points total could find the real entry.
ENTRY_FIELDS = ("current_event",)
LEAGUE_FIELDS = ("league_type",)
ROW_FIELDS = ("rank",)


class RecordError(Exception):
    """The cache holds nothing to record from."""


def _kept(source: DiskCache, key: str) -> Any:
    hit = source.lookup(key, FOREVER)
    if hit is None:
        raise RecordError(f"Nothing cached under {key!r}: open the league in the app first, then record.")
    return hit.value


def _league_kind(entry: dict[str, Any], league_id: int) -> str:
    for kind in ("classic", "h2h"):
        if any(lg.get("id") == league_id for lg in (entry.get("leagues") or {}).get(kind) or []):
            return kind
    raise RecordError(f"League {league_id} is none of the entry's.")


def stand_ins(entry: dict[str, Any], table: dict[str, Any], league_id: int, entry_id: int) -> dict[str, Any]:
    """The entry and its league's table with every name and id replaced, and a map from the real ids."""
    rows = ((table.get("standings") or {}).get("results")) or []
    others = [row["entry"] for row in rows if row.get("entry") != entry_id]
    entries = {entry_id: MINE} | {real: MINE + 1 + i for i, real in enumerate(others)}
    names = {stand: NAMES[i % len(NAMES)] for i, stand in enumerate(sorted(entries.values()))}
    leagues: dict[str, list[dict[str, Any]]] = {}
    numbers = iter(range(LEAGUE + 1, 10_000))
    for kind in ("classic", "h2h"):
        leagues[kind] = [
            {
                "id": LEAGUE if lg.get("id") == league_id else next(numbers),
                "name": "The league" if lg.get("id") == league_id else "Another league",
                **{field: lg.get(field) for field in LEAGUE_FIELDS},
            }
            for lg in (entry.get("leagues") or {}).get(kind) or []
        ]
    return {
        "entry": {
            "id": MINE,
            "name": names[MINE],
            "player_first_name": "Manager",
            "player_last_name": str(MINE),
            **{field: entry.get(field) for field in ENTRY_FIELDS},
            "leagues": leagues,
        },
        "table": {
            "standings": {
                "results": [
                    {
                        "entry": entries[row["entry"]],
                        "entry_name": names[entries[row["entry"]]],
                        "player_name": f"Manager {entries[row['entry']]}",
                        **{field: row.get(field) for field in ROW_FIELDS},
                    }
                    for row in rows
                ]
            }
        },
    }


PROXIES = ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY")
UNREACHABLE = "http://127.0.0.1:9"
"""A proxy nothing listens on: every request `requests` makes through it is refused."""


@contextmanager
def offline() -> Iterator[None]:
    """Every request to the network fails while inside, so an answer can only come from the fixture cache.

    Through the proxy variables `requests` honours, rather than by patching it.
    The test client is unaffected: it is handed its transport, and so reads no proxy.
    """
    saved = {name: os.environ.get(name) for name in PROXIES}
    os.environ.update(dict.fromkeys(PROXIES[:2], UNREACHABLE))
    os.environ.pop(PROXIES[2], None)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _write_cache(directory: Path, rows: dict[str, Any], now: datetime) -> None:
    """The fixture cache as the Python app writes one, then folded out of WAL into one file to commit."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / DATABASE).unlink(missing_ok=True)
    cache = DiskCache(directory)
    for key, value in rows.items():
        cache.set(key, value, now=now)
    del cache
    gc.collect()
    with sqlite3.connect(directory / DATABASE) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("VACUUM")


def _answers(cache_dir: Path, scratch: Path) -> list[dict[str, Any]]:
    """What the Python app answers for the stand-in league and for one the entry is not in."""
    fixture_settings = AppSettings(
        _env_file=None,
        fpl_entry_id=MINE,
        fpl_cache_dir=str(cache_dir),
        # Everything else the wiring keeps goes to scratch, never this machine's own.
        answer_cache_dir=str(scratch / "answers"),
        item_state_dir=str(scratch / "items"),
        yahoo_cache_dir=str(scratch / "yahoo"),
        sleeper_cache_dir=str(scratch / "sleeper"),
        espn_cache_dir=str(scratch / "espn"),
        yahoo_token_file=str(scratch / ".yahoofantasy"),
    )
    app = create_app(bootstrap.wiring(fixture_settings, env=scratch / ".env"))
    answers = []
    with offline(), TestClient(app) as client:
        for league in (str(LEAGUE), ABSENT):
            path = f"/api/competitions/{KEY}/leagues/{league}/teams"
            response = client.get(path)
            answers.append({"request": path, "status": response.status_code, "body": response.json()})
    return answers


def record(source: DiskCache, entry_id: int, league_id: int | None, out: Path, now: datetime) -> dict[str, Any]:
    """Copy, disguise and replay the teams route, writing the cache and the answers under `out`."""
    entry = _kept(source, f"entry_{entry_id}")
    league_id = league_id or next(
        lg["id"] for kind in ("classic", "h2h") for lg in entry["leagues"][kind] if lg.get("league_type") == "x"
    )
    kind = _league_kind(entry, league_id)
    table = _kept(source, f"standings_leagues-{kind}_{league_id}")
    gameweeks = _kept(source, "bootstrap")
    disguised = stand_ins(entry, table, league_id, entry_id)
    _write_cache(
        out / "cache",
        {
            f"entry_{MINE}": disguised["entry"],
            f"standings_leagues-{kind}_{LEAGUE}": disguised["table"],
            # Only what the route reads: the gameweeks, and one player, since an empty catalog is refused.
            "bootstrap": {"events": gameweeks["events"], "elements": gameweeks["elements"][:1]},
        },
        now,
    )
    with tempfile.TemporaryDirectory() as scratch:
        golden = {"recorded_at": now.isoformat(), "entry_id": MINE, "cases": _answers(out / "cache", Path(scratch))}
    (out / "golden.json").write_text(json.dumps(golden, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return golden


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--league", type=int, help="The league to record; the entry's first private one by default.")
    args = parser.parse_args(argv)
    if settings.fpl_entry_id is None:
        print("FPL_ENTRY_ID is not set: there is no entry to record.")
        return 1
    try:
        record(DiskCache(Path(settings.fpl_cache_dir)), settings.fpl_entry_id, args.league, FIXTURE, datetime.now(UTC))
    except RecordError as e:
        print(e)
        return 1
    print(f"Recorded {FIXTURE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
