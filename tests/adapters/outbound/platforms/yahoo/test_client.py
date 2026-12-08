"""Tests for YahooClient, the reader of one Yahoo league.

The client builds Yahoo's query strings by hand and walks the XML it gets back,
and reads what it gets back into its own types, so both are ours to get right.
A fake context stands in for the SDK's HTTP and answers in Yahoo's own XML,
which the real parser reads.
"""

import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
import requests
from support.http import NO_WAIT, http_error
from support.yahoo import (
    FakeContext,
    averaged_xml,
    league_players_xml,
    league_standings_xml,
    players_xml,
    roster_xml,
    rostered_xml,
    scoreboard_xml,
    signalled_xml,
    standings_xml,
    team_xml,
    teams_xml,
)

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.client import (
    LiveResponses,
    Parsed,
    YahooClient,
    full_size,
    translate,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import (
    YahooAPIError,
    YahooAuthError,
    YahooLoginRequiredError,
    YahooUnavailableError,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.paths import ScoreboardPace
from thefrontoffice.adapters.outbound.platforms.yahoo.types import (
    Average,
    TeamStanding,
    Timeframe,
    YahooLeague,
    YahooLine,
    YahooPlayer,
    YahooSignals,
)
from thefrontoffice.domain.errors import TeamNotFoundError

STATS = {"PTS": "12", "REB": "15", "BLK": "18"}
"""Three of a sport's stat ids, named the way the caller names them."""


LEAGUE = YahooLeague(league_key="466.l.123", name="My League", current_week=5)


def _client(
    tmp_path: Path,
    response: str = "<fantasy_content/>",
    error: Exception | None = None,
    answers: dict[str, str] | None = None,
    league: YahooLeague = LEAGUE,
) -> tuple[YahooClient, FakeContext]:
    ctx = FakeContext(response, error, answers)
    live = LiveResponses(ctx, cache=DiskCache(tmp_path / "cache"), retry=NO_WAIT)
    return YahooClient(league, parsed=Parsed(), responses=live), ctx


def _stored(tmp_path: Path, path: str, xml: str, age: timedelta) -> None:
    """A response the cache already holds, kept `age` ago."""
    DiskCache(tmp_path / "cache").set(path, xml, now=datetime.now(UTC) - age)


# ── fetch_top_by_stat ───────────────────────────────────────────────────


def test_one_request_per_stat_asked_for_keyed_as_asked(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, players_xml("A B"))

    results = client.fetch_top_by_stat(STATS, per_stat=4)

    assert {name: [p.name for p in players] for name, players in results.items()} == {name: ["A B"] for name in STATS}
    assert {q.split("sort=")[1].split(";")[0] for q in ctx.queries} == set(STATS.values())


def test_asking_for_no_stats_asks_yahoo_nothing(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, players_xml("A B"))

    assert client.fetch_top_by_stat({}) == {}
    assert ctx.requests == []


def test_category_requests_run_concurrently(tmp_path: Path) -> None:
    """Eight independent queries were the dominant latency in a scout run."""
    client, ctx = _client(tmp_path, players_xml("A B"))
    ctx.barrier = threading.Barrier(len(STATS), timeout=5)

    client.fetch_top_by_stat(STATS, per_stat=4)

    assert not ctx.barrier.broken


def test_cached_categories_are_not_refetched(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, players_xml("A B"))
    client.fetch_top_by_stat(STATS, per_stat=4)
    before = len(ctx.requests)
    client.fetch_top_by_stat(STATS, per_stat=4)
    assert len(ctx.requests) == before


def test_an_unparseable_response_raises_and_is_not_kept(tmp_path: Path) -> None:
    """A response we cannot read must neither become an empty category nor be served again."""
    client, ctx = _client(tmp_path, "<not xml")

    with pytest.raises(YahooAPIError):
        client.fetch_top_by_stat(STATS, per_stat=4)

    ctx.response = players_xml("A B")
    assert client.fetch_top_by_stat(STATS, per_stat=4)["PTS"][0].name == "A B"


def test_a_failing_category_fails_them_all(tmp_path: Path) -> None:
    """A category left empty would read as nobody worth adding in it."""
    client, _ = _client(tmp_path, error=http_error(404))
    with pytest.raises(YahooAPIError):
        client.fetch_top_by_stat(STATS, per_stat=4)


# ── fetch_available ─────────────────────────────────────────────────────


AVERAGED = "/stats;type=average_lastmonth"
SEASON_RANK = "players;count=25;status=A;sort=AR;sort_type=season"
WEEK_RANK = "players;count=25;status=A;sort=AR;sort_type=lastweek"


def test_each_ranking_reads_its_pages_in_order_and_a_player_on_two_pages_once(tmp_path: Path) -> None:
    """Pages fetched a moment apart overlap when the order shifts between them."""
    answers = {
        f"{SEASON_RANK};start=25": players_xml("Shifted", "Third", first=1),
        SEASON_RANK: players_xml("First", "Shifted"),
        WEEK_RANK: players_xml("Riser", first=7),
    }
    client, _ = _client(tmp_path, answers=answers)

    wire = client.fetch_available({Timeframe.SEASON: 50, Timeframe.LAST_WEEK: 25})

    assert [p.name for p in wire[Timeframe.SEASON]] == ["First", "Shifted", "Third"]
    assert [p.name for p in wire[Timeframe.LAST_WEEK]] == ["Riser"]


def test_a_ranking_that_runs_out_early_is_shorter_not_a_failure(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, answers={f"{SEASON_RANK};start=25": players_xml(), SEASON_RANK: players_xml("Only")})

    assert [p.name for p in client.fetch_available({Timeframe.SEASON: 50})[Timeframe.SEASON]] == ["Only"]


def test_a_copy_of_the_wire_refreshed_under_the_same_path_is_read_again(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, answers={SEASON_RANK: players_xml("Before")})
    first = client.fetch_available({Timeframe.SEASON: 25})[Timeframe.SEASON]
    first.clear()  # each caller's list is its own

    again = client.fetch_available({Timeframe.SEASON: 25})[Timeframe.SEASON]
    # A sync stores a new copy under the same path; the next reader of the store reads it, not the old parse.
    _stored(
        tmp_path, paths.available(LEAGUE.league_key, 25, Timeframe.SEASON)[0].path, players_xml("After"), timedelta(0)
    )
    refreshed = _client(tmp_path)[0].fetch_available({Timeframe.SEASON: 25})[Timeframe.SEASON]

    assert [p.name for p in again] == ["Before"]
    assert [p.name for p in refreshed] == ["After"]


def test_a_players_response_is_read_once_per_copy_and_the_oldest_copy_goes_first() -> None:
    parsed, reads = Parsed(size=2), []

    def read(name: str) -> Callable[[], list[YahooPlayer]]:
        def run() -> list[YahooPlayer]:
            reads.append(name)
            return [YahooPlayer(player_key=name, name=name, position="C", team="LAL")]

        return run

    at = datetime(2026, 12, 7, tzinfo=UTC)
    a, b, c = (("player list", "", name, at, n) for n, name in enumerate("abc"))
    for key in (a, a, b, a, c, b, a):
        parsed.get(key, read(key[2]))

    # `a` read once while held; `c` pushed out `b`, the least recently asked for, then `b` pushed out `a`.
    assert reads == ["a", "b", "c", "b", "a"]


def test_a_refused_available_list_names_the_missing_permission(tmp_path: Path) -> None:
    """Untranslated, requests' own error escapes as a 500 with nothing to render."""
    client, _ = _client(tmp_path, error=http_error(403))
    with pytest.raises(YahooAuthError):
        client.fetch_available({Timeframe.SEASON: 25})


# ── transient failures ──────────────────────────────────────────────────


def test_yahoo_staying_down_says_to_wait(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, error=http_error(503))

    with pytest.raises(YahooUnavailableError):
        client.fetch_available({Timeframe.SEASON: 25})
    assert len(ctx.requests) == NO_WAIT.attempts


# ── players by key ──────────────────────────────────────────────────────


def test_players_are_looked_up_by_key_across_the_league(tmp_path: Path) -> None:
    """Not a roster read: the drawer opens on free agents and rivals' players too."""
    client, ctx = _client(tmp_path, players_xml("LeBron James"))

    found = client.players(["466.p.0"])

    assert ctx.requests == [("players;player_keys=466.p.0/ownership", "466.l.123")]
    assert [p.name for p in found] == ["LeBron James"]


def _owned_xml(ownership: str) -> str:
    resized = "https://s.yimg.com/iu/api/res/1.2/abc--~C/YXBw/https://s.yimg.com/xe/i/us/sp/v/nba_cutout/6169.1.png"
    return (
        "<fantasy_content><league><players><player><player_key>466.p.0</player_key><name><full>Coby White</full>"
        f"</name><image_url>{resized}</image_url><ownership>{ownership}</ownership></player></players></league>"
        "</fantasy_content>"
    )


def test_a_player_carries_his_full_size_headshot_and_whose_roster_he_is_on(tmp_path: Path) -> None:
    held = (
        "<ownership_type>team</ownership_type><owner_team_key>466.l.1.t.4</owner_team_key>"
        "<owner_team_name>Injury Prone</owner_team_name>"
    )
    client, _ = _client(tmp_path, _owned_xml(held))

    [player] = client.players(["466.p.0"])

    assert player.image_url == "https://s.yimg.com/xe/i/us/sp/v/nba_cutout/6169.1.png"
    assert (player.owner, player.owner_key) == ("Injury Prone", "466.l.1.t.4")


@pytest.mark.parametrize(("kind", "owner"), [("freeagents", "Free agent"), ("waivers", "Waivers"), ("other", "")])
def test_a_player_nobody_holds_reads_as_the_wire_he_is_on(tmp_path: Path, kind: str, owner: str) -> None:
    client, _ = _client(tmp_path, _owned_xml(f"<ownership_type>{kind}</ownership_type>"))

    [player] = client.players(["466.p.0"])
    assert (player.owner, player.owner_key) == (owner, "")


def test_a_headshot_yahoo_serves_unresized_is_kept_as_it_is() -> None:
    assert full_size("https://s.yimg.com/a.png") == "https://s.yimg.com/a.png"
    assert full_size("") == ""


def test_a_player_read_without_his_ownership_has_no_owner(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, players_xml("LeBron James"))

    assert client.players(["466.p.0"])[0].owner == ""
    assert client.players(["466.p.0"])[0].waiver_date is None


def test_a_player_on_waivers_carries_the_day_he_clears_them(tmp_path: Path) -> None:
    waiting = "<waiver_date>2026-11-25</waiver_date><ownership_type>waivers</ownership_type>"
    client, _ = _client(tmp_path, _owned_xml(waiting))

    [player] = client.players(["466.p.0"])

    assert player.owner == "Waivers"
    assert player.waiver_date == date(2026, 11, 25)


@pytest.mark.parametrize(
    "ownership",
    [
        "<ownership_type>freeagents</ownership_type>",
        "<ownership_type>waivers</ownership_type>",
        "<ownership_type>waivers</ownership_type><waiver_date>soon</waiver_date>",
        "<ownership_type>team</ownership_type><waiver_date>2026-11-25</waiver_date>",
    ],
)
def test_no_clear_date_is_read_but_a_real_one_for_a_player_on_waivers(tmp_path: Path, ownership: str) -> None:
    client, _ = _client(tmp_path, _owned_xml(ownership))

    assert client.players(["466.p.0"])[0].waiver_date is None


def test_the_wire_carries_each_players_clear_date_in_the_page_itself(tmp_path: Path) -> None:
    page = (
        "<fantasy_content><league><players><player><player_key>466.p.0</player_key><name><full>Brook Lopez</full>"
        "</name><ownership><waiver_date>2026-11-25</waiver_date><ownership_type>waivers</ownership_type></ownership>"
        "</player></players></league></fantasy_content>"
    )
    client, ctx = _client(tmp_path, answers={SEASON_RANK: page})

    [player] = client.fetch_available({Timeframe.SEASON: 25})[Timeframe.SEASON]

    assert player.waiver_date == date(2026, 11, 25)
    assert len(ctx.requests) == 1


def test_the_wire_carries_each_players_rostered_share_and_its_change_in_the_page_itself(tmp_path: Path) -> None:
    """Who managers are adding, as Yahoo's own free-agent page shows it: no read beyond the page."""
    page = (
        "<fantasy_content><league><players><player><player_key>466.p.0</player_key><name><full>Cam Spencer</full>"
        "</name><percent_owned><coverage_type>week</coverage_type><week>5</week><value>44</value>"
        "<delta>-3</delta></percent_owned></player></players></league></fantasy_content>"
    )
    client, ctx = _client(tmp_path, answers={SEASON_RANK: page})

    [player] = client.fetch_available({Timeframe.SEASON: 25})[Timeframe.SEASON]

    assert (player.rostered, player.rostered_change) == (44.0, -3.0)
    assert len(ctx.requests) == 1


@pytest.mark.parametrize("share", ["", "<percent_owned><value>-</value><delta></delta></percent_owned>"])
def test_a_player_read_without_a_rostered_share_carries_none(tmp_path: Path, share: str) -> None:
    page = (
        "<fantasy_content><league><players><player><player_key>466.p.0</player_key><name><full>Cam Spencer</full>"
        f"</name>{share}</player></players></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={SEASON_RANK: page})

    [player] = client.fetch_available({Timeframe.SEASON: 25})[Timeframe.SEASON]

    assert (player.rostered, player.rostered_change) == (None, None)


@pytest.mark.parametrize(
    "read",
    [
        lambda client: client.search_players("Nobody"),
        lambda client: client.players(["466.p.999"]),
        lambda client: client.fetch_top_by_stat(STATS)["PTS"],
    ],
    ids=["search", "unknown-key", "empty-category"],
)
def test_nobody_matching_is_an_empty_answer_not_an_error(
    tmp_path: Path, read: Callable[[YahooClient], list[YahooPlayer]]
) -> None:
    """A name or key that matches nobody is a valid answer; a failed request is not."""
    client, _ = _client(tmp_path, players_xml())

    assert read(client) == []


# ── search_players ──────────────────────────────────────────────────────


def test_a_search_is_scoped_to_the_league_once(tmp_path: Path) -> None:
    """The SDK prefixes `league/{key}/` itself; naming the league in the query too
    asked Yahoo for a path that does not exist."""
    client, ctx = _client(tmp_path, players_xml("LeBron James"))

    results = client.search_players("LeBron James")

    assert ctx.requests == [(paths.search("466.l.123", "LeBron James").query, "466.l.123")]
    assert [p.name for p in results] == ["LeBron James"]


def test_a_failed_search_raises(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, error=http_error(404))
    with pytest.raises(YahooAPIError):
        client.search_players("LeBron James")


@pytest.mark.parametrize(
    "read",
    [
        lambda client: client.search_players("LeBron James"),
        lambda client: client.teams(),
        lambda client: client.get_matchup("t1"),
    ],
    ids=["search", "teams", "scoreboard"],
)
def test_a_response_in_an_unrecognized_shape_raises(tmp_path: Path, read: Callable[[YahooClient], object]) -> None:
    client, _ = _client(tmp_path, "<fantasy_content><error>?</error></fantasy_content>")

    with pytest.raises(YahooAPIError):
        read(client)


# ── teams ───────────────────────────────────────────────────────────────


def test_each_team_is_read_with_its_standing(tmp_path: Path) -> None:
    client, ctx = _client(
        tmp_path,
        teams_xml(
            team_xml("t.1", "Mine", mine=True, adds=2, standings=standings_xml(2, 4, 2, 1, "790")),
            team_xml("t.2", "Theirs"),
        ),
    )

    mine, theirs = client.teams()

    assert (mine.team_key, mine.name, mine.is_mine, mine.adds_used) == ("t.1", "Mine", True, 2)
    assert mine.standing == TeamStanding(rank=2, wins=4, losses=2, ties=1, points_for="790")
    assert (theirs.is_mine, theirs.standing) == (False, None)
    assert ctx.requests == [("teams", "466.l.123")]


def test_the_owned_team_is_returned(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, teams_xml(team_xml("t.2", "Theirs"), team_xml("t.1", "Mine", mine=True)))
    assert client.get_user_team().name == "Mine"


def test_owning_no_team_raises_with_the_league_name(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, teams_xml(team_xml("t.2", "Theirs")))
    with pytest.raises(TeamNotFoundError) as caught:
        client.get_user_team()
    assert caught.value.league_name == "My League"


def test_the_team_list_is_served_from_cache_once_fetched(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, teams_xml(team_xml("t.1", "Mine", mine=True)))
    client.teams()
    client.get_user_team()
    assert len(ctx.requests) == 1


# ── rosters ─────────────────────────────────────────────────────────────


def test_a_roster_says_where_each_player_sits_and_what_ails_them(tmp_path: Path) -> None:
    client, ctx = _client(
        tmp_path, roster_xml(rostered_xml("A B", "IL", status="O", note="knee"), rostered_xml("C D", "BN"))
    )

    hurt, benched = client.roster("nba.l.123.t.1")

    assert hurt == YahooPlayer(
        player_key="466.p.3",
        name="A B",
        position="PG,SG",
        team="BOS",
        status="O",
        injury_note="knee",
        slot="IL",
    )
    assert (benched.slot, benched.status) == ("BN", "")
    assert ctx.requests == [("team/nba.l.123.t.1/roster", False)]


def test_a_roster_and_the_settings_are_read_once_per_copy_and_a_refreshed_copy_again(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, roster_xml(rostered_xml("Before", "BN")))
    first = client.roster("nba.l.123.t.1")
    first.clear()  # each caller's list is its own

    again = client.roster("nba.l.123.t.1")
    _stored(tmp_path, paths.roster("nba.l.123.t.1").path, roster_xml(rostered_xml("After", "BN")), timedelta(0))
    refreshed = _client(tmp_path)[0].roster("nba.l.123.t.1")

    assert [p.name for p in again] == ["Before"]
    assert [p.name for p in refreshed] == ["After"]


def test_one_scoreboard_read_for_two_teams_is_read_for_each(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, scoreboard_xml())

    mine, theirs, nobody = (client.pairing(team, 5) for team in ("t1", "t2", "t9"))

    assert mine is not None and theirs is not None and nobody is None
    assert (mine.mine.team_key, theirs.mine.team_key) == ("t1", "t2")


def test_a_week_played_reads_each_roster_as_it_ended_with_each_players_line(tmp_path: Path) -> None:
    played = {"12": "143", "18": "-"}
    answers = {
        paths.played_roster("t1", 3).query: roster_xml(rostered_xml("A B", "PG", stats=played, points="140.80")),
        paths.played_roster("t2", 3).query: roster_xml(rostered_xml("C D", "BN", stats={"12": "-"})),
    }
    client, ctx = _client(tmp_path, answers=answers)

    rosters = client.played_rosters(["t1", "t2"], 3)

    [mine], [theirs] = rosters["t1"], rosters["t2"]
    assert (mine.name, mine.slot, mine.stats, mine.points) == ("A B", "PG", played, "140.8")
    assert (theirs.stats, theirs.points) == ({"12": "-"}, "")
    assert sorted(path for path, _ in ctx.requests) == sorted(answers)


def test_a_day_reads_each_roster_as_slotted_on_it_with_each_players_line_from_it(tmp_path: Path) -> None:
    day = date(2026, 11, 21)
    answers = {
        paths.day_roster("t1", day).query: roster_xml(rostered_xml("A B", "PG", stats={"12": "25"})),
        paths.day_roster("t2", day).query: roster_xml(rostered_xml("C D", "BN", stats={"12": "-"})),
    }
    client, ctx = _client(tmp_path, answers=answers)

    rosters = client.day_rosters(["t1", "t2"], day)

    [mine], [theirs] = rosters["t1"], rosters["t2"]
    assert (mine.slot, mine.stats) == ("PG", {"12": "25"})
    assert (theirs.slot, theirs.stats) == ("BN", {"12": "-"})
    assert sorted(path for path, _ in ctx.requests) == sorted(answers)


def test_every_teams_roster_is_read_together_by_team_key(tmp_path: Path) -> None:
    answers = {
        paths.roster("t1").query: roster_xml(rostered_xml("A B", "PG")),
        paths.roster("t2").query: roster_xml(rostered_xml("C D", "IL", status="O")),
    }
    client, ctx = _client(tmp_path, answers=answers)

    rosters = client.rosters(["t1", "t2"])

    assert {key: [(p.name, p.slot) for p in players] for key, players in rosters.items()} == {
        "t1": [("A B", "PG")],
        "t2": [("C D", "IL")],
    }
    assert sorted(path for path, _ in ctx.requests) == sorted(answers)


def test_a_roster_failure_is_ours_to_render_not_requests(tmp_path: Path) -> None:
    """The SDK's own roster fetch failed in requests' terms, and escaped as a 500."""
    client, _ = _client(tmp_path, error=requests.ConnectionError("down"))
    with pytest.raises(YahooUnavailableError):
        client.roster("t.1")


# ── transactions ────────────────────────────────────────────────────────


def _moved_xml(key: str, name: str, kind: str, source: str, destination: str) -> str:
    def end(side: str, value: str) -> str:
        if value in ("freeagents", "waivers"):
            return f"<{side}_type>{value}</{side}_type>"
        return (
            f"<{side}_type>team</{side}_type><{side}_team_key>k.{value}</{side}_team_key>"
            f"<{side}_team_name>{value}</{side}_team_name>"
        )

    return (
        f"<player><player_key>{key}</player_key><name><full>{name}</full></name>"
        "<editorial_team_abbr>LAC</editorial_team_abbr><display_position>C</display_position>"
        f"<transaction_data><type>{kind}</type>{end('source', source)}{end('destination', destination)}"
        "</transaction_data></player>"
    )


def _transaction_xml(kind: str, at: int, *players: str, status: str = "successful", extra: str = "") -> str:
    return (
        f"<transaction><type>{kind}</type><status>{status}</status><timestamp>{at}</timestamp>{extra}"
        f"<players>{''.join(players)}</players></transaction>"
    )


def test_the_leagues_moves_are_one_read_each_player_with_where_he_went(tmp_path: Path) -> None:
    xml = (
        "<fantasy_content><league><transactions>"
        + _transaction_xml(
            "add/drop",
            1795079686,
            _moved_xml("478.p.1", "Brook Lopez", "add", "waivers", "Kalshi"),
            _moved_xml("478.p.2", "De'Anthony Melton", "drop", "Kalshi", "waivers"),
            extra="<faab_bid>4</faab_bid>",
        )
        + _transaction_xml("trade", 1793870734, _moved_xml("478.p.3", "RJ Barrett", "trade", "Giddey", "Justin"))
        + "</transactions></league></fantasy_content>"
    )
    client, ctx = _client(tmp_path, xml)

    claim, trade = client.transactions()

    assert (claim.kind, claim.timestamp, claim.bid) == ("add/drop", 1795079686, "4")
    added, dropped = claim.players
    assert (added.name, added.kind, added.source, added.destination) == ("Brook Lopez", "add", "waivers", "Kalshi")
    assert (dropped.kind, dropped.source, dropped.destination) == ("drop", "Kalshi", "waivers")
    assert (trade.players[0].source, trade.players[0].destination) == ("Giddey", "Justin")
    assert (trade.players[0].source_key, trade.players[0].destination_key) == ("k.Giddey", "k.Justin")
    assert (added.source_key, added.destination_key) == ("", "k.Kalshi")  # off the wire: no team it left
    assert ctx.requests == [("transactions", "466.l.123")]


def test_a_vetoed_trade_or_an_edit_moving_nobody_is_no_move(tmp_path: Path) -> None:
    xml = (
        "<fantasy_content><league><transactions>"
        + _transaction_xml("trade", 2, _moved_xml("478.p.3", "RJ Barrett", "trade", "A", "B"), status="vetoed")
        + "<transaction><type>commish</type><status>successful</status><timestamp>1</timestamp></transaction>"
        + "</transactions></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, xml)

    assert client.transactions() == []


def test_your_waiting_claims_and_offers_are_read_and_anything_settled_since_left_out(tmp_path: Path) -> None:
    claims = (
        "<fantasy_content><league><transactions>"
        + _transaction_xml(
            "waiver",
            0,
            _moved_xml("478.p.1", "Brook Lopez", "add", "waivers", "Mine"),
            status="pending",
            extra="<waiver_date>2026-11-25</waiver_date>",
        )
        + _transaction_xml("waiver", 0, _moved_xml("478.p.9", "Gone", "add", "waivers", "Mine"), status="failed")
        + "</transactions></league></fantasy_content>"
    )
    offers = (
        "<fantasy_content><league><transactions>"
        + _transaction_xml(
            "pending_trade",
            0,
            _moved_xml("478.p.3", "RJ Barrett", "pending_trade", "Mine", "Theirs"),
            _moved_xml("478.p.4", "Ja Morant", "pending_trade", "Theirs", "Mine"),
            status="proposed",
            extra="<trade_proposed_time>1795079686</trade_proposed_time>"
            "<transaction_key>466.l.123.pt.1</transaction_key><trader_team_key>k.Theirs</trader_team_key>",
        )
        + "</transactions></league></fantasy_content>"
    )
    claim_read, offer_read = paths.pending(LEAGUE.league_key, "466.l.123.t.1")
    client, _ = _client(tmp_path, answers={claim_read.query: claims, offer_read.query: offers})

    claim, offer = client.pending("466.l.123.t.1")

    assert (claim.kind, claim.clears, [p.name for p in claim.players]) == (
        "waiver",
        date(2026, 11, 25),
        ["Brook Lopez"],
    )
    assert (offer.kind, offer.timestamp, offer.clears) == ("pending_trade", 1795079686, None)
    # The team offering it first: what it gives, then what it asks of you.
    assert (offer.key, offer.proposer) == ("466.l.123.pt.1", "k.Theirs")
    assert offer.offered == (("k.Theirs", ("478.p.4",)), ("k.Mine", ("478.p.3",)))
    assert claim.offered is None and offer.traded is None


# ── the matchup ─────────────────────────────────────────────────────────


def _matchup_client(tmp_path: Path, scoreboard: str | None = None, **kwargs: object) -> tuple[YahooClient, FakeContext]:
    answers = {
        "scoreboard;week=5": scoreboard or scoreboard_xml(),
        "team/t2/roster": roster_xml(rostered_xml("Star Player", "PG")),
        "team/t1/roster": roster_xml(rostered_xml("My Player", "C")),
    }
    client, ctx = _client(tmp_path, answers=answers)
    for name, value in kwargs.items():
        setattr(ctx, name, value)
    return client, ctx


def test_the_matchup_is_read_into_both_sides_by_stat_id(tmp_path: Path) -> None:
    client, _ = _matchup_client(tmp_path)
    info = client.get_matchup("t1")

    assert info is not None
    assert (info.start, info.end) == (date(2026, 2, 9), date(2026, 2, 15))
    assert (info.mine.name, info.mine.points, info.mine.stats) == ("Mine", "50", {"18": "12"})
    assert (info.opponent.name, info.opponent.points, info.opponent.stats) == ("Theirs", "60", {"18": "17"})
    assert [(p.name, p.position) for p in info.opponent_roster] == [("Star Player", "PG,SG")]


def test_the_second_team_listed_still_reads_as_mine(tmp_path: Path) -> None:
    client, _ = _matchup_client(tmp_path)
    info = client.get_matchup("t2")

    assert info is not None
    assert (info.mine.name, info.mine.stats) == ("Theirs", {"18": "17"})
    assert info.opponent.name == "Mine"
    assert [p.name for p in info.opponent_roster] == ["My Player"]


def test_no_matchup_this_week_is_an_answer_not_a_failure(tmp_path: Path) -> None:
    client, _ = _matchup_client(tmp_path)
    assert client.get_matchup("t9") is None

    empty = "<fantasy_content><league><scoreboard><matchups count='0'/></scoreboard></league></fantasy_content>"
    client, _ = _matchup_client(tmp_path / "empty", empty)
    assert client.get_matchup("t1") is None


def test_any_week_of_the_season_is_read_from_that_weeks_scoreboard(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, answers={"scoreboard;week=2": scoreboard_xml(start="2026-01-19")})
    found = client.pairing("t1", 2)

    assert found is not None
    assert (found.start, found.mine.stats, found.opponent.name) == (date(2026, 1, 19), {"18": "12"}, "Theirs")


def _stat_xml(stat_id: str, name: str, sort_order: str, display_only: bool = False) -> str:
    only = "<is_only_display_stat>1</is_only_display_stat>" if display_only else ""
    return (
        f"<stat><stat_id>{stat_id}</stat_id><display_name>{name}</display_name>"
        f"<sort_order>{sort_order}</sort_order>{only}</stat>"
    )


def test_the_league_scores_the_categories_its_settings_list(tmp_path: Path) -> None:
    stats = (
        _stat_xml("9004003", "FGM/A", "1", display_only=True) + _stat_xml("5", "FG%", "1") + _stat_xml("19", "TO", "0")
    )
    settings = (
        "<fantasy_content><league><settings><stat_categories><stats>"
        f"{stats}</stats></stat_categories></settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    read = client.settings()

    assert [(c.stat_id, c.name, c.fewer_wins) for c in read.categories] == [
        ("5", "FG%", False),
        ("19", "TO", True),
    ]
    assert (read.weights, read.max_weekly_adds) == ({}, None)  # a category league naming no limit


def test_a_points_league_carries_its_weights_and_its_add_limit(tmp_path: Path) -> None:
    modifiers = "".join(
        f"<stat><stat_id>{stat}</stat_id><value>{value}</value></stat>" for stat, value in (("15", "1.2"), ("19", "-1"))
    )
    settings = (
        f"<fantasy_content><league><settings><stat_modifiers><stats>{modifiers}</stats></stat_modifiers>"
        "<max_weekly_adds>4</max_weekly_adds></settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    read = client.settings()

    assert (read.weights, read.max_weekly_adds) == ({"15": 1.2, "19": -1.0}, 4)


def test_a_side_carries_yahoos_projected_final(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, answers={"scoreboard;week=2": scoreboard_xml(projected=("896.45", "1107.37"))})
    found = client.pairing("t1", 2)

    assert found is not None
    assert (found.mine.points, found.mine.projected, found.opponent.projected) == ("50", "896.45", "1107.37")


def test_the_settings_list_the_leagues_lineup_slots(tmp_path: Path) -> None:
    slots = "".join(
        f"<roster_position><position>{slot}</position><count>1</count></roster_position>" for slot in ("PG", "G", "BN")
    )
    settings = (
        f"<fantasy_content><league><settings><roster_positions>{slots}</roster_positions>"
        "</settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    assert client.settings().positions == ["PG", "G", "BN"]


def test_the_settings_say_where_the_bracket_starts(tmp_path: Path) -> None:
    settings = (
        "<fantasy_content><league><settings><uses_playoff>1</uses_playoff>"
        "<playoff_start_week>19</playoff_start_week><num_playoff_teams>6</num_playoff_teams>"
        "<has_multiweek_championship>1</has_multiweek_championship></settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    rules = client.settings()

    assert (rules.playoff_start_week, rules.playoff_teams, rules.multiweek_final) == (19, 6, True)


def test_the_settings_say_how_lineups_are_set_and_whether_only_a_best_game_scores(tmp_path: Path) -> None:
    settings = (
        "<fantasy_content><league><roster_type>week</roster_type><is_highscore>1</is_highscore>"
        "<settings/></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})
    daily, _ = _client(
        tmp_path / "daily",
        answers={
            "settings": "<fantasy_content><league><roster_type>date</roster_type><settings/></league></fantasy_content>"
        },
    )

    assert (client.settings().weekly_lineups, client.settings().best_game) == (True, True)
    assert (daily.settings().weekly_lineups, daily.settings().best_game) == (False, False)


def test_the_settings_say_when_trading_ends_and_what_a_roster_holds(tmp_path: Path) -> None:
    positions = "".join(
        f"<roster_position><position>{slot}</position><count>{count}</count></roster_position>"
        for slot, count in (("PG", 1), ("Util", 2), ("BN", 3), ("IL", 2))
    )
    settings = (
        "<fantasy_content><league><settings><trade_end_date>2027-02-25</trade_end_date>"
        f"<roster_positions>{positions}</roster_positions></settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    rules = client.settings()

    assert rules.trade_end == date(2027, 2, 25)
    assert (rules.starting, rules.roster_size) == (3, 6)


def test_settings_without_a_trade_deadline_or_positions_name_neither(tmp_path: Path) -> None:
    settings = (
        "<fantasy_content><league><settings><trade_end_date>soon</trade_end_date></settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    rules = client.settings()

    assert (rules.trade_end, rules.starting, rules.roster_size) == (None, 0, 0)


def test_a_league_with_playoffs_off_has_no_bracket(tmp_path: Path) -> None:
    settings = (
        "<fantasy_content><league><settings><uses_playoff>0</uses_playoff>"
        "<playoff_start_week>19</playoff_start_week><num_playoff_teams>6</num_playoff_teams>"
        "</settings></league></fantasy_content>"
    )
    client, _ = _client(tmp_path, answers={"settings": settings})

    rules = client.settings()

    assert (rules.playoff_start_week, rules.playoff_teams) == (0, 0)


def test_the_table_is_read_from_the_standings_which_the_team_list_lacks(tmp_path: Path) -> None:
    standings = standings_xml(
        1, 10, 2, 1, "812", extra="<points_against>700.5</points_against><playoff_seed>2</playoff_seed>"
    )
    waivers = "<waiver_priority>3</waiver_priority><faab_balance>73</faab_balance>"
    client, ctx = _client(
        tmp_path,
        answers={
            "standings": league_standings_xml(
                team_xml("t.1", "Mine", mine=True, standings=standings, extra=waivers), team_xml("t.2", "Theirs")
            )
        },
    )

    mine, theirs = client.standings()

    assert mine.standing == TeamStanding(
        rank=1, wins=10, losses=2, ties=1, points_for="812", points_against="700.5", playoff_seed=2
    )
    assert (mine.is_mine, mine.waiver_priority, mine.faab_balance) == (True, 3, "73")
    assert (theirs.standing, theirs.waiver_priority, theirs.faab_balance) == (None, 0, "")
    assert ctx.requests == [("standings", "466.l.123")]


def test_the_standings_carry_each_teams_season_totals_by_stat_id(tmp_path: Path) -> None:
    season = (
        "<team_stats><coverage_type>season</coverage_type><stats>"
        "<stat><stat_id>5</stat_id><value>.489</value></stat><stat><stat_id>12</stat_id><value>3495</value></stat>"
        "</stats></team_stats>"
    )
    client, _ = _client(
        tmp_path,
        answers={
            "standings": league_standings_xml(
                team_xml("t.1", "Mine", mine=True, extra=season), team_xml("t.2", "Theirs")
            )
        },
    )

    mine, theirs = client.standings()

    assert {stat: float(value) for stat, value in mine.season.items()} == {"5": 0.489, "12": 3495.0}
    assert theirs.season == {}


def test_each_side_of_a_scoreboard_carries_the_games_its_players_have_played(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, answers={"scoreboard;week=2": scoreboard_xml(games=(21, 18))})
    bare, _ = _client(tmp_path / "bare", answers={"scoreboard;week=2": scoreboard_xml()})

    [pairing] = client.matchups([2])[2]
    [unprinted] = bare.matchups([2])[2]

    assert (pairing.mine.games, pairing.opponent.games) == (21, 18)
    assert (unprinted.mine.games, unprinted.opponent.games) == (0, 0)


SETTLED = (
    "<fantasy_content><league><scoreboard><matchups><matchup>"
    "<week_start>2026-03-08</week_start><week_end>2026-03-14</week_end><status>postevent</status>"
    "<is_playoffs>1</is_playoffs><is_consolation>1</is_consolation><is_tied>0</is_tied>"
    "<winner_team_key>t2</winner_team_key><stat_winners>"
    "<stat_winner><stat_id>5</stat_id><winner_team_key>t2</winner_team_key></stat_winner>"
    "<stat_winner><stat_id>12</stat_id><is_tied>1</is_tied></stat_winner>"
    "<stat_winner><stat_id>18</stat_id><is_tied>1</is_tied></stat_winner>"
    "</stat_winners><teams>"
    "<team><team_key>t1</team_key><name>Mine</name><team_points><total>3</total></team_points></team>"
    "<team><team_key>t2</team_key><name>Theirs</name><team_points><total>4</total></team_points></team>"
    "</teams></matchup></matchups></scoreboard></league></fantasy_content>"
)


def test_a_settled_week_says_who_won_and_how_many_categories_neither_side_did(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, SETTLED)

    found = client.pairing("t1", 19)

    assert found is not None
    assert (found.settled, found.winner, found.tied, found.tied_categories) == (True, "t2", False, 2)
    assert (found.playoffs, found.consolation) == (True, True)


def test_a_season_reads_every_weeks_scoreboard_and_a_week_without_you_is_none(tmp_path: Path) -> None:
    empty = "<fantasy_content><league><scoreboard><matchups count='0'/></scoreboard></league></fantasy_content>"
    client, ctx = _client(tmp_path, scoreboard_xml(), answers={"scoreboard;week=3": empty})

    weeks = client.season("t1", [1, 2, 3])

    assert [week for week, found in weeks.items() if found is not None] == [1, 2]
    assert weeks[3] is None
    assert sorted(ctx.queries) == [f"scoreboard;week={week}" for week in (1, 2, 3)]


def test_every_matchup_of_a_week_is_read_and_a_week_not_yet_drawn_has_none(tmp_path: Path) -> None:
    empty = "<fantasy_content><league><scoreboard><matchups count='0'/></scoreboard></league></fantasy_content>"
    client, _ = _client(tmp_path, scoreboard_xml(), answers={"scoreboard;week=20": empty})

    weeks = client.matchups([6, 20])

    assert [(p.mine.team_key, p.opponent.team_key, p.start) for p in weeks[6]] == [("t1", "t2", date(2026, 2, 9))]
    assert weeks[20] == []


def test_between_seasons_there_is_no_week_to_ask_about(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, league=replace(LEAGUE, current_week=None))

    assert client.get_matchup("t1") is None
    assert ctx.requests == []


SCOREBOARD = paths.scoreboard(LEAGUE.league_key, 5).path


def test_the_scoreboard_is_refreshed_once_minutes_old(tmp_path: Path) -> None:
    """An hour-old scoreboard would misstate every category margin."""
    _stored(tmp_path, SCOREBOARD, scoreboard_xml(start="2026-01-01"), timedelta(minutes=5))
    client, ctx = _matchup_client(tmp_path)

    info = client.get_matchup("t1")

    assert info is not None and info.start == date(2026, 2, 9)
    assert "scoreboard;week=5" in ctx.queries


def test_a_scoreboard_a_minute_old_is_not_asked_again(tmp_path: Path) -> None:
    _stored(tmp_path, SCOREBOARD, scoreboard_xml(), timedelta(minutes=1))
    client, ctx = _matchup_client(tmp_path)

    client.get_matchup("t1")

    assert "scoreboard;week=5" not in ctx.queries


def test_a_failed_scoreboard_refresh_falls_back_to_the_stored_copy(tmp_path: Path) -> None:
    _stored(tmp_path, SCOREBOARD, scoreboard_xml(start="2026-01-05"), timedelta(days=1))
    client, ctx = _matchup_client(tmp_path)
    ctx.answers.pop("scoreboard;week=5")
    ctx.response = "<not xml"

    info = client.get_matchup("t1")

    assert info is not None
    assert info.start == date(2026, 1, 5)


def test_a_failed_scoreboard_raises_rather_than_reading_as_no_matchup(tmp_path: Path) -> None:
    client, _ = _matchup_client(tmp_path, error=requests.ConnectionError("yahoo down"))

    with pytest.raises(YahooUnavailableError):
        client.get_matchup("t1")


def test_an_unreadable_matchup_date_raises(tmp_path: Path) -> None:
    client, _ = _matchup_client(tmp_path, scoreboard_xml(start="someday"))

    with pytest.raises(YahooAPIError):
        client.get_matchup("t1")


def test_a_season_asks_only_for_the_weeks_that_can_still_have_changed(tmp_path: Path) -> None:
    """A day-old settled week holds for the season; the week being played does not hold five minutes."""
    _stored(tmp_path, paths.scoreboard(LEAGUE.league_key, 2).path, scoreboard_xml(), timedelta(days=1))
    _stored(tmp_path, paths.scoreboard(LEAGUE.league_key, 4).path, scoreboard_xml(), timedelta(hours=1))
    _stored(tmp_path, paths.scoreboard(LEAGUE.league_key, 6).path, scoreboard_xml(), timedelta(days=1))
    _stored(tmp_path, SCOREBOARD, scoreboard_xml(), timedelta(minutes=5))
    client, ctx = _client(tmp_path, scoreboard_xml())

    client.season("t1", [2, 4, 5, 6])

    assert ctx.queries == ["scoreboard;week=5"]


def test_the_week_being_played_holds_longer_while_no_game_can_be_on(tmp_path: Path) -> None:
    _stored(tmp_path, SCOREBOARD, scoreboard_xml(), timedelta(minutes=5))
    ctx = FakeContext(scoreboard_xml())
    quiet = ScoreboardPace(UTC, time(0), time(23, 59), games_on=lambda _: False)
    live = LiveResponses(ctx, cache=DiskCache(tmp_path / "cache"), retry=NO_WAIT)

    YahooClient(LEAGUE, parsed=Parsed(), responses=live, pace=quiet).pairing("t1", 5)

    assert ctx.requests == []


def test_a_day_settled_is_read_from_the_copy_kept_since_it_stood_on_the_leagues_clock(tmp_path: Path) -> None:
    """A copy of a day a week gone, kept since the day after it: never asked for again."""
    now = datetime.now(UTC)
    gone = (now - timedelta(days=7)).date()
    _stored(tmp_path, paths.day_roster("t1", gone).path, roster_xml(rostered_xml("A B", "PG")), timedelta(days=5))
    ctx = FakeContext(roster_xml(rostered_xml("C D", "PG")))
    pace = ScoreboardPace(UTC, time(0), time(23, 59), clock=lambda: now)
    live = LiveResponses(ctx, cache=DiskCache(tmp_path / "cache"), retry=NO_WAIT)

    rosters = YahooClient(LEAGUE, parsed=Parsed(), responses=live, pace=pace).day_rosters(["t1"], gone)

    assert [p.name for p in rosters["t1"]] == ["A B"]
    assert ctx.requests == []


class RecordingRefresh:
    """Stands in for the background refresher: keeps what it was asked to refresh, runs nothing until told."""

    def __init__(self) -> None:
        self.asked: dict[str, Callable[[], Any]] = {}

    def refresh(self, key: str, fetch: Callable[[], Any]) -> None:
        self.asked[key] = fetch


def _refreshing(tmp_path: Path, response: str) -> tuple[YahooClient, FakeContext, RecordingRefresh]:
    ctx, refresher = FakeContext(response), RecordingRefresh()
    live = LiveResponses(ctx, cache=DiskCache(tmp_path / "cache"), retry=NO_WAIT, refresher=refresher)
    return YahooClient(LEAGUE, parsed=Parsed(), responses=live), ctx, refresher


TEAMS = teams_xml(team_xml("t1", "Mine", mine=True))


def test_a_copy_just_past_its_ttl_is_served_at_once_and_refreshed_behind_it(tmp_path: Path) -> None:
    teams = paths.teams(LEAGUE.league_key)
    _stored(tmp_path, teams.path, TEAMS, paths.TEAMS_TTL + timedelta(minutes=30))
    client, ctx, refresher = _refreshing(tmp_path, teams_xml(team_xml("t1", "Renamed", mine=True)))

    assert [team.name for team in client.teams()] == ["Mine"]
    assert ctx.requests == []
    assert list(refresher.asked) == [teams.path]

    assert "Renamed" in refresher.asked[teams.path]()
    assert ctx.queries == ["teams"]


def test_a_copy_past_twice_its_ttl_is_fetched_before_it_is_served(tmp_path: Path) -> None:
    teams = paths.teams(LEAGUE.league_key)
    _stored(tmp_path, teams.path, TEAMS, 2 * paths.TEAMS_TTL + timedelta(minutes=1))
    client, ctx, refresher = _refreshing(tmp_path, teams_xml(team_xml("t1", "Renamed", mine=True)))

    assert [team.name for team in client.teams()] == ["Renamed"]
    assert (ctx.queries, refresher.asked) == (["teams"], {})


def test_a_batch_serves_its_stale_copies_and_fetches_only_what_it_has_none_of(tmp_path: Path) -> None:
    _stored(tmp_path, SCOREBOARD, scoreboard_xml(start="2026-01-05"), timedelta(minutes=3))
    client, ctx, refresher = _refreshing(tmp_path, scoreboard_xml())

    weeks = client.season("t1", [5, 6])

    assert weeks[5] is not None and weeks[5].start == date(2026, 1, 5)
    assert ctx.queries == ["scoreboard;week=6"]
    assert list(refresher.asked) == [SCOREBOARD]


# ── translating transport failures ──────────────────────────────────────


def test_a_403_names_the_permission_that_is_actually_missing() -> None:
    """Yahoo says only "not authorized to perform this action", which reads like
    a bad token — and re-authorizing a token that was never the problem is an
    afternoon. The scope on the developer app is the fix."""
    error = translate(http_error(403))

    assert isinstance(error, YahooAuthError)
    assert error.code == "access_not_approved"


@pytest.mark.parametrize("error", [http_error(500), requests.exceptions.Timeout()], ids=["5xx", "timeout"])
def test_yahoo_not_answering_is_an_outage(error: Exception) -> None:
    assert isinstance(translate(error), YahooUnavailableError)


@pytest.mark.parametrize("error", [http_error(404), ValueError("unparseable")], ids=["404", "no-response"])
def test_any_other_failure_stays_a_generic_api_error(error: Exception) -> None:
    """yahoofantasy raises requests' exceptions, and not all carry a response."""
    translated = translate(error)
    assert isinstance(translated, YahooAPIError)
    assert not isinstance(translated, (YahooAuthError, YahooUnavailableError))


def test_no_error_message_names_a_command_or_a_button() -> None:
    """The same text is read in a terminal and in a browser."""
    for error in (YahooLoginRequiredError(), YahooAuthError()):
        assert "just " not in str(error)
        assert "click" not in str(error).lower()


def test_averages_by_key_are_read_for_each_span_together_as_yahoo_prints_them(tmp_path: Path) -> None:
    season = league_players_xml(averaged_xml("466.p.1", "average_season", {"12": "15.7"}, "32.67"))
    month = league_players_xml(averaged_xml("466.p.1", "average_lastmonth", {"12": "17.7"}))
    client, ctx = _client(
        tmp_path,
        answers={"players;player_keys=466.p.1/stats;type=average_season": season, "players;player_keys": month},
    )

    found = client.averages(["466.p.1", "466.p.1"], (Average.SEASON, Average.LAST_MONTH))

    assert found == {
        Average.SEASON: {"466.p.1": YahooLine(stats={"12": "15.7"}, points="32.67")},
        Average.LAST_MONTH: {"466.p.1": YahooLine(stats={"12": "17.7"})},
    }
    assert len(ctx.queries) == 2


def test_averages_fetched_fresh_carry_no_day(tmp_path: Path) -> None:
    """Asked of Yahoo as they expire, they are never older than their TTL."""
    season = league_players_xml(averaged_xml("466.p.1", "average_season", {"12": "15.7"}))
    stale = paths.averages(LEAGUE.league_key, ["466.p.1"], Average.SEASON)[0]
    _stored(tmp_path, stale.path, season, stale.ttl * 3)
    client, ctx = _client(tmp_path, season)

    found = client.averages(["466.p.1"], (Average.SEASON,))

    assert found[Average.SEASON]["466.p.1"].as_of is None
    assert len(ctx.queries) == 1


def test_a_player_yahoo_carries_no_line_for_has_no_averages(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, players_xml("Nobody"))

    assert client.averages(["466.p.0"], (Average.SEASON,)) == {Average.SEASON: {}}


def test_signals_read_yahoos_rank_the_latest_seasons_and_the_average_pick(tmp_path: Path) -> None:
    ranked = signalled_xml("466.p.1", original=6, seasons={2025: 326, 2026: 21}, pick="8.0")
    undrafted = signalled_xml("466.p.2", seasons={2026: 140}, pick="-")
    client, ctx = _client(tmp_path, league_players_xml(ranked, undrafted))

    found = client.signals([["466.p.1", "466.p.2"]])

    assert found == {
        "466.p.1": YahooSignals("466.p.1", original_rank=6, season_rank=21, average_pick=8.0),
        "466.p.2": YahooSignals("466.p.2", season_rank=140),
    }
    assert found["466.p.2"].ranks == [140.0]
    assert len(ctx.queries) == 1 and "out=ranks,draft_analysis" in ctx.queries[0]


def test_a_player_yahoo_ranks_nowhere_has_no_signal_to_read(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, league_players_xml(signalled_xml("466.p.9")))

    assert client.signals([["466.p.9"]])["466.p.9"].ranks == []


def _draft_xml(*picks: tuple[int, str, str]) -> str:
    rows = "".join(
        f"<draft_result><pick>{pick}</pick><round>1</round><team_key>466.l.1.t.{pick}</team_key>"
        + (f"<player_key>{key}</player_key>" if key else "")
        + (f"<cost>{cost}</cost>" if cost else "")
        + "</draft_result>"
        for pick, key, cost in picks
    )
    return f"<fantasy_content><league><draft_results>{rows}</draft_results></league></fantasy_content>"


def test_a_snake_draft_is_read_pick_by_pick_pricing_nobody(tmp_path: Path) -> None:
    client, ctx = _client(tmp_path, _draft_xml((2, "466.p.2", ""), (1, "466.p.1", ""), (3, "", "")))

    picks = client.draft()

    assert [(p.pick, p.player_key, p.cost) for p in picks] == [(1, "466.p.1", None), (2, "466.p.2", None)]
    assert ctx.queries == ["draftresults"]


def test_an_auction_draft_carries_what_each_pick_cost(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, _draft_xml((1, "466.p.1", "61"), (2, "466.p.2", "4")))

    assert [p.cost for p in client.draft()] == [61.0, 4.0]


def test_a_rosters_season_totals_are_one_read_a_team(tmp_path: Path) -> None:
    roster = roster_xml(averaged_xml("466.p.3", "season", {"12": "312"}), averaged_xml("466.p.4", "", {}))
    client, ctx = _client(tmp_path, roster)

    assert client.roster_totals(["466.l.1.t.2"]) == {"466.p.3": YahooLine(stats={"12": "312"})}
    assert ctx.queries[0].endswith("team/466.l.1.t.2/roster/players/stats;type=season")


def test_a_rosters_averages_are_one_read_by_player(tmp_path: Path) -> None:
    roster = roster_xml(averaged_xml("466.p.3", "average_lastmonth", {"15": "8.7"}))
    client, ctx = _client(tmp_path, roster)

    assert client.roster_averages("466.l.1.t.2", Average.LAST_MONTH) == {"466.p.3": YahooLine(stats={"15": "8.7"})}
    assert ctx.queries == ["team/466.l.1.t.2/roster/players/stats;type=average_lastmonth"]


def test_a_wire_page_says_which_span_its_players_lines_cover(tmp_path: Path) -> None:
    page = league_players_xml(averaged_xml("466.p.9", "average_lastmonth", {"12": "9.5"}))
    client, _ = _client(tmp_path, page)

    [player] = client.fetch_available({Timeframe.SEASON: 1})[Timeframe.SEASON]

    assert (player.coverage, player.line) == ("average_lastmonth", YahooLine(stats={"12": "9.5"}))
