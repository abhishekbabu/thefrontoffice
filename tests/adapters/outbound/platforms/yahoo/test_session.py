"""Tests for reading Yahoo with the person's session cookie: what is sent, what a refusal means, and where it is kept.

Yahoo's frontend host is a dict here, so each read runs through the real
reader, the real parser and the real cache.
"""

import logging
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from support.cache import stored_text
from support.http import NO_WAIT
from support.logs import capture_logs
from support.wiring import FakeRenewal
from support.yahoo import FakeFrontend, FrontendResponse, league_xml, leagues_xml, scoreboard_xml, team_xml, teams_xml

from thefrontoffice.adapters.outbound import platforms
from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.ardia.errors import ArdiaUnavailableError
from thefrontoffice.adapters.outbound.platforms.yahoo import paths
from thefrontoffice.adapters.outbound.platforms.yahoo.budget import Budget, BudgetedContext
from thefrontoffice.adapters.outbound.platforms.yahoo.capture import YahooCapture
from thefrontoffice.adapters.outbound.platforms.yahoo.client import Parsed, YahooClient
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import (
    YahooSessionExpiredError,
    YahooUnavailableError,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.session import (
    SITE,
    Renewals,
    RenewingContext,
    RequestedRenewal,
    SessionResponses,
    SessionState,
    YahooSession,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague

COOKIE = "A1=d=AQABBsecret-session-value; T=z=tokenvalue"
KEY = "466.l.1"
SEASON = 2026
LEAGUE = YahooLeague(league_key=KEY, name="Hoops", current_week=2, start_week=1, end_week=3)
LIST = paths.leagues("nba", SEASON)
TEAMS = teams_xml(team_xml("t1", "Mine", mine=True), team_xml("t2", "Theirs"))
PROFILE = "<fantasy_content><users><user><guid>X</guid></user></users></fantasy_content>"


def _reader(
    tmp_path: Path, frontend: FakeFrontend, cookie: str = COOKIE
) -> tuple[SessionResponses, SessionState, DiskCache]:
    cache = DiskCache(tmp_path / "cache")
    state = SessionState(cache, cookie)
    session = YahooSession(cookie, state=state, http=frontend)
    return SessionResponses(session, state=state, cache=cache, retry=NO_WAIT), state, cache


# ── what is sent ────────────────────────────────────────────────────────


def test_a_league_read_is_fetched_from_the_frontend_host_at_its_path_with_the_cookie(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={"/teams": TEAMS})
    reader, _, _ = _reader(tmp_path, frontend)

    teams = YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert [team.team_key for team in teams] == ["t1", "t2"]
    [(url, headers, redirects)] = frontend.requests
    assert url == f"{paths.FRONTEND}league/{KEY}/teams"
    assert headers["Cookie"] == COOKIE
    assert (headers["Origin"], headers["Referer"]) == (SITE, f"{SITE}/")
    assert "Mozilla" in headers["User-Agent"]
    assert redirects is False


def test_a_read_naming_its_own_subject_is_fetched_without_a_league(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={"/roster": "<fantasy_content><team><roster/></team></fantasy_content>"})
    reader, _, _ = _reader(tmp_path, frontend)

    YahooClient(LEAGUE, parsed=Parsed(), responses=reader).roster("466.l.1.t.2")

    assert frontend.urls == [f"{paths.FRONTEND}team/466.l.1.t.2/roster"]


# ── where it is kept ────────────────────────────────────────────────────


def test_a_fetched_response_is_kept_under_the_key_a_browser_capture_would_keep_it(tmp_path: Path) -> None:
    """Same path, same key: switching between session and browser reads what the other kept."""
    frontend = FakeFrontend(answers={"/teams": TEAMS})
    reader, _, cache = _reader(tmp_path, frontend)
    YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    capture = YahooCapture(cache, games=(), active=True)

    assert capture.raw(paths.teams(KEY)) == TEAMS


def test_a_fetched_response_says_when_it_was_kept(tmp_path: Path) -> None:
    reader, _, _ = _reader(tmp_path, FakeFrontend(answers={"/teams": TEAMS}))
    before = datetime.now(UTC)

    assert reader.stored_at(paths.teams(KEY)) is None
    YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    kept = reader.stored_at(paths.teams(KEY))
    assert kept is not None and kept >= before


def test_a_forced_fetch_asks_yahoo_though_a_fresh_copy_is_held_and_keeps_what_it_answered(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={"/teams": TEAMS})
    reader, _, cache = _reader(tmp_path, frontend)
    cache.set(paths.teams(KEY).path, "<old/>")

    assert reader.fetch(paths.teams(KEY)) == TEAMS
    held = cache.lookup(paths.teams(KEY).path, timedelta.max)
    assert len(frontend.requests) == 1 and held is not None and held.value == TEAMS


def test_a_season_reads_each_weeks_scoreboard_through_the_session(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={f"scoreboard;week={week}": scoreboard_xml() for week in (1, 2, 3)})
    reader, _, _ = _reader(tmp_path, frontend)

    season = YahooClient(LEAGUE, parsed=Parsed(), responses=reader).season("t1", [1, 2, 3])

    assert sorted(season) == [1, 2, 3]
    assert len(frontend.requests) == 3


def test_a_refreshed_league_is_asked_for_again_and_another_league_is_not(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={"/teams": TEAMS})
    reader, _, cache = _reader(tmp_path, frontend)
    cache.set(paths.teams("466.l.9").path, TEAMS)
    client = YahooClient(LEAGUE, parsed=Parsed(), responses=reader)
    client.teams()

    assert client.forget() == 1
    client.teams()

    assert frontend.urls == [f"{paths.FRONTEND}league/{KEY}/teams"] * 2
    assert cache.lookup(paths.teams("466.l.9").path, timedelta.max) is not None


def test_yahoos_999_is_retried_and_then_read_as_yahoo_asking_for_fewer_requests(tmp_path: Path) -> None:
    """`requests` raises on no status past 599, so the reader names Yahoo's own rate limit itself."""
    frontend = FakeFrontend(statuses={"/teams": 999})
    reader, _, _ = _reader(tmp_path, frontend)

    with pytest.raises(YahooUnavailableError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()
    assert len(frontend.requests) == NO_WAIT.attempts


# ── finding the leagues ─────────────────────────────────────────────────


def test_leagues_are_found_after_the_profile_says_the_session_is_signed_in(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={paths.PROFILE: PROFILE, LIST.path: leagues_xml(league_xml(KEY, "Hoops"))})
    reader, _, _ = _reader(tmp_path, frontend)

    leagues = reader.find_leagues("nba", SEASON)

    assert [league.league_key for league in leagues] == [KEY]
    assert frontend.urls == [paths.FRONTEND + paths.PROFILE, paths.FRONTEND + LIST.path]


def test_a_signed_out_session_is_refused_before_its_empty_league_list_reads_as_no_leagues(tmp_path: Path) -> None:
    frontend = FakeFrontend(answers={LIST.path: leagues_xml()}, statuses={paths.PROFILE: 401})
    reader, _, _ = _reader(tmp_path, frontend)

    with pytest.raises(YahooSessionExpiredError):
        reader.find_leagues("nba", SEASON)
    assert frontend.urls == [paths.FRONTEND + paths.PROFILE]


def test_a_kept_league_list_needs_no_profile(tmp_path: Path) -> None:
    frontend = FakeFrontend()
    reader, _, cache = _reader(tmp_path, frontend)
    cache.set(LIST.path, leagues_xml(league_xml(KEY, "Hoops")))

    assert [league.name for league in reader.find_leagues("nba", SEASON)] == ["Hoops"]
    assert frontend.requests == []


# ── a refused session ───────────────────────────────────────────────────


@pytest.mark.parametrize("status", [401, 403, 302])
def test_a_refused_cookie_is_a_session_expired_error_and_not_retried(tmp_path: Path, status: int) -> None:
    frontend = FakeFrontend(statuses={"/teams": status})
    reader, _, _ = _reader(tmp_path, frontend)

    with pytest.raises(YahooSessionExpiredError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert len(frontend.requests) == 1, "a refusal is not worth a retry"


def test_a_refusal_is_remembered_for_that_cookie_and_not_for_a_fresh_one(tmp_path: Path) -> None:
    reader, state, cache = _reader(tmp_path, FakeFrontend(statuses={"/teams": 401}))
    with pytest.raises(YahooSessionExpiredError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert state.status().expired
    with pytest.raises(YahooSessionExpiredError):
        state.ensure_accepted()
    fresh = SessionState(cache, "A1=fresh")
    assert not fresh.status().expired
    fresh.ensure_accepted()


def test_a_scoreboard_served_stale_still_records_the_refusal(tmp_path: Path) -> None:
    """The kept copy hides the failure from the page; the status must not hide it too."""
    read = paths.scoreboard(KEY, 2)
    reader, state, cache = _reader(tmp_path, FakeFrontend(statuses={"scoreboard;week=2": 401}))
    cache.set(read.path, scoreboard_xml(), now=datetime.now(UTC) - timedelta(days=1))

    assert reader.raw(read) == scoreboard_xml()
    assert state.status().expired


def test_an_accepted_cookie_records_when_it_last_fetched(tmp_path: Path) -> None:
    reader, state, _ = _reader(tmp_path, FakeFrontend(answers={"/teams": TEAMS}))
    assert state.status().fetched_at is None

    YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    status = state.status()
    assert status.fetched_at is not None
    assert not status.expired


def test_an_outage_is_retried_then_reported_as_yahoo_being_down(tmp_path: Path) -> None:
    frontend = FakeFrontend(statuses={"/teams": 503})
    reader, state, _ = _reader(tmp_path, frontend)

    with pytest.raises(YahooUnavailableError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert len(frontend.requests) == NO_WAIT.attempts
    assert not state.status().expired


# ── the cookie stays secret ─────────────────────────────────────────────


@pytest.mark.parametrize("status", [401, 503])
def test_the_cookie_appears_in_no_log_line_or_error(tmp_path: Path, status: int) -> None:
    reader, _, _ = _reader(tmp_path, FakeFrontend(statuses={"/teams": status}))

    with (
        capture_logs(platforms.__name__, logging.DEBUG) as logs,
        pytest.raises(Exception) as raised,
    ):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    for secret in ("secret-session-value", "tokenvalue"):
        assert secret not in logs.text
        assert secret not in str(raised.value)
    assert "secret-session-value" not in stored_text(tmp_path / "cache")


# ── a refused session, renewed from the browser ─────────────────────────

FRESH = "A1=d=AQABBfresh-session-value; T=z=freshtoken"


class ByCookie:
    """Yahoo's frontend host accepting one cookie and refusing every other, keeping the cookie each request sent."""

    def __init__(self, accepted: str) -> None:
        self.accepted = accepted
        self.cookies: list[str] = []

    def get(self, url: str, *, headers: Mapping[str, str], timeout: int, allow_redirects: bool) -> FrontendResponse:
        self.cookies.append(headers["Cookie"])
        return FrontendResponse(200, TEAMS) if headers["Cookie"] == self.accepted else FrontendResponse(401, "")


def _renewing(
    tmp_path: Path, frontend: ByCookie, renewals: Renewals, budgets: dict[str, Budget]
) -> tuple[SessionResponses, SessionState]:
    """A reader wired as bootstrap wires one: each cookie in its own budget, so its pause is its own."""
    cache = DiskCache(tmp_path / "cache")
    state = SessionState(cache, COOKIE)

    def connect(cookie: str) -> BudgetedContext:
        return BudgetedContext(YahooSession(cookie, state=state, http=frontend), budgets.setdefault(cookie, Budget()))

    context = RenewingContext(COOKIE, connect=connect, state=state, renewals=renewals)
    return SessionResponses(context, state=state, cache=cache, retry=NO_WAIT), state


def _renewals(renewal: FakeRenewal) -> Renewals:
    return Renewals(renewal, current=lambda: renewal.current)


def test_a_refused_cookie_renewed_to_a_different_one_is_asked_again_exactly_once(tmp_path: Path) -> None:
    frontend, renewal = ByCookie(accepted=FRESH), FakeRenewal(current=COOKIE, fresh=FRESH)
    reader, state = _renewing(tmp_path, frontend, _renewals(renewal), {})

    teams = YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert [team.team_key for team in teams] == ["t1", "t2"]
    assert frontend.cookies == [COOKIE, FRESH]
    assert renewal.calls == 1
    status = state.status()
    assert not status.expired
    assert status.fetched_at is not None
    assert not SessionState(DiskCache(tmp_path / "cache"), FRESH).status().expired


def test_the_browser_holding_the_refused_cookie_is_not_asked_again(tmp_path: Path) -> None:
    frontend, renewal = ByCookie(accepted=FRESH), FakeRenewal(current=COOKIE, fresh=COOKIE)
    reader, state = _renewing(tmp_path, frontend, _renewals(renewal), {})

    with pytest.raises(YahooSessionExpiredError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert frontend.cookies == [COOKIE]
    assert renewal.calls == 1
    assert state.status().expired


def test_a_browser_that_cannot_be_read_fails_as_a_refusal_always_did(tmp_path: Path) -> None:
    frontend = ByCookie(accepted=FRESH)
    renewal = FakeRenewal(current=COOKIE, error=ArdiaUnavailableError("Ardia isn't running."))
    reader, state = _renewing(tmp_path, frontend, _renewals(renewal), {})

    with pytest.raises(YahooSessionExpiredError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert frontend.cookies == [COOKIE]
    assert state.status().expired


def test_a_renewed_cookie_refused_too_is_not_renewed_again(tmp_path: Path) -> None:
    frontend, renewal = ByCookie(accepted="nothing"), FakeRenewal(current=COOKIE, fresh=FRESH)
    reader, _ = _renewing(tmp_path, frontend, _renewals(renewal), {})

    with pytest.raises(YahooSessionExpiredError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert frontend.cookies == [COOKIE, FRESH]
    assert renewal.calls == 1


def test_each_refused_cookie_reaches_the_browser_once_across_the_process(tmp_path: Path) -> None:
    """Signed out in the browser, every later read finds the cookie already tried: no storm on either side."""
    frontend, renewal = ByCookie(accepted=FRESH), FakeRenewal(current=COOKIE, fresh=COOKIE)
    renewals, budgets = _renewals(renewal), {}

    for _ in range(3):
        reader, _ = _renewing(tmp_path, frontend, renewals, budgets)
        reader.forget(lambda _: True)
        with pytest.raises(YahooSessionExpiredError):
            YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert renewal.calls == 1
    assert frontend.cookies == [COOKIE], "the refused cookie's pause holds"


def test_a_cookie_replaced_meanwhile_is_tried_without_asking_the_browser() -> None:
    renewal = FakeRenewal(current=FRESH)

    assert _renewals(renewal).after_refusal(COOKIE) == FRESH
    assert renewal.calls == 0


def test_renewing_logs_no_cookie(tmp_path: Path) -> None:
    frontend, renewal = ByCookie(accepted=FRESH), FakeRenewal(current=COOKIE, fresh=FRESH)
    reader, _ = _renewing(tmp_path, frontend, _renewals(renewal), {})

    with capture_logs(platforms.__name__, logging.DEBUG) as logs:
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    assert logs.text
    for secret in ("secret-session-value", "tokenvalue", "fresh-session-value", "freshtoken"):
        assert secret not in logs.text


# ── a renewal the person asked for ──────────────────────────────────────


def _refused(tmp_path: Path) -> tuple[SessionState, DiskCache]:
    reader, state, cache = _reader(tmp_path, FakeFrontend(statuses={"/teams": 401}))
    with pytest.raises(YahooSessionExpiredError):
        YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()
    return state, cache


def test_a_requested_renewal_forgets_the_refusal_though_the_browser_holds_the_same_cookie(tmp_path: Path) -> None:
    """Signing back in can leave the same cookie accepted again: only the person renewing can say so."""
    state, cache = _refused(tmp_path)
    unpaused: list[bool] = []

    renewed = RequestedRenewal(
        FakeRenewal(current=COOKIE, fresh=COOKIE), cache=cache, unpause=lambda: unpaused.append(True)
    ).renew()

    assert not renewed.changed
    assert not state.status().expired
    state.ensure_accepted()
    assert unpaused == [True]


def test_a_requested_renewal_that_fails_keeps_the_refusal(tmp_path: Path) -> None:
    state, cache = _refused(tmp_path)
    unpaused: list[bool] = []
    renewal = RequestedRenewal(
        FakeRenewal(error=ArdiaUnavailableError("Ardia isn't running.")),
        cache=cache,
        unpause=lambda: unpaused.append(True),
    )

    with pytest.raises(ArdiaUnavailableError):
        renewal.renew()

    assert state.status().expired
    assert unpaused == []


def test_a_requested_renewal_keeps_what_yahoo_answered(tmp_path: Path) -> None:
    reader, _, cache = _reader(tmp_path, FakeFrontend(answers={"/teams": TEAMS}))
    YahooClient(LEAGUE, parsed=Parsed(), responses=reader).teams()

    RequestedRenewal(FakeRenewal(), cache=cache, unpause=lambda: None).renew()

    assert paths.teams(KEY).path in stored_text(tmp_path / "cache")
