"""Record the Python app's answers to the FPL reads the TypeScript server serves, for it to match.

    uv run python scripts/record_fpl_goldens.py [--source DIR] [--league ID] [--offline]

Copies this machine's FPL cache and kept xP into scratch, asks the Python app
every FPL read the port matrix can serve (online, so whatever is stale or
missing is fetched into the copy, never into the real cache), then replaces
every manager, team, league and entry id with a stand-in, since the
repository is public: the footballers, fixtures and scores are the game's own
public data and stay. It then replays the same reads offline, at a frozen
clock, over the disguised copy, keeps only the rows those reads touched as
the fixture beside the answers, and checks a replay over that fixture alone
answers the same. Each set of cases (`SETS`) is a fixture of its own. The
TypeScript test (`apps/server/src/FplGoldens.test.ts`) reads every fixture at
the instant recorded here.
"""

import argparse
import gc
import json
import shutil
import sqlite3
import sys
import tempfile
import zlib
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import time_machine
from fastapi.testclient import TestClient
from recording import offline

from thefrontoffice import bootstrap
from thefrontoffice.adapters.inbound.web.api import create_app
from thefrontoffice.config.settings import AppSettings
from thefrontoffice.domain.models import ItemState, KeptForecast, LoggedMove, MovedPlayer, PlannedMove

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "apps" / "server" / "src" / "fixtures" / "fpl"
KEY = "premier-league-fpl"
V1 = f"/api/competitions/{KEY}"
V2 = "/api/competitions/premier-league/platforms/fpl"
MINE = 1001
LEAGUE = 1
ABSENT = "999"
NAMES = ("kestrel XI", "Albion Rovers", "Ötztal FC", "bramble town", "Zebra United", "élan vital")
XP_PREFIX = "fpl-xp:"
OVERALL_RANK = 123_456
"""What the entry's overall rank reads as: a real one would find the entry among eleven million."""


class RecordError(Exception):
    """The cache holds nothing to record from."""


@dataclass(frozen=True)
class Case:
    """One read as the contract names it (`group.endpoint`), at its v2 path, and the v1 route the Python app answers."""

    endpoint: str
    v2: str
    v1: str
    query: dict[str, Any] = field(default_factory=dict)
    v1_query: dict[str, Any] | None = None
    """The v1 route's own query, where it differs from the v2 one."""


@dataclass(frozen=True)
class Where:
    """What a set of cases is about: the league, a team in it besides yours, and the players in your squad."""

    league: str
    theirs: str | None
    players: list[str]
    current: int = 1
    """The gameweek being played, as the cache's bootstrap marks it."""


def reads(where: Where) -> list[Case]:
    """The league's, the rosters', the search's and the market's reads, and the ports the game lacks, refused."""
    league, theirs = where.league, where.theirs
    l1, l2 = f"{V1}/leagues/{league}", f"{V2}/leagues/{league}"
    found = [
        Case("leagues.list", f"{V2}/leagues", f"{V1}/leagues"),
        Case("league.freshness", f"{l2}/freshness", f"{l1}/freshness"),
        Case("league.teams", f"{l2}/teams", f"{l1}/teams"),
        Case("league.teams", f"{V2}/leagues/{ABSENT}/teams", f"{V1}/leagues/{ABSENT}/teams"),
        Case("league.roster", f"{l2}/teams/me/roster", f"{l1}/roster"),
        Case("league.roster", f"{l2}/teams/me/roster", f"{l1}/roster", {"sort": "Price", "descending": "false"}),
        Case("league.roster", f"{l2}/teams/me/roster", f"{l1}/roster", {"sort": "Player"}),
        Case("league.roster", f"{l2}/teams/abc/roster", f"{l1}/teams/abc/roster"),
        Case("players.search", f"{l2}/players", f"{l1}/players", {"search": "son"}),
        Case("players.search", f"{l2}/players", f"{l1}/players", {"search": "a"}),
        Case("players.search", f"{l2}/players", f"{l1}/players", {"search": "Mbeumo"}),
        Case("freeAgents.page", f"{l2}/free-agents", f"{l1}/free-agents"),
        Case("freeAgents.page", f"{l2}/free-agents", f"{l1}/free-agents", {"position": "MID", "limit": "5"}),
        Case(
            "freeAgents.page",
            f"{l2}/free-agents",
            f"{l1}/free-agents",
            {"sort": "Price", "descending": "false", "offset": "40", "limit": "10"},
        ),
        Case("freeAgents.page", f"{l2}/free-agents", f"{l1}/free-agents", {"club": "ars", "search": "doubt"}),
        Case("freeAgents.page", f"{l2}/free-agents", f"{l1}/free-agents", {"view": "Trending"}),
        # What the game has no port for, refused by name.
        Case("league.needs", f"{l2}/teams/needs", f"{l1}/teams/needs"),
        Case("season.race", f"{l2}/season/race", f"{l1}/race"),
        Case("trades.suggested", f"{l2}/trades", f"{l1}/trades"),
        Case("trades.window", f"{l2}/trades/window", f"{l1}/trades/window"),
        Case("trades.made", f"{l2}/trades/made", f"{l1}/trades/log"),
        Case("freeAgents.calls", f"{l2}/free-agents/calls", f"{l1}/free-agents/calls", {"ids": "1"}),
        Case("week.day", f"{l2}/weeks/1/days/default", f"{l1}/weeks/1/day"),
        Case("players.section", f"{l2}/players/1/sections/history", f"{l1}/players/1/tabs/history"),
        Case(
            "players.shop",
            f"{l2}/players/1/trades",
            f"{l1}/trades/shop",
            {"team_id": "2"},
            {"player_id": "1", "team_id": "2"},
        ),
    ]
    if theirs is not None:
        found.append(Case("league.roster", f"{l2}/teams/{theirs}/roster", f"{l1}/teams/{theirs}/roster"))
        offer = {"team_id": theirs, "giving_ids": "1", "receiving_ids": "2"}
        found.append(Case("trades.counters", f"{l2}/trades/counters", f"{l1}/trades/offer/counters", offer))
    return found


def drawer(where: Where) -> list[Case]:
    """The weeks ahead, a player's drawer and players compared: a keeper, a defender, a midfielder and a forward
    as a squad's pick order usually has them, and an id nobody has."""
    league, theirs, players = where.league, where.theirs, where.players
    l1, l2 = f"{V1}/leagues/{league}", f"{V2}/leagues/{league}"
    picked = list(dict.fromkeys(players[i] for i in (0, 1, 5, 10) if i < len(players)))
    found = [
        Case("league.outlook", f"{l2}/teams/me/outlook", f"{l1}/outlook"),
        Case("league.outlook", f"{l2}/teams/abc/outlook", f"{l1}/teams/abc/outlook"),
        Case("players.detail", f"{l2}/players/999999", f"{l1}/players/999999"),
        Case("players.detail", f"{l2}/players/abc", f"{l1}/players/abc"),
        *(Case("players.detail", f"{l2}/players/{pid}", f"{l1}/players/{pid}") for pid in picked),
    ]
    if theirs is not None:
        found.append(Case("league.outlook", f"{l2}/teams/{theirs}/outlook", f"{l1}/teams/{theirs}/outlook"))
    if picked:
        found.append(Case("players.compare", f"{l2}/players/compare", f"{l1}/compare", {"ids": picked[:1]}))
        found.append(Case("players.compare", f"{l2}/players/compare", f"{l1}/compare", {"ids": picked[1:3] or picked}))
        found.append(Case("players.compare", f"{l2}/players/compare", f"{l1}/compare", {"ids": [picked[0], "999999"]}))
    return found


def weeks(where: Where) -> list[Case]:
    """Gameweeks played, under way and to come, their matches, the fixture ticker, and the usage trends."""
    l1, l2 = f"{V1}/leagues/{where.league}", f"{V2}/leagues/{where.league}"
    shown = [
        week
        for week in dict.fromkeys((where.current - 2, where.current, where.current + 1, where.current + 2))
        if week >= 1
    ]
    found = [Case("week.week", f"{l2}/weeks/{week}", f"{l1}/weeks/{week}") for week in [*shown, 99]]
    found += [Case("week.games", f"{l2}/weeks/{week}/games", f"{l1}/weeks/{week}/games") for week in [*shown, 99]]
    found += [Case("week.schedule", f"{l2}/schedule", f"{l1}/grid")]
    found += [
        Case("week.schedule", f"{l2}/schedule", f"{l1}/grid", {"week": str(week)}) for week in (1, where.current, 99)
    ]
    found.append(Case("players.trends", f"{l2}/players/trends", f"{l1}/players/trends"))
    return found


def season(where: Where) -> list[Case]:
    """The season, the table and the league's transfers, and each manager's profile; a league with no table too."""
    found = []
    for league in (where.league, ABSENT):
        l1, l2 = f"{V1}/leagues/{league}", f"{V2}/leagues/{league}"
        found += [
            Case("season.season", f"{l2}/season", f"{l1}/season"),
            Case("league.managers", f"{l2}/teams/managers", f"{l1}/teams/managers"),
        ]
    return found


def week(where: Where) -> list[Case]:
    """The gameweek in focus with its forecast, its to-do list and the stores marking it (`SEEDS`); a league with
    no table too."""
    return [
        Case("week.current", f"{V2}/leagues/{league}/week", f"{V1}/leagues/{league}/week")
        for league in (where.league, ABSENT)
    ]


def moves(where: Where) -> list[Case]:
    """The moves made with how each has gone, the moves planned, and the league's build, which a points league has
    none of; a league with no table too."""
    found = []
    for league in (where.league, ABSENT):
        l1, l2 = f"{V1}/leagues/{league}", f"{V2}/leagues/{league}"
        found += [
            Case("moves.made", f"{l2}/moves/made", f"{l1}/moves"),
            Case("moves.planned", f"{l2}/moves/planned", f"{l1}/plans"),
            Case("season.profile", f"{l2}/season/profile", f"{l1}/season/profile"),
            Case("season.build", f"{l2}/build", f"{l1}/build"),
            Case("season.buys", f"{l2}/build/buys", f"{l1}/build/buy"),
        ]
    return found


def luck(where: Where) -> list[Case]:
    """The season played read for luck and your elevens against the best, and the calls graded; a league with no
    table too."""
    found = []
    for league in (where.league, ABSENT):
        l1, l2 = f"{V1}/leagues/{league}", f"{V2}/leagues/{league}"
        found += [
            Case("season.luck", f"{l2}/season/luck", f"{l1}/luck"),
            Case("season.accuracy", f"{l2}/accuracy", f"{l1}/accuracy"),
        ]
    return found


def luck_stores(where: Where, answered: list[dict[str, Any]], rows: dict[str, Any], now: datetime) -> dict[str, Any]:
    """The league's weeks as first forecast, made up: two before they began and unsettled, the last mid-week."""
    last = max(2, where.current - 1)

    def kept(week: int, win: float, begun: bool) -> dict[str, Any]:
        return KeptForecast(week=week, win=win, at=now - timedelta(days=7 * (last - week + 1)), begun=begun).model_dump(
            mode="json"
        )

    return {
        f"forecasts:{KEY}:{where.league}": [
            kept(last - 2, 0.62, False),
            kept(last - 1, 0.35, False),
            kept(last, 0.5, True),
        ]
    }


def planner(where: Where) -> list[Case]:
    """The moves worth making over the gameweeks ahead; a league with no table too."""
    return [
        Case("moves.suggested", f"{V2}/leagues/{league}/moves/suggested", f"{V1}/leagues/{league}/planner")
        for league in (where.league, ABSENT)
    ]


def marks(where: Where) -> list[Case]:
    """The untouchables and the watchlist as the stores keep them, and the market ranked by your needs, a page
    from the pool's edge too; a league with no table too."""
    found = []
    for league in (where.league, ABSENT):
        l1, l2 = f"{V1}/leagues/{league}", f"{V2}/leagues/{league}"
        found += [
            Case("marks.untouchables", f"{l2}/untouchables", f"{l1}/untouchables"),
            Case("marks.watchlist", f"{l2}/watchlist", f"{l1}/watchlist"),
            Case("freeAgents.page", f"{l2}/free-agents", f"{l1}/free-agents", {"sort": "needs"}),
        ]
    l1, l2 = f"{V1}/leagues/{where.league}", f"{V2}/leagues/{where.league}"
    found.append(
        Case(
            "freeAgents.page",
            f"{l2}/free-agents",
            f"{l1}/free-agents",
            {"sort": "needs", "offset": "95", "limit": "10"},
        )
    )
    return found


def marks_stores(where: Where, answered: list[dict[str, Any]], rows: dict[str, Any], now: datetime) -> dict[str, Any]:
    """The week's stores, and a mark kept per league before its squad's on a player no longer held."""
    found = week_stores(where, answered, rows, now)
    if found:
        found[f"untouchables:{KEY}:{where.league}"] = ["999999", *where.players[1:2]]
    return found


SETS: dict[str, Callable[[Where], list[Case]]] = {
    "reads": reads,
    "drawer": drawer,
    "weeks": weeks,
    "season": season,
    "week": week,
    "moves": moves,
    "luck": luck,
    "planner": planner,
    "marks": marks,
}
"""Each set of cases by name, recorded to a fixture of its own (`apps/server/src/fixtures/fpl/<name>/`), so a port
adds its own without re-recording another's."""


def week_stores(where: Where, answered: list[dict[str, Any]], rows: dict[str, Any], now: datetime) -> dict[str, Any]:
    """What the week's stores hold for the league, made up over its first answer: an untouchable in the squad, a
    watched player and a move planned for today (a squad player out, one from the market in), its first to-do
    item dismissed as it reads and its second snoozed past now."""
    squad = where.players
    owned = set(squad)
    # Players whose drawers read from the cache alone, so neither server reaches for FPL.
    market = [
        str(e["id"])
        for e in (rows.get("bootstrap") or {}).get("elements") or []
        if str(e.get("id")) not in owned and f"player_summary_{e.get('id')}" in rows
    ]
    if not squad or not market:
        return {}
    actions = answered[0]["body"].get("actions") or []
    states = {}
    if actions:
        first = actions[0]
        states[first["key"]] = ItemState(key=first["key"], dismissed_as=first["fingerprint"])
    if len(actions) > 1:
        states[actions[1]["key"]] = ItemState(key=actions[1]["key"], snoozed_until=now + timedelta(days=1))
    plan = PlannedMove(
        move_id="0123456789ab", day=now.date(), drop_id=squad[-1], drop_name="", add_id=market[0], add_name=""
    )
    return {
        f"untouchables:{KEY}:squad:{MINE}": [squad[0]],
        f"watchlist:{KEY}:{where.league}": [market[1] if len(market) > 1 else market[0]],
        f"plans:{KEY}:{where.league}": [plan.model_dump(mode="json", exclude={"void", "done"})],
        f"items:{KEY}:{where.league}": {key: state.model_dump(mode="json") for key, state in states.items()},
    }


def moves_stores(where: Where, answered: list[dict[str, Any]], rows: dict[str, Any], now: datetime) -> dict[str, Any]:
    """The league's moves made and planned, made up: a transfer made last gameweek, a pending one, and plans due, done
    by the rosters, undone by them, and to come."""
    squad = where.players
    owned = set(squad)
    market = [
        str(e["id"]) for e in (rows.get("bootstrap") or {}).get("elements") or [] if str(e.get("id")) not in owned
    ]
    if len(squad) < 2 or not market:
        return {}

    def made(key: str, into: str, out: str, at: datetime | None, week: int | None) -> dict[str, Any]:
        return LoggedMove(
            key=key,
            kind="transfer",
            title=f"Transfer in {into} for {out}",
            reason="Made up.",
            into=[MovedPlayer(player_id=into, name="")],
            out=[MovedPlayer(player_id=out, name=f"Player {out}")],
            suggested_at=now - timedelta(days=9),
            made_at=at,
            week=week,
        ).model_dump(mode="json")

    def planned(move_id: str, day: timedelta, drop: str, add: str) -> dict[str, Any]:
        move = PlannedMove(move_id=move_id, day=(now + day).date(), drop_id=drop, drop_name="", add_id=add, add_name="")
        return move.model_dump(mode="json", exclude={"void", "done"})

    return {
        f"moves:{KEY}:{where.league}": [
            made(
                f"transfer:{squad[0]}:{market[0]}", squad[0], market[0], now - timedelta(days=8), max(1, where.current)
            ),
            made(f"plan:done{squad[1]}", squad[1], market[0], now - timedelta(days=2), None),
            made(f"transfer:{market[0]}:{squad[1]}", market[0], squad[1], None, None),
        ],
        f"plans:{KEY}:{where.league}": [
            planned("due000000000", timedelta(0), squad[-1], market[0]),
            planned("gone00000000", timedelta(0), "999999", market[0]),
            planned("held00000000", timedelta(days=1), squad[-1], squad[0]),
            planned(f"done{squad[1]}", timedelta(days=-3), squad[-1], market[0]),
            planned("later0000000", timedelta(days=9), squad[-1], market[0]),
        ],
    }


SEEDS: dict[str, Callable[[Where, list[dict[str, Any]], dict[str, Any], datetime], dict[str, Any]]] = {
    "week": week_stores,
    "moves": moves_stores,
    "luck": luck_stores,
    "marks": marks_stores,
}
"""Rows a set's stores hold, made up over its first answer, before it is recorded: the store reads it exercises."""


def cases(where: Where, names: Sequence[str] = tuple(SETS)) -> list[Case]:
    """Every case of the sets `names`."""
    return [case for name in names for case in SETS[name](where)]


def squad_players(rows: dict[str, Any], entry_id: int) -> list[str]:
    """The players in the entry's latest picks, by element id: who a drawer is opened on."""
    prefix = f"picks_{entry_id}_"
    weeks = sorted((int(key.removeprefix(prefix)) for key in rows if key.startswith(prefix)), reverse=True)
    picks = (rows[f"{prefix}{weeks[0]}"].get("picks") or []) if weeks else []
    return [str(pick["element"]) for pick in picks if pick.get("element") is not None]


# ── the caches, as rows ────────────────────────────────────────────────


def read_rows(directory: Path) -> dict[str, Any]:
    """Every value a cache directory's database holds, by key, read without opening it to write."""
    database = directory / "cache.sqlite3"
    if not database.exists():
        return {}
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as db:
        # A database nothing was ever written to has no table at all.
        if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'entries'").fetchone() is None:
            return {}
        rows = db.execute("SELECT key, value FROM entries").fetchall()
    return {key: json.loads(zlib.decompress(blob)) for key, blob in rows}


def copy_cache(source: Path, target: Path) -> None:
    """A copy of a cache directory's database taken while the app may be writing it, through SQLite's backup."""
    target.mkdir(parents=True, exist_ok=True)
    database = source / "cache.sqlite3"
    if not database.exists():
        return
    with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as src, sqlite3.connect(target / "cache.sqlite3") as dst:
        src.backup(dst)


def write_cache(directory: Path, rows: dict[str, Any], now: datetime) -> None:
    """`rows` as the Python app writes a cache, each stored `now`, folded out of WAL into one file to commit."""
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir(parents=True)
    cache, database = bootstrap.cache_of_its_own(directory)
    for key, value in rows.items():
        cache.set(key, value, now=now)
    del cache
    gc.collect()
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("VACUUM")


# ── disguising ────────────────────────────────────────────────────────


@dataclass
class StandIns:
    """Each real entry and league id in the league, and the stand-in it reads as."""

    entries: dict[int, int]
    leagues: dict[int, int]

    def name(self, entry: int) -> str:
        return NAMES[(self.entries[entry] - MINE) % len(NAMES)]

    def manager(self, entry: int) -> str:
        return f"Manager {self.entries[entry]}"


def members(rows: dict[str, Any], entry_id: int, league_id: int) -> tuple[bool, list[int]]:
    """Whether the league is head-to-head, and its members, from its table."""
    entry = rows.get(f"entry_{entry_id}") or {}
    for kind in ("classic", "h2h"):
        if any(lg.get("id") == league_id for lg in (entry.get("leagues") or {}).get(kind) or []):
            table = rows.get(f"standings_leagues-{kind}_{league_id}")
            if table is None:
                raise RecordError(f"Nothing cached for league {league_id}'s table: open the league in the app first.")
            results = (table.get("standings") or {}).get("results") or []
            return kind == "h2h", [int(row["entry"]) for row in results if row.get("entry")]
    raise RecordError(f"League {league_id} is none of entry {entry_id}'s.")


def stand_ins(rows: dict[str, Any], entry_id: int, league_id: int) -> StandIns:
    """Stand-ins for the entry, everyone in its league, and every league it is in."""
    _, found = members(rows, entry_id, league_id)
    others = [entry for entry in found if entry != entry_id]
    entries = {entry_id: MINE} | {real: MINE + 1 + i for i, real in enumerate(others)}
    leagues = {league_id: LEAGUE}
    entry = rows[f"entry_{entry_id}"]
    for kind in ("classic", "h2h"):
        for lg in (entry.get("leagues") or {}).get(kind) or []:
            if lg.get("id") is not None and lg["id"] not in leagues:
                leagues[lg["id"]] = LEAGUE + len(leagues)
    return StandIns(entries=entries, leagues=leagues)


def _entry(value: dict[str, Any], ids: StandIns, real: int) -> dict[str, Any]:
    def league(lg: dict[str, Any]) -> dict[str, Any]:
        # A place in one of the game's own leagues (Overall, a country) would find the entry: only an invitational
        # league's is kept, which is what a league's standing reads.
        private = lg.get("league_type") == "x"
        return {
            "id": ids.leagues[lg["id"]],
            "name": "The league" if ids.leagues[lg["id"]] == LEAGUE else f"Another league {ids.leagues[lg['id']]}",
            "entry_rank": lg.get("entry_rank") if private else 0,
            "rank_count": lg.get("rank_count") if private else None,
            "league_type": lg.get("league_type"),
        }

    leagues = value.get("leagues") or {}
    return {
        "id": ids.entries[real],
        "name": ids.name(real),
        "player_first_name": "Manager",
        "player_last_name": str(ids.entries[real]),
        "summary_overall_points": value.get("summary_overall_points"),
        "summary_overall_rank": OVERALL_RANK,
        "current_event": value.get("current_event"),
        "leagues": {
            kind: [league(lg) for lg in leagues.get(kind) or [] if lg.get("id") is not None]
            for kind in ("classic", "h2h")
        },
    }


def _table(value: dict[str, Any], ids: StandIns) -> dict[str, Any]:
    kept = ("rank", "total", "matches_played", "matches_won", "matches_drawn", "matches_lost", "points_for")
    results = (value.get("standings") or {}).get("results") or []
    return {
        "standings": {
            "results": [
                {
                    "entry": ids.entries[row["entry"]],
                    "entry_name": ids.name(row["entry"]),
                    "player_name": ids.manager(row["entry"]),
                    **{k: row.get(k) for k in kept},
                }
                for row in results
                if row.get("entry") in ids.entries
            ]
        }
    }


def _ties(value: dict[str, Any], ids: StandIns) -> dict[str, Any]:
    def tie(match: dict[str, Any]) -> dict[str, Any] | None:
        out: dict[str, Any] = {"event": match.get("event")}
        for side in ("1", "2"):
            real = match.get(f"entry_{side}_entry")
            if real is not None and real not in ids.entries:
                return None
            out[f"entry_{side}_entry"] = ids.entries.get(real) if real is not None else None
            out[f"entry_{side}_name"] = ids.name(real) if real is not None else None
            out[f"entry_{side}_points"] = match.get(f"entry_{side}_points")
        return out

    return {"results": [found for match in value.get("results") or [] if (found := tie(match)) is not None]}


def _history(value: dict[str, Any]) -> dict[str, Any]:
    fields = ("event", "points", "event_transfers", "event_transfers_cost")
    return {
        "current": [{k: row.get(k) for k in fields} for row in value.get("current") or []],
        "chips": [{k: chip.get(k) for k in ("name", "event")} for chip in value.get("chips") or []],
    }


def _picks(value: dict[str, Any]) -> dict[str, Any]:
    """A gameweek's picks without the ranks and totals beside them, which would find the entry."""
    history = value.get("entry_history") or {}
    return {
        "picks": [
            {k: pick.get(k) for k in ("element", "position", "multiplier", "is_captain", "is_vice_captain")}
            for pick in value.get("picks") or []
        ],
        "entry_history": {
            k: history.get(k) for k in ("bank", "value", "event_transfers", "event_transfers_cost", "points_on_bench")
        },
        "active_chip": value.get("active_chip"),
        "automatic_subs": [
            {k: sub.get(k) for k in ("element_in", "element_out")} for sub in value.get("automatic_subs") or []
        ],
    }


def _transfers(value: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """A manager's transfers without the entry they name."""
    fields = ("element_in", "element_in_cost", "element_out", "event", "time")
    return [{k: row.get(k) for k in fields} for row in value or []]


ELEMENT_FIELDS = (
    *("id", "code", "web_name", "first_name", "second_name", "team", "element_type", "status", "news", "news_added"),
    *("now_cost", "cost_change_start", "cost_change_event", "ep_next", "ep_this", "form", "points_per_game"),
    *("total_points", "selected_by_percent", "chance_of_playing_next_round", "minutes", "starts", "goals_scored"),
    *("assists", "clean_sheets", "goals_conceded", "saves", "bonus", "bps", "yellow_cards", "red_cards"),
    *("penalties_order", "corners_and_indirect_freekicks_order", "direct_freekicks_order"),
    *("transfers_in_event", "transfers_out_event", "expected_goals", "expected_assists"),
    *("expected_goal_involvements", "expected_goals_conceded", "ict_index", "defensive_contribution"),
    *("defensive_contribution_per_90", "price_change_percent", "price_change_projections", "price_change_locked_until"),
)
"""What the client reads of a player in the bootstrap (`FPLClient.get_players`)."""


def _bootstrap(value: dict[str, Any]) -> dict[str, Any]:
    """The bootstrap cut to what the client reads: the clubs, the gameweeks, the chips and each player's fields."""
    return {
        "teams": value.get("teams"),
        "events": value.get("events"),
        "chips": value.get("chips"),
        "elements": [{k: e[k] for k in ELEMENT_FIELDS if k in e} for e in value.get("elements") or []],
    }


def _live(value: dict[str, Any] | None) -> dict[str, Any]:
    """A live feed cut to what the client reads of it, as the results it keeps are: a few numbers a player."""
    stats = ("total_points", "minutes", "bonus", "expected_goal_involvements", "starts")
    return {
        "elements": [
            {
                "id": element.get("id"),
                "stats": {k: (element.get("stats") or {}).get(k) for k in stats},
                "explain": [
                    {"stats": [s for s in match.get("stats") or [] if s.get("identifier") == "defensive_contribution"]}
                    for match in element.get("explain") or []
                ],
            }
            for element in (value or {}).get("elements") or []
        ]
    }


def _number_after(key: str, prefix: str) -> list[int]:
    return [int(part) for part in key.removeprefix(prefix).split("_")]


def disguise(rows: dict[str, Any], ids: StandIns) -> dict[str, Any]:
    """`rows` with every entry and league id a stand-in and every name a made-up one; anything naming an entry or
    a league outside `ids` is left out, and the game's public data (players, fixtures, scores) kept as it is."""
    kept: dict[str, Any] = {}
    for key, value in rows.items():
        if key.startswith("live_"):
            kept[key] = _live(value)
        elif key == "bootstrap":
            kept[key] = _bootstrap(value)
        elif key.startswith(("fixtures_", "results_", "player_summary_")):
            kept[key] = value
        elif key.startswith("entry_"):
            (real,) = _number_after(key, "entry_")
            if real in ids.entries:
                kept[f"entry_{ids.entries[real]}"] = _entry(value, ids, real)
        elif key.startswith("standings_"):
            kind, _, league = key.removeprefix("standings_").rpartition("_")
            if int(league) in ids.leagues:
                kept[f"standings_{kind}_{ids.leagues[int(league)]}"] = _table(value, ids)
        elif key.startswith("h2h_season_"):
            (league,) = _number_after(key, "h2h_season_")
            if league in ids.leagues:
                kept[f"h2h_season_{ids.leagues[league]}"] = _ties(value, ids)
        elif key.startswith("h2h_"):
            league, week = _number_after(key, "h2h_")
            if league in ids.leagues:
                kept[f"h2h_{ids.leagues[league]}_{week}"] = _ties(value, ids)
        elif key.startswith("picks_"):
            real, week = _number_after(key, "picks_")
            if real in ids.entries:
                kept[f"picks_{ids.entries[real]}_{week}"] = _picks(value)
        elif key.startswith("history_"):
            (real,) = _number_after(key, "history_")
            if real in ids.entries:
                kept[f"history_{ids.entries[real]}"] = _history(value)
        elif key.startswith("transfers_"):
            (real,) = _number_after(key, "transfers_")
            if real in ids.entries:
                kept[f"transfers_{ids.entries[real]}"] = _transfers(value)
    return kept


# ── replaying the Python app ──────────────────────────────────────────


def _settings(fpl: Path, items: Path, scratch: Path, entry_id: int) -> AppSettings:
    """Settings reading `fpl` and `items`, everything else the wiring keeps in scratch, no model."""
    return AppSettings(
        _env_file=None,
        fpl_entry_id=entry_id,
        fpl_cache_dir=str(fpl),
        item_state_dir=str(items),
        answer_cache_dir=str(scratch / "answers"),
        yahoo_cache_dir=str(scratch / "yahoo"),
        sleeper_cache_dir=str(scratch / "sleeper"),
        espn_cache_dir=str(scratch / "espn"),
        yahoo_token_file=str(scratch / ".yahoofantasy"),
        google_api_key=None,
        groq_api_key=None,
        openrouter_api_key=None,
    )


@contextmanager
def unreachable() -> Iterator[None]:
    """No network, and a request that fails is not tried again: there is nothing to wait for offline."""
    once = replace(bootstrap._retry(), attempts=1, min_wait=0, max_wait=0)
    with offline(), patch.object(bootstrap, "_retry", return_value=once):
        yield


@contextmanager
def reading() -> Iterator[set[str]]:
    """Every key looked up, in any cache, while inside: the rows a replay needs, and no others."""
    read: set[str] = set()
    with tempfile.TemporaryDirectory() as directory:
        cache_class = type(bootstrap.cache_of_its_own(Path(directory))[0])
    original: Callable[..., Any] = cache_class.lookup

    def lookup(cache: Any, key: str, ttl: timedelta, now: datetime | None = None) -> Any:
        read.add(key)
        return original(cache, key, ttl, now)

    with patch.object(cache_class, "lookup", autospec=True, side_effect=lookup):
        yield read


def answer(settings_: AppSettings, scratch: Path, found: list[Case]) -> list[dict[str, Any]]:
    """Each case's answer from the Python app under `settings_`: its status and body."""
    app = create_app(bootstrap.wiring(settings_, env=scratch / ".env"))
    answers = []
    with TestClient(app) as client:
        for case in found:
            response = client.get(case.v1, params=case.query if case.v1_query is None else case.v1_query)
            answers.append(
                {
                    "endpoint": case.endpoint,
                    "path": case.v2,
                    "query": case.query,
                    "status": response.status_code,
                    "body": response.json(),
                }
            )
    return answers


def record(
    source: Path,
    items: Path,
    entry_id: int,
    league_id: int | None,
    out: Path,
    now: datetime,
    *,
    online: bool = True,
    names: Sequence[str] = tuple(SETS),
) -> dict[str, dict[str, Any]]:
    """Warm, disguise and replay every FPL read of the sets `names`, writing each set's fixture caches and answers
    under `out/<name>/`."""
    # Windows keeps a file open while the app's connections to it live: whatever is left is removed with the folder later.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch_dir:
        scratch = Path(scratch_dir)
        real_fpl, real_items = scratch / "real" / "fpl", scratch / "real" / "items"
        # As stored, each row at the time it was: whatever has gone stale is read again online, into the copy.
        copy_cache(source, real_fpl)
        write_cache(real_items, {k: v for k, v in read_rows(items).items() if k.startswith(XP_PREFIX)}, now)
        rows = read_rows(real_fpl)
        entry = rows.get(f"entry_{entry_id}")
        if entry is None:
            raise RecordError(f"Nothing cached for entry {entry_id}: open the app's FPL league first, then record.")
        league_id = league_id or next(
            (
                lg["id"]
                for kind in ("h2h", "classic")
                for lg in (entry.get("leagues") or {}).get(kind) or []
                if lg.get("league_type") == "x"
            ),
            None,
        )
        if league_id is None:
            raise RecordError(f"Entry {entry_id} is in no private league.")
        _, found = members(rows, entry_id, league_id)
        theirs = next((member for member in found if member != entry_id), None)
        players = squad_players(rows, entry_id)
        current = next((e["id"] for e in (rows.get("bootstrap") or {}).get("events") or [] if e.get("is_current")), 1)
        if online:
            # Into the copy: whatever the cache holds past its TTL is read again, and nothing real is written.
            real = Where(str(league_id), str(theirs) if theirs else None, players, current)
            answer(_settings(real_fpl, real_items, scratch, entry_id), scratch, cases(real, names))
        ids = stand_ins(read_rows(real_fpl), entry_id, league_id)
        disguised = scratch / "disguised"
        write_cache(disguised / "fpl", disguise(read_rows(real_fpl), ids), now)
        write_cache(disguised / "items", read_rows(real_items), now)
        where = Where(str(LEAGUE), str(ids.entries[theirs]) if theirs is not None else None, players, current)
        goldens: dict[str, dict[str, Any]] = {}
        for name in names:
            replayed = SETS[name](where)
            fixture = out / name
            if name in SEEDS:
                with unreachable(), time_machine.travel(now, tick=False):
                    first = answer(
                        _settings(disguised / "fpl", disguised / "items", scratch / name / "seed", MINE),
                        scratch,
                        replayed,
                    )
                seeded = SEEDS[name](where, first, read_rows(disguised / "fpl"), now)
                write_cache(disguised / "items", {**read_rows(disguised / "items"), **seeded}, now)
            with unreachable(), time_machine.travel(now, tick=False), reading() as read:
                answers = answer(
                    _settings(disguised / "fpl", disguised / "items", scratch / name / "first", MINE), scratch, replayed
                )
            for cache in ("fpl", "items"):
                write_cache(fixture / cache, {k: v for k, v in read_rows(disguised / cache).items() if k in read}, now)
            with unreachable(), time_machine.travel(now, tick=False):
                again = answer(
                    _settings(fixture / "fpl", fixture / "items", scratch / name / "again", MINE), scratch, replayed
                )
            if again != answers:
                raise RecordError(
                    f"The {name} fixture alone does not answer as the whole cache did: a read went uncounted."
                )
            golden = {"recorded_at": now.isoformat(), "entry_id": MINE, "cases": answers}
            (fixture / "golden.json").write_text(
                json.dumps(golden, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            goldens[name] = golden
    return goldens


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--league", type=int, help="The league to record; the entry's first private one by default.")
    parser.add_argument("--offline", action="store_true", help="Record from the cache as it is, fetching nothing.")
    parser.add_argument("--source", type=Path, default=ROOT, help="The checkout whose .env and caches to read.")
    parser.add_argument(
        "--set", action="append", choices=sorted(SETS), help="A set of cases to record; every set by default."
    )
    args = parser.parse_args(argv)
    source = args.source.resolve()
    real = AppSettings(_env_file=source / ".env")
    if real.fpl_entry_id is None:
        print("FPL_ENTRY_ID is not set: there is no entry to record.")
        return 1

    def within(directory: str) -> Path:
        return Path(directory) if Path(directory).is_absolute() else source / directory

    # To the millisecond: the TypeScript server's clock holds no finer.
    instant = datetime.now(UTC)
    now = instant.replace(microsecond=instant.microsecond // 1000 * 1000)
    try:
        goldens = record(
            within(real.fpl_cache_dir),
            within(real.item_state_dir),
            real.fpl_entry_id,
            args.league,
            FIXTURE,
            now,
            online=not args.offline,
            names=args.set or tuple(SETS),
        )
    except RecordError as e:
        print(e)
        return 1
    for name, golden in goldens.items():
        print(f"Recorded {len(golden['cases'])} answers to {(FIXTURE / name).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
