"""Record rows the Python app's disk cache writes, for the TypeScript `DiskCache` to read and write byte for byte.

    uv run python scripts/record_cache_rows.py

Writes a fixture cache through `DiskCache.set` itself, holding made-up values
chosen for what JSON and zlib make hard to agree on (non-ASCII text, control
characters, float spellings, NaN, nested nulls), plus a file in the old
JSON-file-per-key format for adoption. Beside it, `expected.json` holds each
row's exact JSON text, stored instant and compressed bytes, and how
`parse_utc` reads a list of timestamps. Nothing here comes from a real cache.
"""

import gc
import json
import math
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from thefrontoffice import bootstrap

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "packages" / "platforms" / "src" / "fixtures" / "disk-cache"

STORED = datetime(2026, 12, 8, 7, 50, 44, 175292, tzinfo=UTC)
"""Microseconds a millisecond clock cannot hold: read exactly, written back to the millisecond."""

WHOLE_MILLIS = datetime(2026, 12, 8, 7, 50, 44, 175000, tzinfo=UTC)
WHOLE_SECOND = datetime(2026, 12, 8, 7, 50, 44, tzinfo=UTC)
"""Python leaves the fraction off a time with none: `...44+00:00`."""

EXACT: dict[str, tuple[Any, datetime]] = {
    "text": ({"name": "Ötztal FC é", "ball": "⚽ 🏆", "quoted": 'a "b" \\ c\n\t', "control": "\x01\x7f"}, STORED),
    "floats": ([0.1, 1.5, 1e-05, 0.0001, 1.5e16, 123456789.123, -2.5e-07, 1e22 + 0.5, 2.5e-300], WHOLE_MILLIS),
    "ints": ([0, -1, 2**53 - 1, 7], WHOLE_SECOND),
    "nested": ({"a": [1, {"b": None, "c": True}], "": False, "d": {}}, STORED),
    "null": (None, STORED),
    "empty": ([], STORED),
    "key:with:colons": ({"scope": "scout:premier-league-fpl:1"}, STORED),
}
"""Values whose JSON the TypeScript side must write byte for byte."""

READ_ONLY: dict[str, tuple[Any, datetime]] = {
    "not finite": ([math.nan, math.inf, -math.inf], STORED),
    "integral floats": ([3.0, 1e16, -0.0], STORED),
}
"""Values a JavaScript number cannot spell as Python did, which it must still read."""

LEGACY_KEY = "wire:NFL (Sleeper):1001:42"
LEGACY = {"value": {"answer": {"call": "add"}, "inputs": "digest"}, "stored_at": "2026-10-28T08:32:23.939152+00:00"}

TIMESTAMPS = (
    "2026-12-08T07:50:44Z",
    "2026-12-08T07:50:44.175292+00:00",
    "2026-12-08T07:50:44.1+00:00",
    "2026-12-08 07:50:44",
    "2026-12-08",
    "2026-12-08T00:30:00-08:00",
    "2026-12-08T07:50",
    " 2026-12-08T07:50:44+05:30 ",
    "2026-12-08T07:50:44+0530",
    "2026-02-30",
    "2026-12-08T24:00:00",
    "yesterday",
    "",
)


def _parsed(text: str) -> str | None:
    try:
        return bootstrap.parse_platform_time(text).isoformat()
    except ValueError:
        return None


def record(directory: Path) -> dict[str, Any]:
    """Write the fixture cache in `directory` and say what each row holds."""
    directory.mkdir(parents=True, exist_ok=True)
    cache, database = bootstrap.cache_of_its_own(directory)
    database.unlink(missing_ok=True)
    for key, (value, at) in {**EXACT, **READ_ONLY}.items():
        cache.set(key, value, now=at)
    legacy = directory / bootstrap.legacy_cache_filename(LEGACY_KEY)
    legacy.write_text(json.dumps(LEGACY) + "\n", encoding="utf-8")
    del cache
    gc.collect()
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("PRAGMA journal_mode=DELETE")
        rows = {
            key: (blob.hex(), stored) for key, blob, stored in db.execute("SELECT key, value, stored_at FROM entries")
        }
    return {
        "rows": {
            key: {"json": json.dumps(value), "stored_at": rows[key][1], "blob": rows[key][0], "exact": key in EXACT}
            for key, (value, _) in {**EXACT, **READ_ONLY}.items()
        },
        "legacy": {"key": LEGACY_KEY, "file": legacy.name, "value": LEGACY["value"], "stored_at": LEGACY["stored_at"]},
        "timestamps": [{"text": text, "utc": _parsed(text)} for text in TIMESTAMPS],
    }


def main(fixture: Path = FIXTURE) -> int:
    expected = record(fixture / "cache")
    (fixture / "expected.json").write_text(json.dumps(expected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(expected['rows'])} rows and a legacy file to {fixture}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
