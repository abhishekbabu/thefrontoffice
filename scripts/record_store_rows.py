"""Record a row of each kind the app's stores keep, for the TypeScript stores to decode.

    uv run python scripts/record_store_rows.py --items COPY_OF_ITEM_STATE --answers COPY_OF_ANSWER_CACHE

Point it at copies: reading adopts the old cache's files, which writes. From each
cache it takes the newest row of every kind (`moves:`, `nba-status:`, `scout:`, ...)
and writes it, under the time it was stored, into a fixture cache of the same
name. The repository is public, so every league id, long id, name and sentence
is replaced by a stand-in first, the same one wherever it recurs. Field names,
dates, instants, numbers and one-word codes (`sell_high`, `ACCEPT`) are kept,
since they are what a store decodes.
"""

import argparse
import gc
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

from thefrontoffice import bootstrap

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "packages" / "storage" / "src" / "fixtures" / "stores"
FOREVER_DAYS = 3650

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ][\d:.]+([+-]\d{2}:\d{2}|Z)?)?$")
_LONG_NUMBER = re.compile(r"\d{5,}")
_CODE = re.compile(r"^([a-z][a-z0-9_\-.]{0,23}|[A-Z][A-Z_]{1,15}|\d{1,4})$")
_LEAGUE = re.compile(r"\d+\.l\.\d+")


class StandIns:
    """One stand-in per real value, the same wherever it recurs, so a key still matches its references."""

    def __init__(self) -> None:
        self._ids: dict[str, str] = {}
        self._texts: dict[str, str] = {}

    def id(self, real: str) -> str:
        return self._ids.setdefault(real, str(90000 + len(self._ids)))

    def text(self, real: str) -> str:
        return self._texts.setdefault(real, f"text {len(self._texts) + 1}")

    def part(self, part: str) -> str:
        """One `:`-separated part of a key: a league or a long id becomes a stand-in; a code or a date stays."""
        if _LEAGUE.fullmatch(part) or _LONG_NUMBER.search(part) and not _DATE.match(part):
            return self.id(part)
        return part

    def key(self, key: str) -> str:
        return ":".join(self.part(part) for part in key.split(":"))

    def string(self, value: str) -> str:
        if _DATE.match(value) or _CODE.match(value) or re.fullmatch(r"[0-9a-f]{64}", value):
            return value
        if ":" in value and " " not in value:
            return self.key(value)
        return self.id(value) if _LONG_NUMBER.fullmatch(value) or _LEAGUE.fullmatch(value) else self.text(value)

    def value(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {self.dict_key(key): self.value(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self.value(item) for item in value]
        if isinstance(value, str):
            return self.string(value)
        return value

    def dict_key(self, key: str) -> str:
        """A field name stays; a player, team or league a dict is keyed by does not."""
        if re.fullmatch(r"[a-z_][a-z0-9_]*", key) or _DATE.match(key):
            return key
        return self.string(key)


def kind(key: str) -> str:
    """What a row is a row of: its key up to the first `:` and, for a scope, the competition."""
    head, _, rest = key.partition(":")
    competition = rest.split(":", 1)[0]
    return f"{head}:{competition}" if re.fullmatch(r"[a-z]+(-[a-z]+)*", competition) and "-" in competition else head


def newest_of_each_kind(database: Path) -> list[str]:
    """The key of the newest row of each kind the database holds."""
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        rows = db.execute("SELECT key, stored_at FROM entries ORDER BY stored_at DESC").fetchall()
    newest: dict[str, str] = {}
    for key, _ in rows:
        newest.setdefault(kind(key), key)
    return sorted(newest.values())


def record(source: Path, target: Path, stand_ins: StandIns) -> list[str]:
    """Copy the newest row of each kind from `source` into a fresh cache in `target`, anonymised; the keys written."""
    from datetime import timedelta

    keys = newest_of_each_kind(source / "cache.sqlite3")
    read, _ = bootstrap.cache_of_its_own(source)
    target.mkdir(parents=True, exist_ok=True)
    write, database = bootstrap.cache_of_its_own(target)
    database.unlink(missing_ok=True)
    written = []
    for key in keys:
        hit = read.lookup(key, timedelta(days=FOREVER_DAYS))
        if hit is None:
            continue
        written.append(stand_ins.key(key))
        write.set(written[-1], stand_ins.value(hit.value), now=hit.stored_at)
    del read, write
    gc.collect()
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("VACUUM")
    return written


def main(argv: list[str] | None = None, fixture: Path = FIXTURE) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--items", type=Path, required=True, help="A copy of ITEM_STATE_DIR.")
    parser.add_argument("--answers", type=Path, required=True, help="A copy of ANSWER_CACHE_DIR.")
    args = parser.parse_args(argv)
    stand_ins = StandIns()
    for name, source in (("items", args.items), ("answers", args.answers)):
        written = record(source, fixture / name, stand_ins)
        print(f"{name}: {len(written)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
