"""Record the Python app's answer to every GET the contract serves, for `@fo/api` to decode.

    uv run python scripts/record_goldens.py [--source DIR] [--per-array N]

Copies the caches and stores the app keeps under `--source` (this checkout by
default; a worktree passes the main one) into scratch, so nothing it reads
writes to them, freezes the clock at the instant it starts, cuts the network,
and asks the app, through its own routes, for every GET of every configured
competition in its first league: the league's pages, a team's, a player's, a
week's. Each answer is written to `packages/api/goldens/<competition>.json`
under the v2 endpoint it backs, with every name and id replaced by a token
(the repository is public): strings by the schema of the answer, so a field's
type, its literals and its shape survive, while what it says does not.
"""

import argparse
import hashlib
import json
import secrets
import shutil
import sqlite3
import sys
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import time_machine
from fastapi.testclient import TestClient
from recording import offline

from thefrontoffice import bootstrap
from thefrontoffice.adapters.inbound.web.api import create_app
from thefrontoffice.config.settings import AppSettings

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "packages" / "api" / "goldens"
DIRS = ("answer_cache_dir", "item_state_dir", "yahoo_cache_dir", "sleeper_cache_dir", "fpl_cache_dir", "espn_cache_dir")
"""Every setting naming a directory the app reads or keeps: all are copied, none is written in place."""
AI = ("google_api_key", "groq_api_key", "openrouter_api_key")
"""Unset while recording: no GET calls a model, and none may."""
REACHABLE = ("api.sleeper.app",)
"""Left reachable while recording: Sleeper's user lookup, which every NFL read starts from, is kept nowhere."""
PER_ARRAY = 6
"""How many items of each list are kept: enough for its shapes, without committing a season of data."""


@dataclass(frozen=True)
class Case:
    """One GET as the contract names it (`group.endpoint`) and the v1 route that answers it."""

    endpoint: str
    path: str
    query: dict[str, Any]


def copy_dir(source: Path, target: Path) -> None:
    """A copy of `source` safe to take while the app runs: each SQLite database through its backup API."""
    if not source.is_dir():
        return
    for path in source.rglob("*"):
        if path.is_dir() or path.suffix in (".sqlite3-wal", ".sqlite3-shm") or path.name.endswith(("-wal", "-shm")):
            continue
        out = target / path.relative_to(source)
        out.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".sqlite3":
            with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as src, sqlite3.connect(out) as dst:
                src.backup(dst)
        else:
            shutil.copy2(path, out)


def scratch_settings(source: Path, scratch: Path) -> AppSettings:
    """The settings `source` runs with, every kept directory a copy under `scratch` and no model."""
    real = AppSettings(_env_file=source / ".env")
    copies: dict[str, Any] = {}
    for field in DIRS:
        target = scratch / field
        configured = Path(getattr(real, field))
        copy_dir(configured if configured.is_absolute() else source / configured, target)
        copies[field] = str(target)
    token = Path(real.yahoo_token_file)
    token = token if token.is_absolute() else source / token
    if token.is_file():
        shutil.copy2(token, scratch / ".yahoofantasy")
    copies["yahoo_token_file"] = str(scratch / ".yahoofantasy")
    return real.model_copy(update=copies | dict.fromkeys(AI))


class Disguise:
    """Replaces what an answer says, keeping what shape it says it in.

    Walks each body beside its OpenAPI schema: a model keeps its field names, a
    literal its value, a date its text and a number itself; every other string
    becomes a token, the same token wherever the same string recurs (so an id
    still finds its player), salted per recording so no token can be reversed.
    """

    def __init__(self, schemas: dict[str, Any], per_array: int):
        self._schemas = schemas
        self._per_array = per_array
        self._salt = secrets.token_bytes(16)

    def token(self, text: str) -> str:
        if text == "":
            return text
        return "t" + hashlib.sha256(self._salt + text.encode()).hexdigest()[:10]

    def __call__(self, value: Any, schema: dict[str, Any]) -> Any:
        if "$ref" in schema:
            return self(value, self._schemas[schema["$ref"].rsplit("/", 1)[1]])
        if "anyOf" in schema:
            if value is None:
                return None
            branches = [branch for branch in schema["anyOf"] if branch.get("type") != "null"]
            return self(value, branches[0]) if len(branches) == 1 else value
        if "enum" in schema or "const" in schema:
            return value
        kind = schema.get("type")
        if kind == "string" and isinstance(value, str):
            return value if schema.get("format") in ("date", "date-time") else self.token(value)
        if kind == "array" and isinstance(value, list):
            return [self(item, schema.get("items", {})) for item in value[: self._per_array]]
        if kind == "object" and isinstance(value, dict):
            properties = schema.get("properties")
            if properties is not None:
                return {key: self(item, properties.get(key, {})) for key, item in value.items()}
            items = schema.get("additionalProperties") or {}
            kept = list(value.items())[: self._per_array]
            return {self.token(key): self(item, items) for key, item in kept}
        return value


def _response_schema(spec: dict[str, Any], path: str, status: int) -> dict[str, Any]:
    """The schema `spec` gives a GET of `path` (a template) answering `status`."""
    responses = spec["paths"][path]["get"]["responses"]
    answer = responses.get(str(status)) or responses.get("200")
    return answer["content"]["application/json"]["schema"]


def _template(spec: dict[str, Any], path: str) -> str:
    """The route template a concrete v1 path matches."""
    parts = path.strip("/").split("/")
    for template in spec["paths"]:
        segments = template.strip("/").split("/")
        if (
            len(segments) == len(parts)
            and all(s == p or (s.startswith("{") and s.endswith("}")) for s, p in zip(segments, parts, strict=True))
            and "get" in spec["paths"][template]
        ):
            return template
    raise KeyError(path)


def league_cases(key: str, league: str, client: TestClient) -> Iterator[Case]:
    """Every GET about one league, its ids found by asking the routes that list them."""
    base = f"/api/competitions/{key}/leagues/{league}"

    def json_of(path: str, **query: Any) -> Any:
        response = client.get(path, params=query)
        return response.json() if response.status_code == 200 else None

    for endpoint, route in (
        ("league.freshness", "freshness"),
        ("league.teams", "teams"),
        ("league.needs", "teams/needs"),
        ("league.managers", "teams/managers"),
        ("league.outlook", "outlook"),
        ("players.trends", "players/trends"),
        ("week.current", "week"),
        ("week.schedule", "grid"),
        ("freeAgents.page", "free-agents"),
        ("season.season", "season"),
        ("season.profile", "season/profile"),
        ("season.luck", "luck"),
        ("season.race", "race"),
        ("season.accuracy", "accuracy"),
        ("season.build", "build"),
        ("season.buys", "build/buy"),
        ("moves.made", "moves"),
        ("moves.suggested", "planner"),
        ("moves.planned", "plans"),
        ("trades.suggested", "trades"),
        ("trades.window", "trades/window"),
        ("trades.made", "trades/log"),
        ("marks.untouchables", "untouchables"),
        ("marks.watchlist", "watchlist"),
        ("judgment.latest", "judgment"),
    ):
        yield Case(endpoint, f"{base}/{route}", {})
    yield Case("league.roster", f"{base}/roster", {})
    yield Case("players.search", f"{base}/players", {"search": "a"})
    teams = json_of(f"{base}/teams") or []
    theirs = [team["team_id"] for team in teams if not team["is_mine"]]
    if theirs:
        yield Case("league.roster", f"{base}/teams/{theirs[0]}/roster", {})
        yield Case("league.outlook", f"{base}/teams/{theirs[0]}/outlook", {})
    roster = json_of(f"{base}/roster") or []
    ids = [card["player_id"] for card in roster if card.get("player_id")]
    if ids:
        detail = json_of(f"{base}/players/{ids[0]}") or {}
        yield Case("players.detail", f"{base}/players/{ids[0]}", {})
        for tab in detail.get("deferred", []):
            yield Case("players.section", f"{base}/players/{ids[0]}/tabs/{tab}", {})
        yield Case("players.compare", f"{base}/compare", {"ids": ids[:2]})
        yield Case("players.shop", f"{base}/trades/shop", {"player_id": ids[0]})
        if theirs:
            other = json_of(f"{base}/teams/{theirs[0]}/roster") or []
            receiving = [card["player_id"] for card in other[:1]]
            offer = {"team_id": theirs[0], "giving_ids": ids[:1], "receiving_ids": receiving}
            yield Case("trades.evaluateOffer", f"{base}/trades/offer", offer)
            yield Case("trades.counters", f"{base}/trades/offer/counters", offer)
    page = json_of(f"{base}/free-agents") or {}
    agents = [card["player_id"] for card in page.get("players", [])[:3]]
    if agents:
        yield Case("freeAgents.calls", f"{base}/free-agents/calls", {"ids": agents})
    week = (json_of(f"{base}/week") or {}).get("week")
    if isinstance(week, int):
        for target in {week, max(week - 1, 1)}:
            yield Case("week.week", f"{base}/weeks/{target}", {})
            yield Case("week.games", f"{base}/weeks/{target}/games", {})
            yield Case("week.day", f"{base}/weeks/{target}/day", {})


def system_cases(platforms: list[str]) -> Iterator[Case]:
    """Every GET that is no league's."""
    yield Case("system.capabilities", "/api/capabilities", {})
    yield Case("system.competitions", "/api/competitions", {})
    yield Case("system.inbox", "/api/inbox", {})
    yield Case("system.pins", "/api/pins", {})
    yield Case("settings.read", "/api/settings", {})
    for platform in platforms:
        for endpoint, route in (
            ("platforms.loginState", "login"),
            ("platforms.syncRun", "sync"),
            ("platforms.captureStatus", "capture"),
            ("platforms.capturePlan", "capture/plan"),
        ):
            yield Case(endpoint, f"/api/platforms/{platform}/{route}", {})


def record(client: TestClient, spec: dict[str, Any], disguise: Disguise, cases: Iterator[Case]) -> list[dict[str, Any]]:
    """Each case's answer, disguised by the schema of its status."""
    answers = []
    for case in cases:
        response = client.get(case.path, params=case.query)
        if "application/json" not in response.headers.get("content-type", ""):
            continue
        try:
            template = _template(spec, case.path)
        except KeyError:
            continue  # a route this app does not serve yet
        schema = _response_schema(spec, template, response.status_code)
        answers.append(
            {
                "endpoint": case.endpoint,
                "status": response.status_code,
                "body": disguise(response.json(), schema),
            }
        )
    return answers


def first_leagues(client: TestClient) -> dict[str, str | None]:
    """Each configured competition's first league, where it lists one.

    Asked online only: some platforms find an account's leagues with a read
    nothing keeps (Sleeper's user lookup), which an offline pass cannot repeat.
    """
    competitions = client.get("/api/competitions").json()
    firsts: dict[str, str | None] = {}
    for entry in (entry for entry in competitions if entry["configured"]):
        listed = client.get(f"/api/competitions/{entry['key']}/leagues")
        firsts[entry["key"]] = listed.json()[0]["league_id"] if listed.status_code == 200 and listed.json() else None
    return firsts


def competition_cases(key: str, league: str | None, client: TestClient) -> list[Case]:
    """One competition's cases: its leagues, and every GET about `league`."""
    cases = [Case("leagues.list", f"/api/competitions/{key}/leagues", {})]
    return cases + list(league_cases(key, league, client)) if league is not None else cases


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=ROOT, help="The checkout whose .env and caches to read.")
    parser.add_argument("--per-array", type=int, default=PER_ARRAY, help="Items kept of each list.")
    args = parser.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        settings = scratch_settings(args.source.resolve(), Path(scratch))
        app = create_app(bootstrap.wiring(settings, env=Path(scratch) / ".env"))
        spec = app.openapi()
        disguise = Disguise(spec["components"]["schemas"], args.per_array)
        with TestClient(app) as client:
            # Online once, into the copies: whatever the caches hold past its TTL is read again.
            firsts = first_leagues(client)
            for key, league in firsts.items():
                for case in competition_cases(key, league, client):
                    client.get(case.path, params=case.query)
            now = datetime.now(UTC)
            with offline(REACHABLE), time_machine.travel(now, tick=False):
                competitions = client.get("/api/competitions").json()
                platforms = sorted({entry["platform"] for entry in competitions if entry["configured"]})
                files = {"system": record(client, spec, disguise, system_cases(platforms))}
                for key, league in firsts.items():
                    files[key] = record(client, spec, disguise, iter(competition_cases(key, league, client)))
    for name, cases in files.items():
        golden = {"recorded_at": now.isoformat(), "cases": cases}
        (OUT / f"{name}.json").write_text(json.dumps(golden, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"{name}: {len(cases)} answers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
