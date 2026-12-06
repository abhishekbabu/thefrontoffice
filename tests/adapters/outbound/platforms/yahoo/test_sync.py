"""Tests for Yahoo brought up to date by the server: the capture's plan, fetched through the session.

Yahoo is a dict, answered through a fetcher that stores what it
fetches as the session reader does, so the plan grows round by round as a sweep's does.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from support.yahoo import league_xml, leagues_xml, roster_xml, rostered_xml, team_xml, teams_xml

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.capture import SYNCED, YahooCapture, YahooGame
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooAPIError, YahooSessionExpiredError
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import YahooRead
from thefrontoffice.adapters.outbound.platforms.yahoo.sync import SessionSync
from thefrontoffice.adapters.outbound.platforms.yahoo.types import Timeframe

EVERY = timedelta(minutes=30)
SEASON = 2026
GAME = YahooGame(code="nba", season=lambda: SEASON, available={Timeframe.SEASON: 25}, leaders={}, per_stat=5)
KEY = "466.l.1"

YAHOO = {
    paths.leagues("nba", SEASON).path: leagues_xml(league_xml(KEY, "Hoops", current=2, start=1, end=3)),
    paths.teams(KEY).path: teams_xml(team_xml("t1", "Mine", mine=True), team_xml("t2", "Theirs")),
    paths.roster("t1").path: roster_xml(rostered_xml("My Center", "C")),
    paths.roster("t2").path: roster_xml(rostered_xml("Their Guard", "PG")),
}
"""What Yahoo answers; every other read the plan asks for fails, as a page Yahoo will not serve does."""


class Fetcher:
    """Yahoo's answers from `yahoo`, stored as fetched; a path it lacks fails as Yahoo would, or `refuse` all."""

    def __init__(self, cache: DiskCache, yahoo: dict[str, str], *, refuse: bool = False) -> None:
        self.cache = cache
        self.yahoo = yahoo
        self.refuse = refuse
        self.fetched: list[str] = []

    def fetch(self, read: YahooRead) -> str:
        self.fetched.append(read.path)
        if self.refuse:
            raise YahooSessionExpiredError()
        if read.path not in self.yahoo:
            raise YahooAPIError(f"no {read.path}")
        self.cache.set(read.path, self.yahoo[read.path])
        return self.yahoo[read.path]


def _sync(tmp_path: Path, **fetcher: bool) -> tuple[SessionSync, Fetcher, DiskCache]:
    cache = DiskCache(tmp_path / "cache")
    fetching = Fetcher(cache, YAHOO, **fetcher)
    return SessionSync(YahooCapture(cache, games=(GAME,), active=False), fetching, every=EVERY), fetching, cache


def test_a_first_sync_fetches_the_league_and_then_what_its_teams_name_each_once(tmp_path: Path) -> None:
    sync, fetching, cache = _sync(tmp_path)

    stored = sync.sync()

    assert paths.roster("t1").path in fetching.fetched
    assert len(fetching.fetched) == len(set(fetching.fetched))
    assert stored == len([path for path in fetching.fetched if path in YAHOO])
    assert cache.lookup(SYNCED, timedelta.max) is not None


@pytest.mark.parametrize(("league", "rosters"), [(KEY, True), ("466.l.999", False)])
def test_a_sync_of_one_league_fetches_the_league_lists_and_that_leagues_reads_alone(
    tmp_path: Path, league: str, rosters: bool
) -> None:
    sync, fetching, _ = _sync(tmp_path)

    sync.sync([league])

    assert paths.leagues("nba", SEASON).path in fetching.fetched
    assert (paths.roster("t1").path in fetching.fetched) is rosters


def test_a_sync_right_after_one_fetches_only_what_yahoo_failed_and_then_what_went_stale(tmp_path: Path) -> None:
    sync, fetching, cache = _sync(tmp_path)
    sync.sync()
    missing = {path for path in fetching.fetched if path not in YAHOO}
    roster = paths.roster("t1")
    cache.set(roster.path, roster_xml(), now=datetime.now(UTC) - roster.ttl - timedelta(minutes=1))
    fetching.fetched.clear()

    sync.sync()

    assert set(fetching.fetched) == missing | {roster.path}


def test_a_refused_session_stops_the_sync(tmp_path: Path) -> None:
    sync, fetching, _ = _sync(tmp_path, refuse=True)

    with pytest.raises(YahooSessionExpiredError):
        sync.sync()

    assert len(fetching.fetched) == 1


def test_a_sync_says_how_often_it_is_due(tmp_path: Path) -> None:
    assert _sync(tmp_path)[0].every == EVERY


def test_the_due_reads_skip_those_held_fresh(tmp_path: Path) -> None:
    sync, _, cache = _sync(tmp_path)
    capture = YahooCapture(cache, games=(GAME,), active=False)
    sync.sync()

    assert paths.teams(KEY).path not in {read.path for read in capture.due()}
