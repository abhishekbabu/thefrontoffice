"""Tests for the browser capture: what it plans, what it stores, and the reader served from it.

A sweep here does what the bookmark does — plan, fetch, hand over, plan again
until nothing is new — against a dict standing in for Yahoo, so the round trip
runs through the real reader and the real parser.
"""

import re
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from support.yahoo import (
    averaged_xml,
    league_players_xml,
    league_standings_xml,
    league_xml,
    leagues_xml,
    players_xml,
    roster_xml,
    rostered_xml,
    scoreboard_xml,
    standings_xml,
    team_xml,
    teams_xml,
)

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.capture import (
    ASKED,
    CAPTURE_TTL,
    SYNCED,
    YahooCapture,
    YahooGame,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.client import Parsed, YahooClient
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooCaptureMissingError
from thefrontoffice.adapters.outbound.platforms.yahoo.session import SessionState
from thefrontoffice.adapters.outbound.platforms.yahoo.types import Average, Timeframe, YahooLeague
from thefrontoffice.domain.errors import InvalidRequestError
from thefrontoffice.domain.models import Capture, CapturedResponse, CaptureReceipt

SEASON = 2026
WIRE = {Timeframe.SEASON: 50, Timeframe.LAST_WEEK: 25}
GAME = YahooGame(code="nba", season=lambda: SEASON, available=WIRE, leaders={"PTS": "12", "BLK": "18"}, per_stat=5)
KEY = "466.l.1"
LEAGUE = YahooLeague(league_key=KEY, name="Hoops", current_week=2, start_week=1, end_week=3)
LIST = paths.leagues("nba", SEASON).path

YAHOO = {
    LIST: leagues_xml(league_xml(KEY, "Hoops", current=2, start=1, end=3)),
    paths.settings(KEY).path: "<fantasy_content><league><settings/></league></fantasy_content>",
    paths.teams(KEY).path: teams_xml(team_xml("t1", "Mine", mine=True), team_xml("t2", "Theirs")),
    paths.standings(KEY).path: league_standings_xml(
        team_xml("t1", "Mine", mine=True, standings=standings_xml(2, 1, 1, 0, "10")),
        team_xml("t2", "Theirs", standings=standings_xml(1, 2, 0, 0, "12")),
    ),
    paths.transactions(KEY).path: "<fantasy_content><league><transactions/></league></fantasy_content>",
    **{
        read.path: "<fantasy_content><league><transactions/></league></fantasy_content>"
        for read in paths.pending(KEY, "t1")
    },
    **dict(
        zip(
            [read.path for read in paths.available(KEY, 50)],
            [players_xml("Free Agent", "Waiver Wire"), players_xml("Deep Bench", first=50)],
            strict=True,
        )
    ),
    paths.available(KEY, 25, Timeframe.LAST_WEEK)[0].path: players_xml("Hot Hand", first=100),
    **{
        read.path: players_xml("Shot Blocker", first=200)
        for read in paths.leaders(KEY, GAME.leaders, GAME.per_stat).values()
    },
    **{paths.scoreboard(KEY, week).path: scoreboard_xml(start=f"2026-01-0{week}") for week in (1, 2, 3)},
    paths.roster("t1").path: roster_xml(rostered_xml("My Center", "C")),
    paths.roster("t2").path: roster_xml(rostered_xml("Their Guard", "PG", status="GTD")),
    **{paths.roster_averages(team, paths.RECENT_AVERAGE).path: roster_xml() for team in ("t1", "t2")},
    **{paths.roster_totals(team).path: roster_xml() for team in ("t1", "t2")},
    paths.draft(KEY).path: "<fantasy_content><league><draft_results/></league></fantasy_content>",
    **{read.path: league_players_xml() for read in paths.signals(KEY, [["466.p.9"], ["466.p.11"]])},
    paths.played_roster("t1", 1).path: roster_xml(rostered_xml("Then Center", "C", stats={"12": "80"})),
    paths.played_roster("t2", 1).path: roster_xml(rostered_xml("Then Guard", "PG", stats={"12": "-"})),
}
"""What Yahoo answers each path a sweep asks for."""


def _capture(tmp_path: Path, *, active: bool = True) -> YahooCapture:
    return YahooCapture(DiskCache(tmp_path / "cache"), games=(GAME,), active=active)


def _hand_over(capture: YahooCapture, *responses: CapturedResponse, profile: int = 200) -> CaptureReceipt:
    return capture.ingest(
        Capture(profile=CapturedResponse(path=paths.PROFILE, status=profile, body="<x/>"), responses=list(responses))
    )


def _answer(path: str, yahoo: dict[str, str]) -> CapturedResponse:
    return CapturedResponse(path=path, status=200 if path in yahoo else 404, body=yahoo.get(path, ""))


def _sweep(capture: YahooCapture, yahoo: dict[str, str] = YAHOO) -> list[str]:
    """Every path fetched by a sweep the way the bookmark runs one."""
    fetched: list[str] = []
    keys: list[str] = []
    for _ in range(6):
        todo = [step for step in capture.plan(keys).steps if step.path not in fetched]
        if not todo:
            break
        fetched += [step.path for step in todo]
        _hand_over(capture, *(_answer(step.path, yahoo) for step in todo))
        found = "".join(yahoo.get(step.path, "") for step in todo if not step.league)
        keys = sorted(set(keys) | set(re.findall(r"\d+\.l\.\d+", found)))
    return fetched


def test_a_refresh_keeps_what_a_sync_stored_since_nothing_else_can_answer_until_the_next(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _sweep(capture)

    assert capture.forget(lambda _: True) == 0
    assert capture.raw(paths.teams(KEY)) == YAHOO[paths.teams(KEY).path]


# ── planning ────────────────────────────────────────────────────────────


def test_the_first_plan_asks_only_for_the_league_lists(tmp_path: Path) -> None:
    plan = _capture(tmp_path).plan([KEY])

    assert [step.path for step in plan.steps] == [LIST]
    assert plan.base.startswith("https://pub-api-ro.fantasysports.yahoo.com/")
    assert plan.probe == paths.PROFILE


def test_a_league_is_planned_from_its_held_list_before_its_teams_are_known(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _hand_over(capture, _answer(LIST, YAHOO))

    steps = capture.plan([KEY]).steps

    assert {step.path for step in steps if step.league == KEY} == {
        paths.settings(KEY).path,
        paths.teams(KEY).path,
        paths.standings(KEY).path,
        paths.transactions(KEY).path,
        paths.draft(KEY).path,
        *(read.path for read in paths.available(KEY, 50)),
        paths.available(KEY, 25, Timeframe.LAST_WEEK)[0].path,
        *(read.path for read in paths.leaders(KEY, GAME.leaders, GAME.per_stat).values()),
        *(paths.scoreboard(KEY, week).path for week in (1, 2, 3)),
    }


def test_a_league_the_list_does_not_name_is_not_planned(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _hand_over(capture, _answer(LIST, YAHOO))

    assert [step.path for step in capture.plan(["466.l.999"]).steps] == [LIST]


def test_a_sweep_fetches_every_teams_roster_and_its_averages_once_the_team_list_is_held(tmp_path: Path) -> None:
    fetched = _sweep(_capture(tmp_path))

    assert sorted(fetched) == sorted(YAHOO)


def _traded(first: str, second: str, at: datetime) -> str:
    """A league's moves holding one trade of `first` from t1 for `second` from t3, made `at`."""
    moved = "".join(
        f"<player><player_key>{key}</player_key><name><full>{key}</full></name><transaction_data><type>trade</type>"
        f"<source_team_key>{source}</source_team_key><destination_team_key>{dest}</destination_team_key>"
        "</transaction_data></player>"
        for key, source, dest in ((first, "t1", "t3"), (second, "t3", "t1"))
    )
    return (
        "<fantasy_content><league><transactions><transaction><type>trade</type><status>successful</status>"
        f"<timestamp>{int(at.timestamp())}</timestamp><players>{moved}</players></transaction></transactions>"
        "</league></fantasy_content>"
    )


def test_the_ranks_pricing_trades_are_planned_for_every_roster_and_trade_and_each_trades_weeks_before_it(
    tmp_path: Path,
) -> None:
    """Week 1 is over before a trade made in week 2: both trading teams' rosters are read as week 1 ended them, and
    each roster's and the trade's standing in the groups the reader asks in."""
    yahoo = {
        **YAHOO,
        paths.transactions(KEY).path: _traded("466.p.9", "466.p.50", datetime(2026, 1, 10, 20, tzinfo=UTC)),
        **{
            paths.scoreboard(KEY, week).path: scoreboard_xml(start=start, end=end)
            for week, (start, end) in {
                1: ("2026-01-01", "2026-01-07"),
                2: ("2026-01-08", "2026-01-14"),
                3: ("2026-01-15", "2026-01-21"),
            }.items()
        },
    }
    capture = _capture(tmp_path)

    fetched = set(_sweep(capture, yahoo))

    groups = paths.signal_groups([["466.p.9"], ["466.p.11"]], [["466.p.9", "466.p.50"]])
    assert {read.path for read in paths.signals(KEY, groups)} <= fetched
    assert paths.played_roster("t3", 1).path in fetched
    assert paths.played_roster("t3", 2).path not in fetched
    assert {paths.draft(KEY).path, paths.roster_totals("t1").path, paths.roster_totals("t2").path} <= fetched


def test_ranks_no_sync_carried_are_asked_for_by_the_next(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _sweep(capture)
    [read] = paths.signals(KEY, [["466.p.77"]])

    capture.raw(read)

    assert read.path in {step.path for step in capture.plan([KEY]).steps}


def test_a_sync_asks_only_for_what_has_gone_stale_since_the_last(tmp_path: Path) -> None:
    """Ten minutes on, only the week being played and your waiting claims have moved: settled and future weeks,
    settings and rosters hold."""
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    earlier = datetime.now(UTC) - timedelta(minutes=10)
    for path, body in YAHOO.items():
        cache.set(path, body, now=earlier)

    planned = {step.path for step in capture.plan([KEY]).steps}

    assert planned == {LIST, paths.scoreboard(KEY, 2).path, *(read.path for read in paths.pending(KEY, "t1"))}


def test_only_your_own_teams_waiting_claims_are_planned(tmp_path: Path) -> None:
    """Yahoo lists a team's waiting moves only to its own manager."""
    fetched = set(_sweep(_capture(tmp_path)))

    assert {read.path for read in paths.pending(KEY, "t1")} <= fetched
    assert not {read.path for read in paths.pending(KEY, "t2")} & fetched


def test_a_sync_still_takes_what_it_was_planned_once_it_has_been_refreshed_meanwhile(tmp_path: Path) -> None:
    """A plan is made before the browser fetches; a copy that turned fresh in between is still the app's to take."""
    capture = _capture(tmp_path)
    _sweep(capture)

    receipt = _hand_over(capture, _answer(paths.settings(KEY).path, YAHOO))

    assert (receipt.stored, receipt.errors) == (1, [])


def test_a_week_played_is_planned_as_both_rosters_of_your_matchup_once_its_scoreboard_is_held(tmp_path: Path) -> None:
    """Week 2 is being played: only week 1's rosters stand as that week ended them."""
    capture = _capture(tmp_path)
    _hand_over(capture, _answer(LIST, YAHOO))
    _hand_over(capture, *(_answer(step.path, YAHOO) for step in capture.plan([KEY]).steps))

    played = [step.path for step in capture.plan([KEY]).steps if ";week=" in step.path and "/stats" in step.path]

    assert played == [paths.played_roster("t1", 1).path, paths.played_roster("t2", 1).path]


NOON = datetime(2026, 1, 14, 12, tzinfo=ZoneInfo("America/Los_Angeles"))
"""Midday on the league's clock, inside week 2."""

WEEKS_BY_DAY = {
    **YAHOO,
    paths.scoreboard(KEY, 1).path: scoreboard_xml(start="2026-01-05", end="2026-01-11"),
    paths.scoreboard(KEY, 2).path: scoreboard_xml(start="2026-01-12", end="2026-01-18"),
}


def test_every_day_of_the_week_being_played_and_the_one_before_is_planned_as_both_rosters_of_your_matchup(
    tmp_path: Path,
) -> None:
    capture = YahooCapture(DiskCache(tmp_path / "cache"), games=(replace(GAME, clock=lambda: NOON),), active=True)
    _hand_over(capture, _answer(LIST, WEEKS_BY_DAY))
    _hand_over(capture, *(_answer(step.path, WEEKS_BY_DAY) for step in capture.plan([KEY]).steps))

    steps = {step.path for step in capture.plan([KEY]).steps if ";date=" in step.path}

    days = [date(2026, 1, 5) + timedelta(days=n) for n in range(14)]
    assert steps == {paths.day_roster(team, day).path for team in ("t1", "t2") for day in days}


def test_a_game_whose_matchup_reads_no_days_plans_none(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _hand_over(capture, _answer(LIST, WEEKS_BY_DAY))
    _hand_over(capture, *(_answer(step.path, WEEKS_BY_DAY) for step in capture.plan([KEY]).steps))

    assert not [step for step in capture.plan([KEY]).steps if ";date=" in step.path]


def test_todays_lines_are_read_from_what_the_sync_carried(tmp_path: Path) -> None:
    today = date(2026, 1, 10)
    capture = YahooCapture(
        DiskCache(tmp_path / "cache"), games=(replace(GAME, clock=lambda: NOON.replace(day=10)),), active=True
    )
    tonight = {
        paths.day_roster("t1", today).path: roster_xml(rostered_xml("My Center", "C", stats={"12": "31"})),
        paths.day_roster("t2", today).path: roster_xml(rostered_xml("Their Guard", "PG", stats={"12": "9"})),
    }
    _sweep(capture, {**YAHOO, **tonight})

    rosters = YahooClient(LEAGUE, parsed=Parsed(), responses=capture).day_rosters(["t1", "t2"], today)

    assert {team: [p.name for p in players] for team, players in rosters.items()} == {
        "t1": ["My Center"],
        "t2": ["Their Guard"],
    }


# ── the reader, served from the capture ─────────────────────────────────


def test_the_reader_reads_everything_it_needs_from_a_sweep(tmp_path: Path) -> None:
    """The plan and the reader name each response alike, so nothing a sweep fetched is missed."""
    capture = _capture(tmp_path)
    _sweep(capture)
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    mine = yahoo.get_user_team()
    matchup = yahoo.get_matchup(mine.team_key)

    assert mine.name == "Mine"
    assert [p.name for p in yahoo.roster("t1")] == ["My Center"]
    assert matchup is not None and matchup.opponent.name == "Theirs"
    assert [p.status for p in matchup.opponent_roster] == ["GTD"]
    assert yahoo.pairing("t1", 3) is not None
    assert {key: [p.name for p in found] for key, found in yahoo.played_rosters(["t1", "t2"], 1).items()} == {
        "t1": ["Then Center"],
        "t2": ["Then Guard"],
    }
    assert [(t.name, t.standing.rank if t.standing else 0) for t in yahoo.standings()] == [("Mine", 2), ("Theirs", 1)]
    assert sorted(yahoo.season("t1", [1, 2, 3])) == [1, 2, 3]
    assert yahoo.settings().categories == []
    assert {sort_type: [p.name for p in found] for sort_type, found in yahoo.fetch_available(WIRE).items()} == {
        Timeframe.SEASON: ["Free Agent", "Waiver Wire", "Deep Bench"],
        Timeframe.LAST_WEEK: ["Hot Hand"],
    }
    assert {name: [p.name for p in found] for name, found in yahoo.fetch_top_by_stat(GAME.leaders, 5).items()} == {
        "PTS": ["Shot Blocker"],
        "BLK": ["Shot Blocker"],
    }
    assert capture.find_leagues("nba", SEASON) == [LEAGUE]


def test_nothing_synced_yet_is_an_error_not_an_empty_league(tmp_path: Path) -> None:
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=_capture(tmp_path))

    with pytest.raises(YahooCaptureMissingError):
        yahoo.teams()
    with pytest.raises(YahooCaptureMissingError):
        _capture(tmp_path).find_leagues("nba", SEASON)


def test_a_read_the_last_sync_did_not_carry_asks_for_the_sync_again_naming_it(tmp_path: Path) -> None:
    """A sync from before the table was planned, say."""
    capture = _capture(tmp_path)
    _sweep(capture, {path: xml for path, xml in YAHOO.items() if path != paths.standings(KEY).path})
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    with pytest.raises(YahooCaptureMissingError, match=re.escape(paths.standings(KEY).path)):
        yahoo.standings()


def test_a_capture_older_than_its_ttl_no_longer_stands_in_for_yahoo(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    cache.set(paths.teams(KEY).path, YAHOO[paths.teams(KEY).path], now=datetime.now(UTC) - CAPTURE_TTL * 2)

    with pytest.raises(YahooCaptureMissingError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=_capture(tmp_path)).teams()


def test_a_player_is_found_by_key_among_every_player_the_league_captured(tmp_path: Path) -> None:
    """A lookup no plan could make is answered from the rosters and pages held, off any roster slot."""
    capture = _capture(tmp_path)
    _sweep(capture)
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)
    guard = yahoo.roster("t2")[0]

    [found] = yahoo.players([guard.player_key, "466.p.unknown"])

    assert (found.name, found.status, found.slot) == ("Their Guard", "GTD", "")


def test_a_player_found_by_key_says_whose_roster_he_is_on(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _sweep(capture)
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)
    guard = yahoo.roster("t2")[0]

    [found] = yahoo.players([guard.player_key])

    assert found.owner == "Theirs"


THEIRS = "<ownership><ownership_type>team</ownership_type><owner_team_name>Theirs</owner_team_name></ownership>"


def _held_copy(
    cache: DiskCache, read: paths.YahooRead, status: str, note: str, *, at: datetime, ownership: str = THEIRS
) -> None:
    """`read`'s own copy as a page fetched it once, from Yahoo itself: the guard with `status`, held by Theirs."""
    guard = (
        "<player><player_key>466.p.11</player_key><name><full>Their Guard</full></name>"
        f"<status>{status}</status><injury_note>{note}</injury_note>{ownership}</player>"
    )
    cache.set(read.path, f"<fantasy_content><league><players>{guard}</players></league></fantasy_content>", now=at)


def test_a_player_ruled_out_in_a_lookup_held_from_long_ago_reads_as_the_latest_roster_has_him(tmp_path: Path) -> None:
    """His own copy is never refreshed by a sync; the roster every sync carries is, and he is back on it healthy."""
    cache = DiskCache(tmp_path / "cache")
    healthy = {**YAHOO, paths.roster("t2").path: roster_xml(rostered_xml("Their Guard", "PG"))}
    by_key, by_name = paths.by_keys(KEY, ["466.p.11"]), paths.search(KEY, "guard")
    for read in (by_key, by_name):
        _held_copy(cache, read, "O", "Heel", at=datetime.now(UTC) - timedelta(days=10))
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture, healthy)
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    [found] = yahoo.players(["466.p.11"])
    [searched] = yahoo.search_players("guard")

    assert (found.status, found.injury_note, found.owner) == ("", "", "Theirs")
    assert (searched.status, searched.injury_note) == ("", "")


RULED_OUT = {"Austin Reaves": "Heel", "OG Anunoby": "Calf", "Aday Mara": "Lower Leg"}
"""Three of one roster whose by-key copies held them out, with a body part, long after each was back."""


def test_every_player_a_lookup_held_out_is_read_as_the_latest_roster_has_him(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    back = {**YAHOO, paths.roster("t1").path: roster_xml(*(rostered_xml(name, "G") for name in RULED_OUT))}
    keys = {name: f"466.p.{len(name)}" for name in RULED_OUT}
    for name, part in RULED_OUT.items():
        out = (
            f"<player><player_key>{keys[name]}</player_key><name><full>{name}</full></name>"
            f"<status>O</status><injury_note>{part}</injury_note></player>"
        )
        held = f"<fantasy_content><league><players>{out}</players></league></fantasy_content>"
        cache.set(paths.by_keys(KEY, [keys[name]]).path, held, now=datetime.now(UTC) - timedelta(days=10))
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture, back)
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    found = {name: yahoo.players([key])[0] for name, key in keys.items()}

    assert {name: (p.status, p.injury_note, p.owner) for name, p in found.items()} == dict.fromkeys(
        RULED_OUT, ("", "", "Mine")
    )


def test_a_lookup_held_since_the_last_sync_says_where_he_stands(tmp_path: Path) -> None:
    """Read live after the sync carried the roster, his own copy is the later word."""
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    _held_copy(cache, paths.by_keys(KEY, ["466.p.11"]), "O", "Ankle", at=datetime.now(UTC) + timedelta(minutes=1))

    [found] = YahooClient(LEAGUE, parsed=Parsed(), responses=capture).players(["466.p.11"])

    assert (found.status, found.injury_note) == ("O", "Ankle")


def test_a_free_agent_held_by_key_since_the_last_sync_is_still_nobodys(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    nobodys = "<ownership><ownership_type>freeagents</ownership_type></ownership>"
    _held_copy(
        cache, paths.by_keys(KEY, ["466.p.11"]), "", "", at=datetime.now(UTC) + timedelta(minutes=1), ownership=nobodys
    )

    [found] = YahooClient(LEAGUE, parsed=Parsed(), responses=capture).players(["466.p.11"])

    assert (found.owner, found.waiver_date) == ("Free agent", None)


def test_averages_no_sync_carried_are_none_rather_than_an_error(tmp_path: Path) -> None:
    """A lookup by key no sync carried lines for: the captures name him, but no line of his."""
    capture = _capture(tmp_path)
    _sweep(capture)

    averages = YahooClient(LEAGUE, parsed=Parsed(), responses=capture).averages(["466.p.11"], (paths.RECENT_AVERAGE,))

    assert averages == {paths.RECENT_AVERAGE: {}}


def test_a_lookup_held_in_a_league_no_sync_lists_is_served_as_held(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    _held_copy(cache, paths.by_keys(KEY, ["466.p.11"]), "O", "Heel", at=datetime.now(UTC))

    [found] = YahooClient(LEAGUE, parsed=Parsed(), responses=YahooCapture(cache, games=(GAME,), active=True)).players(
        ["466.p.11"]
    )

    assert found.status == "O"


def test_a_player_on_a_page_held_from_before_his_roster_reads_as_the_roster_has_him(tmp_path: Path) -> None:
    """A deep page a sync no longer plans is held until it expires; the roster carried since knows better."""
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    page = paths.available(KEY, 50)[0].path
    cache.set(page, players_xml("Their Guard", first=11), now=datetime.now(UTC) - timedelta(days=3))

    [found] = YahooClient(LEAGUE, parsed=Parsed(), responses=capture).players(["466.p.11"])

    assert (found.status, found.owner) == ("GTD", "Theirs")


def test_a_player_found_by_key_keeps_the_day_the_page_said_he_clears_waivers(tmp_path: Path) -> None:
    first_page = paths.available(KEY, 50)[0].path
    waiting = players_xml("Free Agent", "Waiver Wire", waivers={"Waiver Wire": "2026-11-25"})
    capture = _capture(tmp_path)
    _sweep(capture, {**YAHOO, first_page: waiting})
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    found = {p.name: p for p in yahoo.players(["466.p.0", "466.p.1"])}

    assert found["Waiver Wire"].waiver_date == date(2026, 11, 25)
    assert found["Waiver Wire"].owner == "Waivers"
    assert found["Free Agent"].waiver_date is None


def test_a_name_search_matches_part_of_a_name_as_yahoo_does(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _sweep(capture)
    yahoo = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    assert [p.name for p in yahoo.search_players("wire")] == ["Waiver Wire"]
    assert [p.name for p in yahoo.search_players("hand")] == ["Hot Hand"]
    assert yahoo.search_players("nobody") == []


def test_a_lookup_in_a_league_never_synced_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(YahooCaptureMissingError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=_capture(tmp_path)).players(["466.p.1"])


# ── storing ─────────────────────────────────────────────────────────────


def test_only_what_a_plan_asks_for_is_stored(tmp_path: Path) -> None:
    capture = _capture(tmp_path)

    receipt = _hand_over(
        capture,
        _answer(LIST, YAHOO),
        CapturedResponse(path="users;use_login=1/profile/secrets", status=200, body="<x/>"),
        _answer(paths.teams(KEY).path, YAHOO),
    )

    assert receipt.stored == 2  # the list, then the league it names
    assert receipt.leagues == [KEY]
    assert [error.split(":")[0] for error in receipt.errors] == ["users;use_login=1/profile/secrets"]


def test_a_refused_or_unreadable_response_is_reported_and_not_stored(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _hand_over(capture, _answer(LIST, YAHOO))

    receipt = _hand_over(
        capture,
        CapturedResponse(path=paths.teams(KEY).path, status=999, body=""),
        CapturedResponse(path=paths.settings(KEY).path, status=200, body="<not xml"),
    )

    assert (receipt.stored, len(receipt.errors), receipt.leagues) == (0, 2, [])
    with pytest.raises(YahooCaptureMissingError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=capture).teams()


def test_a_sync_fetched_signed_out_is_refused_whole(tmp_path: Path) -> None:
    """Signed out, Yahoo's lists are empty rather than refused; stored, they would read as no leagues."""
    capture = _capture(tmp_path)

    with pytest.raises(InvalidRequestError):
        _hand_over(capture, _answer(LIST, YAHOO), profile=401)

    assert capture.status().synced_at is None


# ── readiness and status ────────────────────────────────────────────────


def test_ready_only_once_a_recent_sync_has_stored_something(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    with pytest.raises(YahooCaptureMissingError):
        capture.ensure_captured()

    _sweep(capture)
    capture.ensure_captured()

    DiskCache(tmp_path / "cache").set(SYNCED, 1, now=datetime.now(UTC) - CAPTURE_TTL - timedelta(days=1))
    with pytest.raises(YahooCaptureMissingError):
        _capture(tmp_path).ensure_captured()


def test_the_status_says_when_it_last_synced_and_which_leagues_it_holds(tmp_path: Path) -> None:
    capture = _capture(tmp_path, active=False)
    never = capture.status()
    assert (never.synced_at, never.leagues) == (None, [])

    before = datetime.now(UTC)
    _sweep(capture)
    status = capture.status()

    assert status.synced_at is not None and status.synced_at >= before
    assert status.leagues == ["Hoops"]


def test_read_with_the_session_cookie_the_status_says_how_that_is_going(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    state = SessionState(cache, "A1=cookie")
    state.refused()
    state.record()

    status = YahooCapture(cache, games=(GAME,), active=False, session=state).status()

    assert status.session is not None and status.session.expired


@pytest.mark.parametrize(
    ("active", "session", "source", "mode"),
    [
        (True, False, "", "browser"),
        (False, True, "", "session"),
        (False, False, "", "oauth"),
        (False, False, "session", "session"),
    ],
)
def test_the_status_names_the_way_in_use_as_the_setting_or_else_the_reading_says(
    tmp_path: Path, active: bool, session: bool, source: str, mode: str
) -> None:
    cache = DiskCache(tmp_path / "cache")
    state = SessionState(cache, "A1=cookie") if session else None

    status = YahooCapture(cache, games=(GAME,), active=active, session=state, source=source).status()

    assert status.mode == mode
    assert mode in {method.mode for method in status.methods}


def test_the_status_offers_renewing_the_session_only_where_it_can(tmp_path: Path) -> None:
    def renewal(renews: bool) -> list[str]:
        status = YahooCapture(DiskCache(tmp_path / "cache"), games=(GAME,), active=False, renews=renews).status()
        return [method.renew for method in status.methods if method.renew]

    assert (renewal(True), renewal(False)) == (["Refresh from Ardia"], [])


def test_a_day_no_sync_carried_is_asked_for_by_the_next_and_read_once_it_has(tmp_path: Path) -> None:
    """A day of a week long gone: the page says to sync, the next sync fetches it, the page after reads it."""
    capture = _capture(tmp_path)
    _sweep(capture)
    gone = paths.day_roster("t1", date(2025, 12, 1))
    client = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    with pytest.raises(YahooCaptureMissingError, match="Run the sync bookmark"):
        client.day_rosters(["t1"], date(2025, 12, 1))

    assert gone.path in {step.path for step in capture.plan([KEY]).steps}
    _hand_over(capture, _answer(gone.path, {gone.path: roster_xml(rostered_xml("Then Center", "C"))}))

    assert [p.name for p in client.day_rosters(["t1"], date(2025, 12, 1))["t1"]] == ["Then Center"]
    assert gone.path not in {step.path for step in capture.plan([KEY]).steps}


def _planned(capture: YahooCapture) -> set[str]:
    return {step.path for step in capture.plan([KEY]).steps}


def test_averages_by_key_held_past_their_ttl_are_refreshed_by_the_next_sync_and_dated_until_then(
    tmp_path: Path,
) -> None:
    """A player's averages are asked for only when his drawer opens, so a sync refreshes them only once asked."""
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    [read] = paths.averages(KEY, ["466.p.11"], Average.SEASON)
    then = datetime.now(UTC) - timedelta(days=10)
    line = league_players_xml(averaged_xml("466.p.11", "average_season", {"12": "15.7"}))
    cache.set(read.path, line, now=then)
    client = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    held = client.averages(["466.p.11"], (Average.SEASON,))[Average.SEASON]["466.p.11"]

    assert (held.stats, held.as_of) == ({"12": "15.7"}, then)
    assert read.path in _planned(capture)

    _hand_over(capture, _answer(read.path, {read.path: line}))
    fresh = client.averages(["466.p.11"], (Average.SEASON,))[Average.SEASON]["466.p.11"]

    assert fresh.as_of is None
    assert read.path not in _planned(capture)


def test_averages_by_key_within_their_ttl_are_not_asked_for_again(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    [read] = paths.averages(KEY, ["466.p.11"], Average.SEASON)
    cache.set(read.path, league_players_xml(averaged_xml("466.p.11", "average_season", {"12": "15.7"})))

    YahooClient(LEAGUE, parsed=Parsed(), responses=capture).averages(["466.p.11"], (Average.SEASON,))

    assert read.path not in _planned(capture)


def test_a_lookup_by_key_held_past_its_ttl_is_asked_for_once_however_often_it_is_read(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    read = paths.by_keys(KEY, ["466.p.11"])
    _held_copy(cache, read, "", "", at=datetime.now(UTC) - timedelta(days=10))
    client = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)

    for _ in range(3):
        client.players(["466.p.11"])

    assert [step.path for step in capture.plan([KEY]).steps].count(read.path) == 1


def test_a_path_asked_for_before_asks_were_dated_is_fetched_while_nothing_holds_it(tmp_path: Path) -> None:
    """The list kept by an earlier version: a bare path, due until a sync carries it."""
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    gone = paths.day_roster("t1", date(2025, 12, 1))
    cache.set(ASKED, [gone.path])

    assert gone.path in _planned(capture)
    _hand_over(capture, _answer(gone.path, {gone.path: roster_xml(rostered_xml("Then Center", "C"))}))
    assert gone.path not in _planned(capture)


def test_what_a_page_asks_of_another_league_is_not_planned_into_this_ones_sync(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    _sweep(capture)

    with pytest.raises(YahooCaptureMissingError):
        capture.raw(paths.day_roster("999.l.9.t.1", date(2025, 12, 1)))

    assert not [step for step in capture.plan([KEY]).steps if "999.l.9" in step.path]


# ── freshness ───────────────────────────────────────────────────────────


def test_read_from_a_capture_a_league_is_as_of_the_last_sync_with_nothing_stale_right_after_it(
    tmp_path: Path,
) -> None:
    capture = _capture(tmp_path)
    _sweep(capture)

    fresh = capture.freshness(KEY)

    assert (fresh.session, fresh.stale) == ("capture", 0)
    assert fresh.as_of is not None and fresh.as_of == fresh.synced_at == capture.status().synced_at


def test_a_lookup_held_past_its_trust_window_counts_as_stale_until_a_sync_carries_it(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    [read] = paths.averages(KEY, ["466.p.11"], Average.SEASON)
    line = league_players_xml(averaged_xml("466.p.11", "average_season", {"12": "15.7"}))
    cache.set(read.path, line, now=datetime.now(UTC) - timedelta(days=10))
    YahooClient(LEAGUE, parsed=Parsed(), responses=capture).averages(["466.p.11"], (Average.SEASON,))

    assert capture.freshness(KEY).stale == 1
    _hand_over(capture, _answer(read.path, {read.path: line}))
    assert capture.freshness(KEY).stale == 0


def _roster_aged(
    tmp_path: Path, age: timedelta, *, sync_every: timedelta | None = None
) -> tuple[YahooCapture, DiskCache]:
    """A league just synced, with team t1's roster then aged `age`."""
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True, sync_every=sync_every)
    _sweep(capture)
    roster = paths.roster("t1")
    cache.set(roster.path, YAHOO[roster.path], now=datetime.now(UTC) - age)
    return capture, cache


def test_a_roster_past_its_ttl_but_inside_its_trust_window_is_not_stale(tmp_path: Path) -> None:
    roster = paths.roster("t1")
    assert roster.trust is not None and roster.ttl < roster.trust

    capture, _ = _roster_aged(tmp_path, roster.ttl + timedelta(minutes=1))

    assert capture.freshness(KEY).stale == 0


def test_a_roster_past_its_trust_window_is_stale_and_one_never_held_is_not(tmp_path: Path) -> None:
    roster = paths.roster("t1")
    assert roster.trust is not None

    capture, cache = _roster_aged(tmp_path, roster.trust + timedelta(minutes=1))
    cache.forget(lambda key: key == paths.roster("t2").path)

    assert capture.freshness(KEY).stale == 1


def test_a_read_trusted_for_good_is_never_stale(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    settings = paths.settings(KEY)
    assert settings.trust is None
    cache.set(settings.path, YAHOO[settings.path], now=datetime.now(UTC) - timedelta(days=60))

    assert capture.freshness(KEY).stale == 0


def test_nothing_is_stale_within_the_sync_interval_of_the_last_sync(tmp_path: Path) -> None:
    """A roster past its trust window, which counts once no sync interval covers it, does not right after a sync."""
    roster = paths.roster("t1")
    assert roster.trust is not None
    aged = roster.trust + timedelta(hours=1)

    capture, _ = _roster_aged(tmp_path, aged, sync_every=timedelta(hours=2))
    fresh = capture.freshness(KEY)

    assert (fresh.stale, fresh.stale_reads) == (0, [])


def test_what_is_stale_is_said_by_kind_with_when_the_oldest_was_read(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    now = datetime.now(UTC)
    trust = paths.roster("t1").trust
    assert trust is not None
    for team, hours in (("t1", 5), ("t2", 3)):
        roster = paths.roster(team)
        cache.set(roster.path, YAHOO[roster.path], now=now - trust - timedelta(hours=hours))

    fresh = capture.freshness(KEY)

    [rosters] = fresh.stale_reads
    assert (rosters.what, rosters.count, fresh.stale) == ("rosters", 2, 2)
    assert rosters.since < now - trust - timedelta(hours=4)


def test_a_league_no_sync_lists_has_nothing_stale(tmp_path: Path) -> None:
    assert _capture(tmp_path).freshness("466.l.9").stale == 0


@pytest.mark.parametrize(("refused", "session"), [(False, "ok"), (True, "expired")])
def test_read_with_the_session_cookie_a_league_is_as_of_the_last_read_with_it(
    tmp_path: Path, refused: bool, session: str
) -> None:
    cache = DiskCache(tmp_path / "cache")
    state = SessionState(cache, "A1=cookie")
    if refused:
        state.refused()
    else:
        state.answered()
    state.record()

    fresh = YahooCapture(cache, games=(GAME,), active=False, session=state).freshness(KEY)

    assert fresh.session == session
    assert (fresh.as_of is None) == refused


def test_read_from_yahoos_api_a_league_is_current_now(tmp_path: Path) -> None:
    before = datetime.now(UTC)

    fresh = _capture(tmp_path, active=False).freshness(KEY)

    assert fresh.session == "live" and fresh.as_of is not None and fresh.as_of >= before


# ── dating a line held past its TTL ─────────────────────────────────────


def test_a_rosters_averages_held_past_their_ttl_carry_the_day_they_were_printed(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    read = paths.roster_averages("t1", paths.RECENT_AVERAGE)
    client = YahooClient(LEAGUE, parsed=Parsed(), responses=capture)
    averaged = roster_xml(averaged_xml("466.p.9", "average_last_month", {"12": "20"}))
    cache.set(read.path, averaged)
    fresh = client.roster_averages("t1", paths.RECENT_AVERAGE)
    then = datetime.now(UTC) - read.ttl - timedelta(hours=1)
    cache.set(read.path, averaged, now=then)

    held = client.roster_averages("t1", paths.RECENT_AVERAGE)

    assert (fresh["466.p.9"].as_of, held["466.p.9"].as_of) == (None, then)


def test_a_days_lines_held_past_their_ttl_carry_the_day_they_were_printed(tmp_path: Path) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True)
    _sweep(capture)
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    read = paths.day_roster("t1", today)
    then = datetime.now(UTC) - read.ttl - timedelta(hours=1)
    cache.set(read.path, roster_xml(rostered_xml("My Center", "C", stats={"12": "31"})), now=then)

    [center] = YahooClient(LEAGUE, parsed=Parsed(), responses=capture).day_rosters(["t1"], today)["t1"]

    assert (center.as_of, center.line.as_of) == (then, then)


def test_read_from_a_capture_a_sync_is_due_before_the_first_and_once_the_last_is_older_than_syncs_are_apart(
    tmp_path: Path,
) -> None:
    cache = DiskCache(tmp_path / "cache")
    capture = YahooCapture(cache, games=(GAME,), active=True, sync_every=timedelta(minutes=30))
    never = capture.freshness(KEY).sync_due
    _sweep(capture)
    just = capture.freshness(KEY).sync_due
    cache.set(SYNCED, 1, now=datetime.now(UTC) - timedelta(minutes=31))

    assert (never, just, capture.freshness(KEY).sync_due) == (True, False, True)


def test_read_with_the_session_no_sync_is_ever_due_of_the_person(tmp_path: Path) -> None:
    capture = YahooCapture(DiskCache(tmp_path / "cache"), games=(GAME,), active=False, sync_every=timedelta(1))

    assert capture.freshness(KEY).sync_due is False


THIRD_WEEK = {
    **WEEKS_BY_DAY,
    LIST: leagues_xml(league_xml(KEY, "Hoops", current=3, start=1, end=3)),
    paths.scoreboard(KEY, 3).path: scoreboard_xml(start="2026-01-19", end="2026-01-25"),
}
"""The league in its third week: week 1 is before the two the matchup is read a day at a time over."""


def test_every_day_of_an_earlier_week_is_planned_as_your_own_roster_alone(tmp_path: Path) -> None:
    capture = YahooCapture(
        DiskCache(tmp_path / "cache"), games=(replace(GAME, clock=lambda: NOON + timedelta(days=7)),), active=True
    )
    _hand_over(capture, _answer(LIST, THIRD_WEEK))
    _hand_over(capture, *(_answer(step.path, THIRD_WEEK) for step in capture.plan([KEY]).steps))

    steps = {step.path for step in capture.plan([KEY]).steps if ";date=" in step.path}

    first = {paths.day_roster("t1", date(2026, 1, 5) + timedelta(days=n)).path for n in range(7)}
    assert first <= steps
    assert not {paths.day_roster("t2", date(2026, 1, 5) + timedelta(days=n)).path for n in range(7)} & steps


def test_a_renewed_leagues_last_season_is_planned_a_step_at_a_time_to_what_prices_its_trades(tmp_path: Path) -> None:
    """Last season's league list first, then that league's reads, then both trading teams' rosters before its trade;
    a season further back only once the list naming it is held."""
    past = "465.l.7"
    weeks = {1: ("2025-01-01", "2025-01-07"), 2: ("2025-01-08", "2025-01-14"), 3: ("2025-01-15", "2025-01-21")}
    yahoo = {
        **YAHOO,
        LIST: leagues_xml(league_xml(KEY, "Hoops", current=2, start=1, end=3, renew="465_7")),
        paths.leagues("nba", SEASON - 1).path: leagues_xml(league_xml(past, "Hoops", current=3, start=1, end=3)),
        paths.settings(past).path: "<fantasy_content><league><settings/></league></fantasy_content>",
        paths.teams(past).path: teams_xml(team_xml("t1", "Mine", mine=True), team_xml("t3", "Others")),
        paths.transactions(past).path: _traded("465.p.9", "465.p.50", datetime(2025, 1, 10, 20, tzinfo=UTC)),
        paths.draft(past).path: "<fantasy_content><league><draft_results/></league></fantasy_content>",
        **{paths.scoreboard(past, week).path: scoreboard_xml(start=a, end=b) for week, (a, b) in weeks.items()},
        **{paths.roster_totals(team).path: roster_xml() for team in ("t1", "t3")},
        **{paths.played_roster(team, 1).path: roster_xml() for team in ("t1", "t3")},
    }

    fetched = set(_sweep(_capture(tmp_path), yahoo))

    assert {
        paths.leagues("nba", SEASON - 1).path,
        paths.settings(past).path,
        paths.teams(past).path,
        paths.transactions(past).path,
        paths.draft(past).path,
        *(paths.scoreboard(past, week).path for week in weeks),
        paths.roster_totals("t3").path,
        paths.played_roster("t3", 1).path,
    } <= fetched
    assert paths.played_roster("t3", 2).path not in fetched
    assert paths.leagues("nba", SEASON - 2).path not in fetched  # last season renews nothing


def test_a_league_renewing_none_plans_no_earlier_season(tmp_path: Path) -> None:
    assert paths.leagues("nba", SEASON - 1).path not in set(_sweep(_capture(tmp_path)))


def test_a_points_leagues_trade_plans_every_rosters_last_week_before_it_its_needs_that_day(tmp_path: Path) -> None:
    weeks = {1: ("2026-01-01", "2026-01-07"), 2: ("2026-01-08", "2026-01-14"), 3: ("2026-01-15", "2026-01-21")}
    yahoo = {
        **YAHOO,
        LIST: leagues_xml(league_xml(KEY, "Hoops", current=2, start=1, end=3, scoring="headpoint")),
        paths.transactions(KEY).path: _traded("466.p.9", "466.p.50", datetime(2026, 1, 10, 20, tzinfo=UTC)),
        **{paths.scoreboard(KEY, week).path: scoreboard_xml(start=a, end=b) for week, (a, b) in weeks.items()},
        paths.teams(KEY).path: teams_xml(
            team_xml("t1", "Mine", mine=True), team_xml("t2", "Theirs"), team_xml("t4", "Bystander")
        ),
    }

    fetched = set(_sweep(_capture(tmp_path), yahoo))
    unscored = set(_sweep(_capture(tmp_path / "cats"), {**yahoo, LIST: YAHOO[LIST]}))

    # t4 neither traded nor played you: its roster as week 1 ended is read only for a points league's needs that day.
    assert paths.played_roster("t4", 1).path in fetched
    assert paths.played_roster("t4", 1).path not in unscored


def test_a_points_leagues_later_trade_plans_every_roster_each_week_before_it_its_players_seasons_then(
    tmp_path: Path,
) -> None:
    weeks = {1: ("2026-01-01", "2026-01-07"), 2: ("2026-01-08", "2026-01-14"), 3: ("2026-01-15", "2026-01-21")}
    yahoo = {
        **YAHOO,
        LIST: leagues_xml(league_xml(KEY, "Hoops", current=3, start=1, end=3, scoring="headpoint")),
        paths.transactions(KEY).path: _traded("466.p.9", "466.p.50", datetime(2026, 1, 17, 20, tzinfo=UTC)),
        **{paths.scoreboard(KEY, week).path: scoreboard_xml(start=a, end=b) for week, (a, b) in weeks.items()},
        paths.teams(KEY).path: teams_xml(
            team_xml("t1", "Mine", mine=True), team_xml("t2", "Theirs"), team_xml("t4", "Bystander")
        ),
    }

    fetched = set(_sweep(_capture(tmp_path), yahoo))

    assert {paths.played_roster("t4", 1).path, paths.played_roster("t4", 2).path} <= fetched
    assert paths.played_roster("t4", 3).path not in fetched
