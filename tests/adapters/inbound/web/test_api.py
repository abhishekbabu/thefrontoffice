"""Tests for the web API.

The routes own transport and error rendering, so that is what is asserted here:
which status a failure becomes, what a client is told, and that a domain model
crosses the wire unchanged. The reports themselves are the engines' tests.

Every app is built over a wiring of fakes from `support/wiring.py`: nothing is
patched, and nothing leaves the process.
"""

import socket
import threading
import time
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from support.ai import FakeAI, FakeChat
from support.reports import MOCK_FPL_REPORT
from support.settings import NOWHERE, isolated_settings
from support.simulation import FakeForecast
from support.stores import FakeAnswers, FakeMarketCallStore, FakeMoveStore
from support.wiring import FakeCapture, FakeCompetition, FakeLogin, FakeRenewal, FakeSync, entry
from support.wiring import wiring as fake_wiring

from thefrontoffice import bootstrap
from thefrontoffice.adapters.inbound.web import api as web
from thefrontoffice.application.decisions import DecisionLog, log_scope
from thefrontoffice.application.formats import CallAnswer, WireAnswer
from thefrontoffice.application.market_calls import MarketLog, market_scope
from thefrontoffice.application.scouting import scout_scope
from thefrontoffice.config.env_file import EnvFile
from thefrontoffice.config.settings import AppSettings, env_var
from thefrontoffice.domain.errors import PlatformError, PlatformUnavailableError, PortInUseError
from thefrontoffice.domain.models import (
    Action,
    ActivityMove,
    ActivityRow,
    Build,
    CandidateMove,
    CompetitionContext,
    Fixture,
    Freshness,
    GridPeriod,
    LeagueSchedule,
    LoggedMove,
    MarketRead,
    Match,
    MatchupInput,
    MoveBudget,
    MovedPlayer,
    MoveLog,
    MoveRenewal,
    Offer,
    Outlook,
    PlanInputs,
    PlanPeriod,
    PlayedWeek,
    PlayerCall,
    PlayerCard,
    PlayerDetail,
    PlayerPage,
    PlayerQuery,
    PlayerRef,
    Race,
    Remembered,
    ScheduleGrid,
    ScheduleRow,
    SeasonInput,
    SeasonResults,
    Slate,
    Stat,
    StatGroup,
    StatRow,
    StatTable,
    Summary,
    TeamNeeds,
    TeamRecord,
    TeamRef,
    TeamScore,
    TradeLog,
    TradeMarket,
    TradeProposal,
    TradeWindow,
    UsageTrends,
)
from thefrontoffice.domain.ports import LeagueRef

REGISTRY = bootstrap.registry(isolated_settings(NOWHERE))
"""The app's competitions, none of them configured: what every fake entry here borrows its identity from."""

ITEM = Action(kind="lineup", urgency="soon", title="Start A over B", reason="+2.5", key="swap:a:b")


class FakeProvider(FakeCompetition):
    """A competition with one league and one player, and a trade path; or one whose every read fails."""

    leagues = (
        LeagueRef(league_id="900", name="Work League", detail="3 of 12", url="https://fantasy.example/leagues/900"),
    )

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error

    def list_leagues(self) -> list[LeagueRef]:
        if self.error:
            raise self.error
        return super().list_leagues()

    def roster(self, league_id: str) -> list[PlayerCard]:
        if self.error:
            raise self.error
        return [PlayerCard(player_id="10", columns={"Player": "Haaland", "Pos": "FWD", "xPts": "7.4"})]

    def build_context(self, league_id: str) -> CompetitionContext:
        return CompetitionContext(prompt="prompt", tasks=[ITEM])

    def build_trade_context(self, league_id: str, proposal: TradeProposal) -> CompetitionContext:
        return CompetitionContext(prompt="prompt")


class _Wire(FakeProvider):
    """A competition whose free agents can be judged."""

    def build_wire_context(self, league_id: str, player_ids: list[str]) -> CompetitionContext:
        return CompetitionContext(prompt="\n".join(player_ids), targets={pid: pid for pid in player_ids})


def _client(provider: FakeCompetition | None = None, **wiring: Any) -> TestClient:
    """An app whose every registered competition is served by `provider`."""
    served = provider or FakeProvider()
    entries = [
        entry(
            served,
            competition=e.competition,
            platform=e.platform,
            label=e.label,
            name=e.name,
            sport=e.sport,
            needs=e.needed(),
        )
        for e in REGISTRY.entries
    ]
    return TestClient(web.create_app(fake_wiring(*entries, **wiring)))


@pytest.fixture
def client() -> TestClient:
    return _client()


# ── the competition picker ──────────────────────────────────────────────


def test_competitions_include_the_unconfigured_ones() -> None:
    """Hiding them would silently offer less than the app can do."""
    body = TestClient(web.create_app(fake_wiring(registry=REGISTRY.entries))).get("/api/competitions").json()

    assert {s["key"] for s in body} == {"nba-yahoo", "nfl-sleeper", "premier-league-fpl"}
    assert {s["sport"] for s in body} == {"basketball", "football", "soccer"}
    assert not any(s["configured"] for s in body)


def test_a_competition_says_what_it_can_do() -> None:
    body = TestClient(web.create_app(fake_wiring(registry=REGISTRY.entries))).get("/api/competitions").json()
    flags = {
        c["key"]: (c["judges_wire"], c["plans_weeks"], c["finds_trades"], c["browses_weeks"], c["browses_days"])
        for c in body
    }

    assert flags["nfl-sleeper"] == (True, True, True, True, False)
    assert flags["premier-league-fpl"] == (False, True, False, True, False)
    assert flags["nba-yahoo"][3:] == (True, True)
    assert all(c["refreshes"] and c["dates_reads"] for c in body)


# ── leagues and rosters ─────────────────────────────────────────────────


def test_leagues_are_listed(client: TestClient) -> None:
    body = client.get("/api/competitions/premier-league-fpl/leagues").json()
    assert body == [
        {
            "league_id": "900",
            "name": "Work League",
            "detail": "3 of 12",
            "url": "https://fantasy.example/leagues/900",
            "public": False,
        }
    ]


class _Refreshing(FakeProvider):
    """A competition whose kept reads of a league can be dropped."""

    def __init__(self) -> None:
        super().__init__()
        self.refreshed: list[str] = []

    def refresh(self, league_id: str) -> int:
        self.refreshed.append(league_id)
        return 7


def test_a_league_is_refreshed_through_its_provider() -> None:
    provider = _Refreshing()

    body = _client(provider).post("/api/competitions/nba-yahoo/leagues/900/refresh").json()

    assert body == {"dropped": 7}
    assert provider.refreshed == ["900"]


def test_refreshing_is_refused_where_it_is_not_offered(client: TestClient) -> None:
    response = client.post("/api/competitions/nba-yahoo/leagues/900/refresh")

    assert (response.status_code, response.json()["code"]) == (404, "unsupported")


class _Dated(FakeProvider):
    """A competition that says how current a league is."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def freshness(self, league_id: str) -> Freshness:
        self.asked.append(league_id)
        return Freshness(session="expired", synced_at=datetime(2026, 12, 1, tzinfo=UTC), stale=3)


@pytest.mark.parametrize(("renewal", "renews"), [(FakeRenewal(), True), (None, False)])
def test_a_leagues_freshness_says_whether_its_session_can_be_renewed_here(
    renewal: FakeRenewal | None, renews: bool
) -> None:
    provider = _Dated()

    body = _client(provider, renewal=renewal).get("/api/competitions/nba-yahoo/leagues/900/freshness").json()

    assert (body["session"], body["stale"], body["renews"]) == ("expired", 3, renews)
    assert body["synced_at"].startswith("2026-12-01")
    assert provider.asked == ["900"]


def test_freshness_is_refused_where_it_is_not_offered(client: TestClient) -> None:
    response = client.get("/api/competitions/nba-yahoo/leagues/900/freshness")

    assert (response.status_code, response.json()["code"]) == (404, "unsupported")


@pytest.mark.parametrize(("built", "syncs"), [(FakeSync(), True), (None, False)])
def test_a_leagues_freshness_says_whether_its_platform_syncs_now_on_request(
    built: FakeSync | None, syncs: bool
) -> None:
    with _client(_Dated(), syncs={"yahoo": lambda: built}) as client:
        body = client.get("/api/competitions/nba-yahoo/leagues/900/freshness").json()

    assert body["syncs"] is syncs


def test_sync_now_fetches_the_leagues_stale_reads_and_reports_when_it_is_done() -> None:
    sync = FakeSync(stored=7)
    client = TestClient(web.create_app(replace(fake_wiring(), syncs={"yahoo": lambda: sync})))
    before = client.get("/api/platforms/yahoo/sync").json()

    client.post("/api/platforms/yahoo/sync", params={"league": "900"})
    deadline = time.monotonic() + 5
    while (run := client.get("/api/platforms/yahoo/sync").json())[
        "status"
    ] == "running" and time.monotonic() < deadline:
        time.sleep(0.01)

    assert before["status"] == "idle"
    assert (run["status"], run["league"], run["stored"]) == ("done", "900", 7)
    assert sync.leagues == [("900",)]


def test_sync_now_is_refused_for_a_platform_with_none_or_one_set_off() -> None:
    client = TestClient(web.create_app(replace(fake_wiring(), syncs={"yahoo": lambda: None})))

    off, unknown = client.post("/api/platforms/yahoo/sync"), client.get("/api/platforms/sleeper/sync")

    assert (off.status_code, unknown.status_code) == (404, 404)


def test_the_served_app_syncs_each_platform_in_the_background_and_a_tests_does_not() -> None:
    served, tested = FakeSync(), FakeSync()

    with TestClient(web.create_app(replace(fake_wiring(), syncs={"yahoo": lambda: served}), background=True)):
        pass
    with TestClient(web.create_app(replace(fake_wiring(), syncs={"yahoo": lambda: tested}))):
        pass

    assert (served.runs, tested.runs) == (1, 0)


class _Squad(FakeProvider):
    def roster(self, league_id: str) -> list[PlayerCard]:
        return [
            PlayerCard(player_id="1", columns={"Player": "Cheap", "Price": "£4.5m"}, values={"Price": 4.5}),
            PlayerCard(player_id="2", columns={"Player": "Dear", "Price": "£15.5m"}, values={"Price": 15.5}),
            PlayerCard(player_id="3", columns={"Player": "Mid", "Price": "£9.0m"}, values={"Price": 9.0}),
        ]


def test_a_roster_is_ordered_by_the_column_asked_for_as_a_page_of_the_wire_is() -> None:
    """By the number behind the column: '£15.5m' sorted as text sits below '£9.0m'."""
    client = _client(_Squad())

    body = client.get(
        "/api/competitions/premier-league-fpl/leagues/900/roster", params={"sort": "Price", "descending": True}
    ).json()

    assert [card["player_id"] for card in body] == ["2", "3", "1"]


def test_an_unconfigured_competition_is_a_readable_409() -> None:
    """A precondition the user can fix, not a fault in the server."""
    client = TestClient(web.create_app(fake_wiring(registry=REGISTRY.entries)))

    response = client.get("/api/competitions/nba-yahoo/leagues")

    assert response.status_code == 409
    assert "YAHOO_CLIENT_ID" in response.json()["detail"]
    assert response.json()["code"] == "not_configured"


def test_an_unknown_competition_is_a_404(client: TestClient) -> None:
    response = client.get("/api/competitions/cricket/leagues")

    assert response.status_code == 404
    assert response.json()["code"] == "unknown_competition"


def test_a_team_nothing_answers_to_is_a_404_naming_it(client: TestClient) -> None:
    response = client.get("/api/competitions/nfl-sleeper/leagues/900/teams/7/roster")

    assert (response.status_code, response.json()["code"]) == (404, "not_found")
    assert "7" in response.json()["detail"] and "of yours" not in response.json()["detail"]


def test_every_code_but_the_bare_error_has_its_own_status() -> None:
    from typing import get_args

    from thefrontoffice.domain.errors import ErrorCode

    assert set(web.STATUS) == set(get_args(ErrorCode)) - {"error"}


def test_a_platform_failure_reaches_the_client_in_words() -> None:
    from thefrontoffice.adapters.outbound.platforms.sleeper.errors import SleeperAPIError

    error = SleeperAPIError("Sleeper is down")

    response = _client(FakeProvider(error)).get("/api/competitions/nfl-sleeper/leagues")

    assert response.status_code == 502
    assert response.json() == {"detail": str(error), "code": "platform_error", "remedy": None}


def test_a_domain_error_carries_a_code_the_client_can_act_on() -> None:
    """The message deliberately names no command, so the client needs this to know it can offer a button."""
    from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooLoginRequiredError

    body = _client(FakeProvider(YahooLoginRequiredError())).get("/api/competitions/nba-yahoo/leagues").json()

    assert body["code"] == YahooLoginRequiredError.code
    assert (body["remedy"]["action"], body["remedy"]["platform"]) == ("authorize", "yahoo")


def test_the_app_says_its_limits_rather_than_leaving_the_page_to_restate_them(client: TestClient) -> None:
    from thefrontoffice.application.wire import MAX_JUDGED

    limits = client.get("/api/capabilities").json()["limits"]

    assert limits == {"judged": MAX_JUDGED}


# ── reports ─────────────────────────────────────────────────────────────


def test_a_report_crosses_the_wire_as_the_domain_model() -> None:
    """No second representation to keep in step with ScoutReport."""
    body = (
        _client(ai=FakeAI(report=MOCK_FPL_REPORT))
        .post("/api/competitions/premier-league-fpl/leagues/900/judgment")
        .json()
    )

    assert body["situation"] == MOCK_FPL_REPORT.situation
    assert body["moves"][0]["action"] == "CAPTAIN"


def test_a_league_never_judged_has_no_judgment_to_show(client: TestClient) -> None:
    response = client.get("/api/competitions/premier-league-fpl/leagues/900/judgment")

    assert response.status_code == 200
    assert response.json() is None


def test_the_last_judgment_is_shown_without_running_the_model() -> None:
    answers = FakeAnswers()
    answers.save(
        scout_scope("premier-league-fpl", "900"),
        Remembered(answer=MOCK_FPL_REPORT, answered_at=datetime.now(UTC), inputs="abc"),
    )
    ai = FakeAI()

    body = _client(ai=ai, answers=answers).get("/api/competitions/premier-league-fpl/leagues/900/judgment").json()

    assert body["answer"]["strategy"] == MOCK_FPL_REPORT.strategy
    assert body["answered_at"]
    assert ai.prompts == []


def test_the_summary_is_served_without_calling_a_model() -> None:
    """The whole point: a page that waits on a model is blank while it waits."""
    from thefrontoffice.domain.models import Side, Spot, Stat, Summary

    ai = FakeAI()
    week = Summary(
        headline=[Stat(label="Week", value="4")],
        mine=Side(name="Mine", lineup=[Spot(player="P", detail="d", value="1.0")]),
    )

    body = _client(_SummaryProvider(week), ai=ai).get("/api/competitions/nfl-sleeper/leagues/L1/week").json()

    assert body["headline"][0]["label"] == "Week"
    assert body["mine"]["lineup"][0]["player"] == "P"
    assert ai.prompts == []


# ── free agents ─────────────────────────────────────────────────────────


def test_free_agents_are_judged_where_the_competition_can() -> None:
    ai = FakeAI(report=WireAnswer(calls=[CallAnswer(player_id="p1", decision="ADD", drop="B", reason="Lead back.")]))

    body = (
        _client(_Wire(), ai=ai)
        .post("/api/competitions/nfl-sleeper/leagues/900/free-agents/calls", json={"player_ids": ["p1", "p2"]})
        .json()
    )

    assert ai.prompts == ["p1\np2"]
    assert [(c["player_id"], c["decision"]) for c in body] == [("p1", "ADD")]


def test_the_kept_calls_on_free_agents_are_shown_without_judging() -> None:
    answers = FakeAnswers()
    call = PlayerCall(player_id="p1", decision="WATCH", reason="Role growing.")
    answers.save(
        "wire:nfl-sleeper:900:p1", Remembered(answer=call, answered_at=datetime.now(UTC), inputs="a different line")
    )
    ai = FakeAI()

    body = (
        _client(_Wire(), ai=ai, answers=answers)
        .get("/api/competitions/nfl-sleeper/leagues/900/free-agents/calls", params={"ids": ["p1"]})
        .json()
    )

    assert body[0]["decision"] == "WATCH" and body[0]["stale"] is True
    assert ai.prompts == []


def test_judging_free_agents_is_refused_where_it_is_not_offered(client: TestClient) -> None:
    response = client.post(
        "/api/competitions/premier-league-fpl/leagues/900/free-agents/calls", json={"player_ids": ["p1"]}
    )

    assert response.status_code == 404
    assert response.json()["code"] == "unsupported"


def test_judging_is_bounded_to_a_screen_of_players(client: TestClient) -> None:
    from thefrontoffice.application.wire import MAX_JUDGED

    ids = [f"p{i}" for i in range(MAX_JUDGED + 1)]

    assert (
        client.post("/api/competitions/nfl-sleeper/leagues/900/free-agents/calls", json={"player_ids": ids}).status_code
        == 422
    )


# ── conversations ───────────────────────────────────────────────────────


def _opened(client: TestClient) -> str:
    """The assistant's conversation in one league, as the page opens it."""
    return client.post("/api/competitions/premier-league-fpl/leagues/900/chats").json()["chat_id"]


def test_the_assistant_is_asked_with_what_is_on_screen() -> None:
    chat = FakeChat(reply="Because he has no fixture.")
    client = _client(ai=FakeAI(chat=chat))

    on_screen = [{"kind": "page", "key": "today"}, {"kind": "task", "key": ITEM.key}]
    body = client.post(
        f"/api/chats/{_opened(client)}/turns", json={"message": "Why bench him?", "on_screen": on_screen}
    ).json()

    assert body[-1] == {"role": "model", "text": "Because he has no fixture."}
    assert ITEM.title in chat.sent[0]  # the item on screen rode with the question


def test_a_question_about_an_item_since_settled_says_so(client: TestClient) -> None:
    from thefrontoffice.domain.errors import SubjectGoneError

    on_screen = [{"kind": "task", "key": "gone"}]
    response = client.post(f"/api/chats/{_opened(client)}/turns", json={"message": "Why?", "on_screen": on_screen})

    assert response.json()["code"] == SubjectGoneError.code


def test_a_turn_keeps_the_question_not_the_briefing_that_rode_with_it() -> None:
    client = _client(ai=FakeAI(chat=FakeChat(reply="Because.")))
    chat_id = _opened(client)

    body = client.post(
        f"/api/chats/{chat_id}/turns", json={"message": "Why?", "on_screen": [{"kind": "page", "key": "today"}]}
    )

    assert [t["text"] for t in body.json() if t["role"] == "you"] == ["Why?"]


@pytest.mark.parametrize(
    ("method", "path"), [("get", "/api/chats/does-not-exist"), ("post", "/api/chats/does-not-exist/turns")]
)
def test_an_expired_conversation_says_so_with_a_code_the_page_can_act_on(
    client: TestClient, method: str, path: str
) -> None:
    """Chats live in memory, so a restart loses them. The page kept the old id
    and was stuck on it: the code is what tells it to open a fresh one."""
    response = client.request(method.upper(), path, json={"message": "Hi"})

    assert (response.status_code, response.json()["code"]) == (404, "chat_expired")


def test_a_reopened_conversation_reads_back_what_was_said() -> None:
    """The server carries the conversation on, so a page reopened on it shows it rather than a blank."""
    client = _client(ai=FakeAI(chat=FakeChat(reply="Because he has no fixture.")))
    chat_id = _opened(client)
    client.post(f"/api/chats/{chat_id}/turns", json={"message": "Why bench him?"})

    turns = client.get(f"/api/chats/{chat_id}").json()

    assert [(t["role"], t["text"]) for t in turns] == [
        ("you", "Why bench him?"),
        ("model", "Because he has no fixture."),
    ]


def test_a_follow_up_answers_with_the_whole_conversation_as_the_server_holds_it() -> None:
    """The page shows what it is sent rather than appending a copy it must keep in step."""
    client = _client(ai=FakeAI(chat=FakeChat(reply="Because.")))
    chat_id = _opened(client)
    client.post(f"/api/chats/{chat_id}/turns", json={"message": "Why?"})

    body = client.post(f"/api/chats/{chat_id}/turns", json={"message": "Really?"}).json()

    assert body == client.get(f"/api/chats/{chat_id}").json()
    assert [t["text"] for t in body if t["role"] == "you"] == ["Why?", "Really?"]


def test_the_server_holds_a_bounded_number_of_conversations_dropping_the_least_recently_used() -> None:
    """Each one carries its whole history; kept for as long as the process runs, they only grow."""
    fpl = entry(FakeProvider(), competition="premier-league", platform="fpl")
    client = TestClient(web.create_app(fake_wiring(fpl), max_chats=2))
    first, second = (_opened(client) for _ in range(2))
    client.get(f"/api/chats/{first}")  # read since, so the second is now the oldest

    _opened(client)

    assert client.get(f"/api/chats/{first}").status_code == 200
    assert client.get(f"/api/chats/{second}").json()["code"] == "chat_expired"


def test_a_model_failure_is_a_bad_gateway_not_a_crash() -> None:
    client = _client(ai=FakeAI(chat=FakeChat(error=RuntimeError("quota exhausted"))))

    response = client.post(f"/api/chats/{_opened(client)}/turns", json={"message": "Why?"})

    assert (response.status_code, response.json()["code"]) == (502, "ai_failed")
    assert "quota exhausted" not in response.json()["detail"]  # a vendor's repr belongs in the log


def test_an_empty_follow_up_is_rejected(client: TestClient) -> None:
    chat_id = _opened(client)

    response = client.post(f"/api/chats/{chat_id}/turns", json={"message": ""})

    assert (response.status_code, response.json()["code"]) == (422, "invalid_request")
    assert isinstance(response.json()["detail"], str)  # one sentence, not FastAPI's field list


# ── serving the built UI ────────────────────────────────────────────────


def test_health_answers_without_reading_any_platform(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "/api/health" not in client.get("/api/openapi.json").json()["paths"]


@pytest.fixture
def built_client(tmp_path: Path) -> TestClient:
    """A client with a front end built, so the catch-all route is mounted."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>app</title>")
    return TestClient(web.create_app(fake_wiring(), dist=dist))


def test_a_view_url_returns_the_page_so_a_deep_link_loads(built_client: TestClient) -> None:
    response = built_client.get("/nfl-sleeper/900/team")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


def test_a_built_file_is_served_as_itself(built_client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "dist" / "favicon.svg").write_text("<svg/>")
    assert built_client.get("/favicon.svg").text == "<svg/>"


@pytest.mark.parametrize("escape", ["..%2Fsecret.txt", "%2E%2E/secret.txt"])
def test_a_path_climbing_out_of_the_build_never_reads_the_file_there(
    built_client: TestClient, tmp_path: Path, escape: str
) -> None:
    """dist/ sits inside the repo, beside .env; an encoded `..` must not reach it."""
    (tmp_path / "secret.txt").write_text("API_KEY=leaked")
    response = built_client.get(f"/{escape}")
    assert "leaked" not in response.text
    assert "<title>app</title>" in response.text


def test_an_unknown_api_path_is_a_404_not_the_page(built_client: TestClient) -> None:
    """Otherwise a renamed or misspelled route answers 200 with HTML, and the
    caller fails on JSON that will not parse instead of on the missing route."""
    response = built_client.get("/api/does-not-exist")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


def test_a_route_that_does_not_exist_carries_a_code_like_any_failure(client: TestClient) -> None:
    """Without the page built, the router answers itself — in the same shape."""
    response = client.get("/api/does-not-exist")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


def test_a_platform_with_no_login_is_a_404_with_its_code(client: TestClient) -> None:
    response = client.post("/api/platforms/cricket/login")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


# ── the browser sync ────────────────────────────────────────────────────

YAHOO_PAGE = {"Origin": "https://basketball.fantasysports.yahoo.com"}


def test_the_sync_plan_covers_each_league_the_bookmark_names() -> None:
    client = _client()

    plan = client.get(
        "/api/platforms/yahoo/capture/plan", params={"leagues": "466.l.1,466.l.2"}, headers=YAHOO_PAGE
    ).json()

    assert [step["league"] for step in plan["steps"]] == ["", "466.l.1", "466.l.2"]


def test_a_hand_over_is_stored_before_the_reply_says_what_landed() -> None:
    capture = FakeCapture()
    client = _client(capture=capture)
    profile = {"path": "profile", "status": 200, "body": "<x/>"}
    responses = [{"path": "leagues", "status": 200, "body": "<x/>"}]

    response = client.post(
        "/api/platforms/yahoo/capture", json={"profile": profile, "responses": responses}, headers=YAHOO_PAGE
    )

    assert response.json()["stored"] == 1
    assert [r.path for c in capture.ingested for r in c.responses] == ["leagues"]


def test_a_hand_over_carrying_anything_but_bodies_is_refused() -> None:
    """Nothing of the session is accepted, so nothing of it can be stored."""
    capture = FakeCapture()
    client = _client(capture=capture)
    profile = {"path": "profile", "status": 200, "body": "<x/>", "cookie": "Y=secret"}

    response = client.post(
        "/api/platforms/yahoo/capture", json={"profile": profile, "responses": []}, headers=YAHOO_PAGE
    )

    assert (response.status_code, response.json()["code"]) == (422, "invalid_request")
    assert capture.ingested == []


def test_a_bookmark_installed_before_the_move_still_syncs_through_the_old_paths() -> None:
    """Its code lives in the browser, so `/api/yahoo/capture` answers, through the same gate, for as long as one might."""
    capture = FakeCapture()
    client = _client(capture=capture)
    profile = {"path": "profile", "status": 200, "body": "<x/>"}

    plan = client.get("/api/yahoo/capture/plan", params={"leagues": "466.l.1"}, headers=YAHOO_PAGE)
    handed = client.post("/api/yahoo/capture", json={"profile": profile, "responses": []}, headers=YAHOO_PAGE)

    assert [step["league"] for step in plan.json()["steps"]] == ["", "466.l.1"]
    assert plan.headers["access-control-allow-origin"] == YAHOO_PAGE["Origin"]
    assert (handed.status_code, len(capture.ingested)) == (200, 1)


def test_the_old_sync_paths_stay_out_of_the_schema() -> None:
    assert not any(path.startswith("/api/yahoo/") for path in _client().get("/api/openapi.json").json()["paths"])


def test_a_platform_with_no_browser_sync_is_a_404_with_its_code(client: TestClient) -> None:
    response = client.get("/api/platforms/sleeper/capture/plan")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


# ── renewing a session from the browser ─────────────────────────────────


def test_renewing_a_session_answers_how_many_cookies_and_never_a_value() -> None:
    renewal = FakeRenewal(current="A=old", fresh="A=new")

    response = _client(renewal=renewal).post("/api/platforms/yahoo/session/refresh")

    assert (response.status_code, response.json()) == (200, {"cookies": 2, "changed": True})
    assert renewal.calls == 1
    assert "A=" not in response.text


def test_renewing_is_not_offered_without_a_browser_to_read() -> None:
    client = _client()

    response = client.post("/api/platforms/yahoo/session/refresh")

    assert (response.status_code, response.json()["code"]) == (404, "not_found")
    assert client.get("/api/platforms/yahoo/capture").json()["renews"] is False


def test_the_sync_status_says_when_the_session_can_be_renewed() -> None:
    assert _client(renewal=FakeRenewal()).get("/api/platforms/yahoo/capture").json()["renews"] is True


def test_a_failed_renewal_reaches_the_page_in_words() -> None:
    from thefrontoffice.adapters.outbound.platforms.ardia.errors import ArdiaUnavailableError

    renewal = FakeRenewal(error=ArdiaUnavailableError("Ardia isn't running."))

    body = _client(renewal=renewal).post("/api/platforms/yahoo/session/refresh").json()

    assert (body["code"], body["remedy"]["action"]) == ("platform_unavailable", "retry")


@pytest.mark.parametrize(("renewal", "action"), [(FakeRenewal(), "renew"), (None, "settings")])
def test_a_refused_session_is_renewed_in_one_click_where_the_browser_can_be_read(
    renewal: FakeRenewal | None, action: str
) -> None:
    from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooSessionExpiredError

    client = _client(FakeProvider(YahooSessionExpiredError()), renewal=renewal)

    body = client.get("/api/competitions/nba-yahoo/leagues").json()

    assert (body["code"], body["remedy"]["action"]) == ("session_expired", action)


# ── settings ────────────────────────────────────────────────────────────


def _settings_client(path: Path, **config: Any) -> TestClient:
    """A client editing a throwaway .env, with settings of its own, rather than the developer's."""
    return TestClient(web.create_app(fake_wiring(env=EnvFile(path, settings=AppSettings(_env_file=None, **config)))))


@pytest.fixture
def env_path(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text("SLEEPER_USERNAME=abhibeast\n", encoding="utf-8")
    return path


@pytest.fixture
def settings_client(env_path: Path) -> TestClient:
    return _settings_client(env_path, sleeper_username="abhibeast")


def _listed(body: list[dict[str, Any]], key: str) -> dict[str, Any]:
    """One setting out of the groups the page is sent."""
    return next(s for group in body for s in group["settings"] if s["key"] == key)


def test_a_secret_is_never_sent_to_the_client(env_path: Path) -> None:
    """There is nothing the UI can do with the characters of an API key that it
    cannot do with the fact that one is set — and a page that renders them puts
    them in screenshots."""
    response = _settings_client(env_path, groq_api_key="super-secret-value").get("/api/settings")

    entry = _listed(response.json(), "GROQ_API_KEY")
    assert (entry["secret"], entry["present"], entry["value"], entry["effective"]) == (True, True, "", "")
    assert "super-secret-value" not in response.text


def test_a_group_says_whether_its_platform_syncs_from_the_browser(settings_client: TestClient) -> None:
    """The page shows a sync's status by this flag, never by which platform the group names."""
    syncing = {group["platform"]: group["syncs"] for group in settings_client.get("/api/settings").json()}

    assert syncing["yahoo"] is True
    assert syncing["sleeper"] is False


def test_saving_writes_the_value_and_returns_the_new_state(settings_client: TestClient) -> None:
    body = settings_client.put("/api/settings", json={"values": {"FPL_ENTRY_ID": "4242"}}).json()

    assert _listed(body, "FPL_ENTRY_ID")["value"] == "4242"


def test_a_key_no_setting_reads_is_refused_with_its_name(settings_client: TestClient) -> None:
    response = settings_client.put("/api/settings", json={"values": {"GOOGLE_APIKEY": "oops"}})

    assert (response.status_code, response.json()["code"]) == (422, "unknown_setting")
    assert "GOOGLE_APIKEY" in response.json()["detail"]


def test_an_env_that_cannot_be_written_is_a_server_fault_that_says_so(tmp_path: Path) -> None:
    """A directory where the file should be: nothing the request did wrong."""
    path = tmp_path / ".env"
    path.mkdir()

    response = _settings_client(path).put("/api/settings", json={"values": {"FPL_ENTRY_ID": "4242"}})

    assert (response.status_code, response.json()["code"]) == (500, "settings_unwritable")


def test_an_env_that_cannot_be_written_is_read_and_reported_read_only(tmp_path: Path) -> None:
    """The page still shows what the environment set, and offers no save it would refuse."""
    path = tmp_path / ".env"
    path.mkdir()

    response = _settings_client(path, sleeper_username="abhibeast").get("/api/settings")

    assert response.status_code == 200
    assert not any(group["writable"] for group in response.json())
    assert _listed(response.json(), "SLEEPER_USERNAME")["effective"] == "abhibeast"


def _model_key_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, Path, dict[str, str]]:
    """The app as bootstrap wires it, over a throwaway .env, and a value for every model key.

    The loop the Settings page exists for: typed in, written to .env, never read
    back, and in effect on the next request with no restart. The settings are
    the test's own; a save reloads them from the file and the environment, so
    no model key in this shell may leak in.
    """
    for field in ("gemini_api_key", "groq_api_key", "openrouter_api_key"):
        monkeypatch.delenv(env_var(field), raising=False)
    path = tmp_path / ".env"
    path.write_text("SLEEPER_USERNAME=abhibeast\n", encoding="utf-8")
    wiring = bootstrap.wiring(isolated_settings(tmp_path, sleeper_username="abhibeast"), env=path)
    keys = {env_var(field): f"{field}-value" for field in ("gemini_api_key", "groq_api_key", "openrouter_api_key")}
    return TestClient(web.create_app(wiring)), path, keys


def test_saving_a_model_key_turns_analysis_on_without_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, keys = _model_key_client(tmp_path, monkeypatch)
    assert client.get("/api/capabilities").json()["ai"] is False

    client.put("/api/settings", json={"values": keys})

    assert client.get("/api/capabilities").json()["ai"] is True


# ── the Yahoo handshake, driven from the UI ─────────────────────────────


def _settled(client: TestClient) -> dict[str, str]:
    """The handshake's state once it has stopped running."""
    deadline = time.monotonic() + 5
    while (state := client.get("/api/platforms/yahoo/login").json())[
        "status"
    ] == "running" and time.monotonic() < deadline:
        time.sleep(0.01)
    return state


def test_starting_the_handshake_returns_at_once() -> None:
    """It waits on a person and a browser tab; no request can hold that open."""
    clicked = threading.Event()
    client = TestClient(web.create_app(fake_wiring(login=FakeLogin(hold=clicked))))
    try:
        assert client.post("/api/platforms/yahoo/login").json()["status"] == "running"
    finally:
        clicked.set()


def test_a_second_start_does_not_open_a_second_browser_tab() -> None:
    clicked = threading.Event()
    login = FakeLogin(hold=clicked)
    client = TestClient(web.create_app(fake_wiring(login=login)))
    try:
        client.post("/api/platforms/yahoo/login")
        client.post("/api/platforms/yahoo/login")
    finally:
        clicked.set()
    _settled(client)

    assert login.logins == [True]


def test_a_previous_outcome_does_not_leak_into_a_new_attempt() -> None:
    """A stale "ok" would report success before anyone had clicked anything."""
    clicked = threading.Event()
    clicked.set()
    client = TestClient(web.create_app(fake_wiring(login=FakeLogin(hold=clicked))))
    client.post("/api/platforms/yahoo/login")
    assert _settled(client)["status"] == "ok"

    clicked.clear()
    try:
        assert client.post("/api/platforms/yahoo/login").json()["status"] == "running"
    finally:
        clicked.set()


def test_a_failed_handshake_is_reported_in_the_domains_words() -> None:
    from thefrontoffice.adapters.outbound.platforms.yahoo.errors import YahooAuthError

    client = TestClient(web.create_app(fake_wiring(login=FakeLogin(error=YahooAuthError()))))
    client.post("/api/platforms/yahoo/login")

    state = _settled(client)

    assert (state["status"], state["detail"]) == ("failed", str(YahooAuthError()))


def test_success_is_only_reported_once_the_grant_is_verified() -> None:
    """A login that completes and hands back an inert token is not a success."""
    login = FakeLogin()
    client = TestClient(web.create_app(fake_wiring(login=login)))
    client.post("/api/platforms/yahoo/login")

    assert _settled(client)["status"] == "ok"
    assert login.verified.is_set()


# ── deciding about to-do items ──────────────────────────────────────────


class _SummaryProvider(FakeProvider):
    def __init__(self, summary: Summary | None) -> None:
        super().__init__()
        self._summary = summary or Summary()

    def summary(self, league_id: str) -> Summary:
        return self._summary


def _week_with_one_item() -> TestClient:
    from thefrontoffice.domain.models import Summary

    return _client(_SummaryProvider(Summary(actions=[ITEM])))


def test_a_dismissed_item_comes_back_marked_rather_than_gone() -> None:
    """Marked, so the page can hide it and still offer it back — and the decision answers with that same mark."""
    client = _week_with_one_item()

    kept = client.post(
        "/api/competitions/nfl-sleeper/leagues/L1/items",
        json={"key": ITEM.key, "decision": "dismiss", "fingerprint": ITEM.fingerprint},
    ).json()
    [shown] = client.get("/api/competitions/nfl-sleeper/leagues/L1/week").json()["actions"]

    assert kept == shown["mark"]
    assert shown["mark"]["hidden"] == "dismissed"


def test_the_week_carries_the_last_verdict_on_each_item() -> None:
    """Joined on the server, so the page shows what it is sent rather than matching keys itself."""
    from thefrontoffice.domain.models import Summary, TaskVerdict

    verdict = TaskVerdict(task="T1", decision="WAIT", reason="His status is due Sunday.")
    answers = FakeAnswers()
    judged = MOCK_FPL_REPORT.model_copy(update={"tasks": [ITEM.model_copy(update={"verdict": verdict})]})
    answers.save(scout_scope("nfl-sleeper", "L1"), Remembered(answer=judged, answered_at=datetime.now(UTC), inputs=""))
    changed = ITEM.model_copy(update={"reason": "+6.0"})

    [shown] = (
        _client(_SummaryProvider(Summary(actions=[changed])), answers=answers)
        .get("/api/competitions/nfl-sleeper/leagues/L1/week")
        .json()["actions"]
    )

    assert (shown["verdict"]["decision"], shown["stale"]) == ("WAIT", True)


# ── the moves you made ──────────────────────────────────────────────────

MADE = LoggedMove(
    key="swap:a:b",
    kind="lineup",
    title="Start A over B",
    reason="+2.5",
    into=[MovedPlayer(player_id="a", name="A")],
    suggested_at=datetime(2026, 12, 6, tzinfo=UTC),
    made_at=datetime(2026, 12, 7, tzinfo=UTC),
    week=13,
)


class _Scoring(FakeProvider):
    def scored_since(self, league_id: str, player_ids: Sequence[str], week: int) -> dict[str, Stat]:
        return {"a": Stat(label="Since", value="20.0 pts in 2 games")}


def _logged() -> DecisionLog:
    store = FakeMoveStore()
    store.save(log_scope("nfl-sleeper", "900"), [MADE])
    return DecisionLog(store)


def test_the_moves_you_made_carry_how_they_went_where_the_competition_can_say() -> None:
    [move] = _client(_Scoring(), log=_logged()).get("/api/competitions/nfl-sleeper/leagues/900/moves").json()

    assert (move["key"], [s["value"] for s in move["outcome"]]) == ("swap:a:b", ["20.0 pts in 2 games"])


def test_the_moves_you_made_are_listed_as_kept_where_it_cannot() -> None:
    [move] = _client(log=_logged()).get("/api/competitions/nfl-sleeper/leagues/900/moves").json()

    assert move["outcome"] == []


def test_no_log_kept_is_no_moves(client: TestClient) -> None:
    assert client.get("/api/competitions/nfl-sleeper/leagues/900/moves").json() == []


# ── how good the calls have been ────────────────────────────────────────


def test_the_accuracy_page_grades_the_streamers_made_and_has_no_chances_where_weeks_are_not_forecast() -> None:
    streamer = MADE.model_copy(update={"kind": "waiver", "pickup": "streamer"})
    store = FakeMoveStore()
    store.save(log_scope("nfl-sleeper", "900"), [streamer])

    body = _client(log=DecisionLog(store)).get("/api/competitions/nfl-sleeper/leagues/900/accuracy").json()

    assert body["weeks"] is None
    assert [(g["kind"], g["made"], g["graded"]) for g in body["grades"]] == [("streamer", 1, 0)]


# ── the inbox across leagues ────────────────────────────────────────────


def test_the_inbox_lists_each_leagues_pressing_items_with_their_chance_in_words() -> None:
    priced = ITEM.model_copy(update={"win_change": 0.03})

    body = _client(_SummaryProvider(Summary(actions=[priced]))).get("/api/inbox").json()

    assert {(i["key"], i["league_id"], i["league"]) for i in body["items"]} >= {("nfl-sleeper", "900", "Work League")}
    assert all(i["action"]["chance"]["tone"] == "good" for i in body["items"])
    assert ("nfl-sleeper", "900") in {(s["key"], s["league_id"]) for s in body["leagues"]}
    assert body["failures"] == []


def test_a_pinned_league_heads_the_inbox_and_unpinning_it_puts_it_back() -> None:
    client = _client(_SummaryProvider(Summary()))
    last = client.get("/api/inbox").json()["leagues"][-1]
    pin = {"key": last["key"], "league_id": last["league_id"]}

    pinned = client.post("/api/pins", json={**pin, "pinned": True}).json()
    first = client.get("/api/inbox").json()["leagues"][0]

    assert pinned == {"leagues": [pin]}
    assert client.get("/api/pins").json() == pinned
    assert ({"key": first["key"], "league_id": first["league_id"]}, first["pinned"]) == (pin, True)
    assert client.post("/api/pins", json={**pin, "pinned": False}).json() == {"leagues": []}


def test_a_league_that_fails_is_reported_beside_the_inbox_as_any_failure_is() -> None:
    body = _client(FakeProvider(PlatformUnavailableError("Sleeper"))).get("/api/inbox").json()

    assert body["items"] == []
    assert {f["error"]["code"] for f in body["failures"]} == {"platform_unavailable"}
    assert all(f["league_id"] == "" for f in body["failures"])


def test_each_league_carries_its_stream_priced_and_never_dropping_an_untouchable() -> None:
    add = Action(
        kind="waiver",
        urgency="soon",
        title="Add A, drop B",
        reason="",
        key="stream:a:b",
        player_id="a",
        drop="b",
        pickup="streamer",
        win_change=0.03,
    )
    client = _client(_SummaryProvider(Summary(actions=[add])))
    league = next(s for s in client.get("/api/inbox").json()["leagues"] if s["key"] == "nfl-sleeper")

    client.post(
        f"/api/competitions/nfl-sleeper/leagues/{league['league_id']}/untouchables",
        json={"player_id": "b", "untouchable": True},
    )
    after = next(s for s in client.get("/api/inbox").json()["leagues"] if s["key"] == "nfl-sleeper")

    assert (league["stream"]["key"], league["stream"]["pickup"], league["stream"]["chance"]["tone"]) == (
        "stream:a:b",
        "streamer",
        "good",
    )
    assert after["stream"] is None


# ── untouchables ────────────────────────────────────────────────────────

UNTOUCHABLES = "/api/competitions/nfl-sleeper/leagues/L1/untouchables"


class _Held(FakeProvider):
    """A competition whose roster is these players, or whose roster will not load."""

    def __init__(self, *player_ids: str, error: Exception | None = None) -> None:
        super().__init__()
        self.held = player_ids
        self.roster_error = error

    def roster(self, league_id: str) -> list[PlayerCard]:
        if self.roster_error:
            raise self.roster_error
        return [PlayerCard(player_id=pid, columns={"Player": pid}) for pid in self.held]


def test_a_league_with_nobody_marked_has_no_untouchables(client: TestClient) -> None:
    assert client.get(UNTOUCHABLES).json() == {"player_ids": []}


def test_a_mark_answers_with_every_untouchable_and_is_read_back() -> None:
    client = _client(_Held("4881", "9509"))

    client.post(UNTOUCHABLES, json={"player_id": "4881", "untouchable": True})
    marked = client.post(UNTOUCHABLES, json={"player_id": "9509", "untouchable": True}).json()

    assert marked == {"player_ids": ["4881", "9509"]}
    assert client.get(UNTOUCHABLES).json() == marked


def test_clearing_a_mark_leaves_the_others_and_no_other_league_has_them() -> None:
    client = _client()
    client.post(UNTOUCHABLES, json={"player_id": "4881", "untouchable": True})
    client.post(UNTOUCHABLES, json={"player_id": "9509", "untouchable": True})

    cleared = client.post(UNTOUCHABLES, json={"player_id": "4881", "untouchable": False}).json()

    assert cleared == {"player_ids": ["9509"]}
    assert client.get("/api/competitions/nfl-sleeper/leagues/L2/untouchables").json() == {"player_ids": []}


def test_reading_the_marks_hides_a_player_no_longer_yours_and_deletes_no_mark() -> None:
    """A GET never writes: a roster read short today must not cost the manager a mark he made."""
    client = _client(_Held("4881"))
    client.post(UNTOUCHABLES, json={"player_id": "4881", "untouchable": True})
    client.post(UNTOUCHABLES, json={"player_id": "9509", "untouchable": True})

    assert client.get(UNTOUCHABLES).json() == {"player_ids": ["4881"]}
    assert client.post(UNTOUCHABLES, json={"player_id": "1", "untouchable": False}).json() == {
        "player_ids": ["4881", "9509"]
    }


def test_a_roster_that_will_not_load_or_reads_empty_drops_no_mark() -> None:
    for provider in (_Held(error=PlatformError("down")), _Held()):
        client = _client(provider)
        client.post(UNTOUCHABLES, json={"player_id": "4881", "untouchable": True})

        assert client.get(UNTOUCHABLES).json() == {"player_ids": ["4881"]}


def test_a_mark_naming_nobody_is_refused(client: TestClient) -> None:
    assert client.post(UNTOUCHABLES, json={"player_id": "", "untouchable": True}).status_code == 422


# ── planned moves ───────────────────────────────────────────────────────

PLANS = "/api/competitions/nfl-sleeper/leagues/L1/plans"


def test_a_planned_move_is_kept_listed_and_removed(client: TestClient) -> None:
    day = (datetime.now(UTC).date() + timedelta(days=7)).isoformat()

    [move] = client.post(PLANS, json={"day": day, "drop_id": "4881", "returning": "Brock Bowers"}).json()["moves"]

    assert (move["day"], move["drop_id"], move["returning"]) == (day, "4881", "Brock Bowers")
    assert client.get(PLANS).json()["moves"] == [move]
    [edited] = client.put(f"{PLANS}/{move['move_id']}", json={"day": day, "add_id": "9"}).json()["moves"]
    assert (edited["move_id"], edited["add_id"], edited["drop_id"]) == (move["move_id"], "9", "")
    assert client.delete(f"{PLANS}/{move['move_id']}").json() == {"moves": [], "move": "waiver"}
    assert client.delete(f"{PLANS}/{move['move_id']}").status_code == 404


def test_a_planned_drop_of_an_untouchable_or_of_nobody_is_refused(client: TestClient) -> None:
    day = (datetime.now(UTC).date() + timedelta(days=7)).isoformat()
    client.post(UNTOUCHABLES, json={"player_id": "4881", "untouchable": True})

    refused = client.post(PLANS, json={"day": day, "drop_id": "4881"})
    assert (refused.status_code, "untouchable" in refused.text) == (422, True)
    assert client.post(PLANS, json={"day": day}).status_code == 422


def test_a_bare_competition_names_no_route() -> None:
    """A route is addressed by its entry's key: 'nfl' alone stops naming one once a second platform carries it."""
    response = _week_with_one_item().get("/api/competitions/nfl/leagues/L1/week")

    assert (response.status_code, response.json()["code"]) == (404, "unknown_competition")


# ── the week, simulated ─────────────────────────────────────────────────


class _ForecastProvider(FakeForecast, _SummaryProvider):
    """A provider whose matchup can be simulated, or whose forecast fails."""

    def __init__(self, summary: Summary | None, error: Exception | None = None) -> None:
        _SummaryProvider.__init__(self, summary)
        FakeForecast.__init__(self, error)

    def matchup(self, candidates: Sequence[str]) -> MatchupInput:
        from thefrontoffice.domain.models import MatchupInput, Outcomes

        return MatchupInput(mine=(Outcomes("a", "A", 20.0, (20.0,)),), theirs=(Outcomes("b", "B", 10.0, (10.0,)),))


class _WireProvider(_ForecastProvider):
    """A forecastable provider with two free agents, one of whom can start."""

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        from thefrontoffice.domain.models import PlayerPage

        self.query = query
        return PlayerPage(
            players=[PlayerCard(player_id=pid, columns={"Player": pid}) for pid in ("bench", "starter")], total=2
        )

    def matchup(self, candidates: Sequence[str]) -> MatchupInput:
        from thefrontoffice.domain.models import LineupMove, MatchupInput, Outcomes

        mine = Outcomes("a", "A", 10.0, (10.0,))
        moves = tuple(
            LineupMove(f"{c}>a", f"Start {c}", ("a",), (Outcomes(c, c, 20.0, (20.0,)),))
            for c in candidates
            if c == "starter"
        )
        return MatchupInput(mine=(mine,), theirs=(Outcomes("b", "B", 15.0, (15.0,)),), moves=moves)


def test_free_agents_carry_what_each_does_to_the_chance() -> None:
    client = _client(_WireProvider(None))

    rows = {
        p["player_id"]: p for p in client.get("/api/competitions/nfl-sleeper/leagues/L1/free-agents").json()["players"]
    }

    assert rows["starter"]["values"]["Win"] == 1.0  # a sure loss turned a sure win
    assert rows["bench"]["columns"]["Win"] == "—"


def test_a_free_agent_page_is_bounded_as_the_query_is() -> None:
    response = _client(_WireProvider(None)).get("/api/competitions/nfl-sleeper/leagues/L1/free-agents?limit=500")

    assert response.status_code == 422


def test_a_free_agent_page_reads_its_filters_from_the_query_string() -> None:
    provider = _WireProvider(None)
    url = "/api/competitions/nfl-sleeper/leagues/L1/free-agents?pickup=keeper&ids=a&ids=b"

    assert _client(provider).get(url).status_code == 200
    assert (provider.query.pickup, provider.query.ids) == ("keeper", ["a", "b"])


class _SeasonProvider(_SummaryProvider):
    """A provider whose season can be simulated, or whose simulation fails."""

    def __init__(self, summary: Summary | None, error: Exception | None = None, *, closed: bool = False) -> None:
        super().__init__(summary)
        self.error = error
        self.closed = closed

    def trade_window(self, league_id: str) -> TradeWindow:
        from datetime import date

        if self.closed:
            return TradeWindow(open=False, closed_because="deadline_passed", deadline=date(2026, 11, 22))
        return TradeWindow(open=True)

    def season_input(self, league_id: str) -> SeasonInput:
        from thefrontoffice.domain.models import SeasonInput, TeamRecord

        if self.error:
            raise self.error
        teams = (TeamRecord("1", "Me", 6, 0, 0, 900.0), TeamRecord("2", "Them", 0, 6, 0, 500.0))
        return SeasonInput(teams=teams, fixtures=(), scoring=(), spots=1, mine="1", week=7)

    def trade_market(self, league_id: str, build: Build | None = None) -> TradeMarket:
        from thefrontoffice.domain.models import (
            Fixture,
            SeasonInput,
            TeamRecord,
            TeamWeek,
            TradeMarket,
            TradeOption,
        )

        # Level, with one game left between them: whoever is stronger in it goes through.
        teams = (TeamRecord("1", "Me", 3, 3, 0, 900.0), TeamRecord("2", "Them", 3, 3, 0, 900.0))
        even = (TeamWeek("1", 8, 100.0, 20.0), TeamWeek("2", 8, 100.0, 20.0))
        season = SeasonInput(teams=teams, fixtures=(Fixture(8, "1", "2"),), scoring=even, spots=1, mine="1", week=7)
        rows = (TeamWeek("1", 8, 120.0, 20.0), TeamWeek("2", 8, 100.0, 20.0))
        option = TradeOption(
            "2",
            ("A (QB)",),
            ("B (WR)",),
            points=20.0,
            their_points=1.0,
            scoring=rows,
            giving_ids=("a",),
            receiving_ids=("b",),
        )
        return TradeMarket(season=season, options=(option,), regular_weeks=1, playoff_weeks=0)

    def offer_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket:
        self.offered = offer
        return self.trade_market(league_id)

    def counter_market(self, league_id: str, offer: Offer, build: Build | None = None) -> TradeMarket:
        return self.trade_market(league_id)

    def shop_market(
        self, league_id: str, player_id: str, team_id: str | None = None, build: Build | None = None
    ) -> TradeMarket | None:
        self.shopped = (player_id, team_id)
        if self.closed:
            return None
        return self.trade_market(league_id)

    def trades_made(self, league_id: str) -> TradeLog:
        from datetime import UTC, datetime

        from thefrontoffice.domain.models import LoggedTrade, TradedSide

        gave = TradedSide(players=["A"], player_ids=["a"], scored=10.0, games=2)
        got = TradedSide(players=["B"], player_ids=["b"], scored=31.0, games=2)
        made = LoggedTrade(when=datetime(2099, 1, 1, tzinfo=UTC), team_id="2", team="Them", gave=gave, got=got)
        return TradeLog(trades=[made])

    def schedule(self, league_id: str) -> LeagueSchedule:
        from thefrontoffice.domain.models import LeagueSchedule, StandingRow

        return LeagueSchedule(standings=[StandingRow(rank=1, name="Me", team_id="1")])


def test_trades_are_priced_in_playoff_chance() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary()))

    [idea] = client.get("/api/competitions/nfl-sleeper/leagues/L1/trades").json()["ideas"]

    assert (idea["team"], idea["giving"], idea["receiving"]) == ("Them", ["A (QB)"], ["B (WR)"])
    assert idea["playoffs_change"] > 0


def test_an_offer_received_is_priced_and_called_with_the_untouchables_it_asks_for() -> None:
    from thefrontoffice.domain.models import Summary, UntouchableMark

    provider = _SeasonProvider(Summary())
    client = _client(provider)
    league = "/api/competitions/nfl-sleeper/leagues/L1"
    client.post(f"{league}/untouchables", json=UntouchableMark(player_id="a", untouchable=True).model_dump())

    verdict = client.get(f"{league}/trades/offer", params={"team_id": "2", "giving_ids": ["a"], "receiving_ids": ["b"]})

    body = verdict.json()
    assert (body["call"], body["idea"]["team"], body["untouchable"]) == ("accept", "Them", ["A (QB)"])
    assert provider.offered == Offer(team_id="2", giving_ids=["a"], receiving_ids=["b"])


def test_an_offer_is_countered_with_the_trades_worth_sending_back() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary()))
    params = {"team_id": "2", "giving_ids": ["a"], "receiving_ids": ["b"]}

    body = client.get("/api/competitions/nfl-sleeper/leagues/L1/trades/offer/counters", params=params).json()

    [counter] = body["counters"]
    assert (counter["idea"]["team"], counter["pitch"]) == ("Them", [])


def test_a_player_is_shopped_with_each_target_called_as_an_offer() -> None:
    from thefrontoffice.domain.models import Summary

    provider = _SeasonProvider(Summary())
    params = {"player_id": "a", "team_id": "2"}

    body = _client(provider).get("/api/competitions/nfl-sleeper/leagues/L1/trades/shop", params=params).json()

    [target] = body["targets"]
    assert (body["player"], target["call"], target["idea"]["team"]) == ("A (QB)", "accept", "Them")
    assert provider.shopped == ("a", "2")


class _CalledRoster(_SeasonProvider):
    """A roster with a strong sell-high call on it, under a window open or closed."""

    def roster(self, league_id: str) -> list[PlayerCard]:
        from thefrontoffice.domain.models import MARKET_COLUMN, MarketRead

        hot = MarketRead(call="sell_high", recent=24.1, season=18.0, measure="pts", strong=True)
        return [PlayerCard(player_id="a", columns={"Player": "A", MARKET_COLUMN: hot.label}, market=hot)]


@pytest.mark.parametrize("closed", [False, True])
def test_a_roster_says_its_calls_as_form_only_while_the_league_takes_no_trades(closed: bool) -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_CalledRoster(Summary(), closed=closed))

    [card] = client.get("/api/competitions/nfl-sleeper/leagues/L1/roster").json()

    assert card["market"]["trading"] is not closed
    assert card["columns"]["Form" if closed else "Trade"] == card["market"]["label"]


class _CalledEverywhere(_CalledRoster):
    """The same sell-high call on every answer that carries one: rosters, the wire, the drawer and its tabs."""

    def _detail(self, league_id: str, player_id: str) -> PlayerDetail:
        market = self.roster(league_id)[0].market
        return PlayerDetail(player_id=player_id, name=player_id.upper(), position="QB", team="DET", market=market)

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        return self._detail(league_id, player_id)

    def player_tab(self, league_id: str, player_id: str, tab: str) -> PlayerDetail:
        return self._detail(league_id, player_id)

    def roster_of(self, league_id: str, team_id: str) -> list[PlayerCard]:
        return self.roster(league_id)

    def free_agents(self, league_id: str, query: PlayerQuery) -> PlayerPage:
        return PlayerPage(players=self.roster(league_id), total=1)


CALLED = {
    "/roster": lambda body: [card["market"] for card in body],
    "/teams/2/roster": lambda body: [card["market"] for card in body],
    "/free-agents": lambda body: [card["market"] for card in body["players"]],
    "/players/a": lambda body: [body["market"]],
    "/players/a/tabs/news": lambda body: [body["market"]],
    "/compare?ids=a&ids=b": lambda body: [player["market"] for player in body["players"]],
}
"""Each answer carrying a call on a player's price, and where in it the calls are."""


@pytest.mark.parametrize("closed", [False, True])
def test_every_answer_says_a_call_alike_by_the_trade_window(closed: bool) -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_CalledEverywhere(Summary(), closed=closed))
    league = "/api/competitions/nfl-sleeper/leagues/L1"

    said = {path: read(client.get(f"{league}{path}").json()) for path, read in CALLED.items()}

    labels = {(call["trading"], call["label"]) for calls in said.values() for call in calls}
    assert len(labels) == 1
    assert labels.pop()[0] is not closed


def test_every_route_answering_with_a_call_is_held_to_the_window() -> None:
    """A route added whose answer carries `MarketRead` has to join `CALLED`, and so go through `Wiring.calls`."""
    from typing import get_args

    from fastapi.routing import APIRoute
    from pydantic import BaseModel

    from thefrontoffice.adapters.inbound.web.routes import ROUTERS
    from thefrontoffice.domain.models import MarketRead

    def carries(annotation: object, seen: set[type]) -> bool:
        if annotation is MarketRead or any(carries(arg, seen) for arg in get_args(annotation)):
            return True
        if isinstance(annotation, type) and issubclass(annotation, BaseModel) and annotation not in seen:
            seen.add(annotation)
            return any(carries(field.annotation, seen) for field in annotation.model_fields.values())
        return False

    prefix = "/api/competitions/{key}/leagues/{league_id}"
    carrying = {
        route.path.removeprefix(prefix)
        for router in ROUTERS
        for route in router.routes
        if isinstance(route, APIRoute) and route.response_model is not None and carries(route.response_model, set())
    }

    assert carrying == {
        "/roster",
        "/teams/{team_id}/roster",
        "/free-agents",
        "/players/{player_id}",
        "/players/{player_id}/tabs/{tab}",
        "/compare",
    }
    assert len(CALLED) == len(carrying)


def test_the_trade_window_comes_back_as_the_provider_reads_it() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary(), closed=True))
    league = "/api/competitions/nfl-sleeper/leagues/L1"

    window = client.get(f"{league}/trades/window").json()
    trades = client.get(f"{league}/trades").json()

    assert (window["open"], window["closed_because"], window["deadline"]) == (False, "deadline_passed", "2026-11-22")
    assert (trades["ideas"], trades["window"]) == ([], window)


def test_shopping_a_closed_league_is_refused_as_trading_closed() -> None:
    from thefrontoffice.domain.models import Summary

    response = _client(_SeasonProvider(Summary(), closed=True)).get(
        "/api/competitions/nfl-sleeper/leagues/L1/trades/shop", params={"player_id": "a"}
    )

    assert (response.status_code, response.json()["code"]) == (409, "trading_closed")


def test_an_offer_with_an_empty_side_is_refused() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary()))

    response = client.get("/api/competitions/nfl-sleeper/leagues/L1/trades/offer", params={"team_id": "2"})

    assert response.status_code == 422


def test_a_trade_made_is_logged_beside_the_call_on_it_as_an_offer() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary()))
    league = "/api/competitions/nfl-sleeper/leagues/L1"
    recorded = client.post(f"{league}/trades/offer", json={"team_id": "2", "giving_ids": ["a"], "receiving_ids": ["b"]})

    [trade] = client.get(f"{league}/trades/log").json()["trades"]

    assert recorded.json()["call"] == "accept"
    assert (trade["team"], trade["got"]["scored"], trade["verdict"]["call"]) == ("Them", 31.0, "accept")


def test_an_offer_only_looked_at_leaves_the_trade_log_without_a_call() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary()))
    league = "/api/competitions/nfl-sleeper/leagues/L1"
    looked = client.get(f"{league}/trades/offer", params={"team_id": "2", "giving_ids": ["a"], "receiving_ids": ["b"]})

    [trade] = client.get(f"{league}/trades/log").json()["trades"]

    assert looked.json()["call"] == "accept"
    assert trade["verdict"] is None


class _NeedsProvider(_SummaryProvider):
    def team_needs(self, league_id: str) -> list[TeamNeeds]:
        return [TeamNeeds(team_id="2", team="Them", format="categories", weak=["FT%"], spare=["REB"])]


def test_each_teams_needs_come_back_as_the_provider_reads_them() -> None:
    from thefrontoffice.domain.models import Summary

    [needs] = _client(_NeedsProvider(Summary())).get("/api/competitions/nba-yahoo/leagues/L1/teams/needs").json()

    assert (needs["team"], needs["weak"], needs["spare"]) == ("Them", ["FT%"], ["REB"])


def test_a_competition_that_reads_no_needs_refuses_them() -> None:
    from thefrontoffice.domain.models import Summary

    response = _client(_SummaryProvider(Summary())).get("/api/competitions/nba-yahoo/leagues/L1/teams/needs")

    assert response.json()["code"] == "unsupported"


class _MoveLogProvider(_SummaryProvider):
    def move_log(self, league_id: str) -> MoveLog:
        claim = ActivityMove(player_id="p", player="P", position="WR", change="added", manager="Them")
        return MoveLog(
            moves=[ActivityRow(what="Waiver", moves=[claim], bid_value=8)],
            weeks=2,
            teams=[TeamRef(team_id="1", name="Me"), TeamRef(team_id="2", name="Them")],
        )


def test_each_managers_profile_and_the_leagues_bids_come_from_its_move_log() -> None:
    from thefrontoffice.domain.models import Summary

    body = _client(_MoveLogProvider(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/teams/managers").json()

    assert {p["team"]: p["adds"] for p in body["profiles"]} == {"Me": 0, "Them": 1}
    assert [(b["position"], b["top"]) for b in body["bids"]] == [("WR", 8)]


def test_a_competition_without_a_move_log_refuses_profiles() -> None:
    from thefrontoffice.domain.models import Summary

    response = _client(_SummaryProvider(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/teams/managers")

    assert response.json()["code"] == "unsupported"


class _TrendProvider(_SummaryProvider):
    def usage_trends(self, league_id: str) -> UsageTrends:
        from thefrontoffice.domain.models.trends import opportunity, trend

        minutes = opportunity("Min", 31.0, 21.0, step=4.0, run=[20.0, 31.0])
        return UsageTrends(
            recent="last 5 games",
            season="season",
            trends=[trend(player_id="p1", name="Kel'el Ware", held="free", games=5, measures=[minutes])],
        )


def test_usage_trends_come_back_as_the_provider_reads_them() -> None:
    from thefrontoffice.domain.models import Summary

    board = _client(_TrendProvider(Summary())).get("/api/competitions/nba-yahoo/leagues/L1/players/trends").json()

    [row] = board["trends"]
    assert (row["player_id"], row["held"], row["measures"][0]["way"]) == ("p1", "free", "up")


def test_a_competition_that_reads_no_trends_refuses_them() -> None:
    from thefrontoffice.domain.models import Summary

    response = _client(_SummaryProvider(Summary())).get("/api/competitions/nba-yahoo/leagues/L1/players/trends")

    assert response.json()["code"] == "unsupported"


class _OutlookProvider(_SummaryProvider):
    def weeks_ahead(self, league_id: str, team_id: str = "") -> Outlook:
        from thefrontoffice.domain.models import WeekAhead

        week = WeekAhead(
            week=8, points=98.0, short_by=23.0, missing=["A (bye)"], short=True, fix="Pick up B", gain=12.0
        )
        return Outlook(usual=121.0 if not team_id else 99.0, weeks=[week])


def test_another_teams_weeks_ahead_are_read_under_that_team() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_OutlookProvider(Summary()))

    assert client.get("/api/competitions/nfl-sleeper/leagues/L1/teams/T2/outlook").json()["usual"] == 99.0


def test_the_weeks_ahead_come_back_with_their_fixes() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_OutlookProvider(Summary()))

    outlook = client.get("/api/competitions/nfl-sleeper/leagues/L1/outlook").json()
    [week] = outlook["weeks"]

    assert outlook["usual"] == 121.0
    assert (week["week"], week["short"], week["short_by"], week["gain"]) == (8, True, 23.0, 12.0)


class _Planned(_SummaryProvider):
    """A competition whose moves are planned over periods: one move worth two a period for three periods."""

    def plan_inputs(self, league_id: str) -> PlanInputs:
        allowance = MoveBudget(kind="adds", amount=1, limit=1)
        return PlanInputs(
            periods=[PlanPeriod(period=w, label=f"Week {w}", base=100.0) for w in (8, 9, 10)],
            candidates=[
                CandidateMove(
                    move_id="m", title="A for B", add_id="a", add_name="A", drop_id="b", drop_name="B", gains=[2, 2, 2]
                )
            ],
            allowance=allowance,
            renewal=MoveRenewal(per_period=1, rolls=False),
            budget=[allowance],
        )


def test_the_planner_answers_with_the_best_schedule_over_the_periods() -> None:
    from thefrontoffice.domain.models import Summary

    body = _client(_Planned(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/planner").json()

    assert (body["span"], body["best"]["gain"]) == ("Week 8–10", 6.0)
    assert [len(step["moves"]) for step in body["best"]["steps"]] == [1, 0, 0]


class _LuckProvider(_SummaryProvider):
    def season_results(self, league_id: str) -> SeasonResults:
        week = PlayedWeek(
            week=1,
            scores=(TeamScore("1", "2", points=80.0), TeamScore("2", "1", points=90.0), TeamScore("3", points=70.0)),
        )
        return SeasonResults(mine="1", names={"1": "Me", "2": "Them", "3": "Other"}, weeks=(week,))


def test_the_season_comes_back_read_for_luck() -> None:
    luck = _client(_LuckProvider(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/luck").json()
    mine = next(team for team in luck["teams"] if team["mine"])

    assert (luck["weeks"], luck["fortune"]) == (1, "unlucky")
    assert (mine["record"]["losses"], mine["all_play"]["wins"]) == (1, 1)


class _RaceProvider(_SummaryProvider):
    def race(self, league_id: str) -> Race | None:
        teams = (TeamRecord("1", "Me", 7, 5, 0, 900.0), TeamRecord("2", "Them", 7, 5, 0, 800.0))
        return Race(teams=teams, fixtures=(Fixture(14, "1", "2"),), spots=1, mine="1", week=14, tiebreak="points")


def test_the_playoff_race_comes_back_said_in_this_weeks_results() -> None:
    race = _client(_RaceProvider(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/race").json()
    mine = next(team for team in race["teams"] if team["mine"])

    assert (race["spots"], race["final"]) == (1, True)
    assert mine["status"] == "live"
    assert [s["way"] for s in mine["scenarios"]] == ["clinches", "eliminated"]
    assert mine["playoffs"] is None  # no season to simulate


class _BrowsingProvider(_SummaryProvider):
    def week_of(self, league_id: str, week: int) -> Summary:
        from thefrontoffice.domain.models import WeekRange

        return Summary(window=f"Week {week}", weeks=WeekRange(week=week, current=10, first=1, last=16))

    def games_of(self, league_id: str, week: int) -> Slate:
        return Slate(games=[Match(label=f"Week {week}", home="BUF", away="MIA", detail="Final")], byes=["KC"])


def test_another_week_comes_back_with_where_it_sits_in_the_season() -> None:
    from thefrontoffice.domain.models import Summary

    body = _client(_BrowsingProvider(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/weeks/4").json()

    assert (body["window"], body["weeks"]["week"], body["weeks"]["current"], body["actions"]) == (
        "Week 4",
        4,
        10,
        None,
    )


class _DayProvider(_SummaryProvider):
    def day_of(self, league_id: str, week: int, day: date | None = None) -> Summary:
        from thefrontoffice.domain.models import DayRange

        on = day or date(2026, 11, 25)
        return Summary(window=f"Week {week}", days=DayRange(day=on, first=date(2026, 11, 23), last=date(2026, 11, 29)))


@pytest.mark.parametrize(("query", "shown"), [("", "2026-11-25"), ("?day=2026-11-27", "2026-11-27")])
def test_a_day_of_a_week_comes_back_as_asked_or_as_the_competition_picks(query: str, shown: str) -> None:
    from thefrontoffice.domain.models import Summary

    body = _client(_DayProvider(Summary())).get(f"/api/competitions/nfl-sleeper/leagues/L1/weeks/4/day{query}").json()

    assert (body["window"], body["days"]["day"]) == ("Week 4", shown)


def test_a_weeks_real_games_come_back_by_number() -> None:
    from thefrontoffice.domain.models import Summary

    body = _client(_BrowsingProvider(Summary())).get("/api/competitions/nfl-sleeper/leagues/L1/weeks/4/games").json()
    [game] = body["games"]

    assert (game["label"], game["detail"], body["byes"]) == ("Week 4", "Final", ["KC"])


class _GridProvider(_SummaryProvider):
    def schedule_grid(self, league_id: str, week: int | None = None) -> ScheduleGrid:
        return ScheduleGrid(period="week", periods=[GridPeriod(key=str(week or 14), label=f"W{week or 14}")])


@pytest.mark.parametrize(("query", "label"), [("", "W14"), ("?week=15", "W15")])
def test_a_schedule_grid_comes_back_from_the_week_asked_or_the_one_being_played(query: str, label: str) -> None:
    from thefrontoffice.domain.models import Summary

    body = _client(_GridProvider(Summary())).get(f"/api/competitions/nfl-sleeper/leagues/L1/grid{query}").json()

    assert (body["period"], [p["label"] for p in body["periods"]]) == ("week", [label])


def test_the_table_carries_each_teams_playoff_chance() -> None:
    from thefrontoffice.domain.models import Summary

    client = _client(_SeasonProvider(Summary()))

    [row] = client.get("/api/competitions/nfl-sleeper/leagues/L1/season").json()["standings"]

    assert row["playoffs"] == "100%"


def test_a_platform_that_is_down_is_a_503_that_says_so() -> None:
    """Nothing in the request was wrong, so it is not a 400."""
    from thefrontoffice.adapters.outbound.platforms.fpl.errors import FPLUnavailableError
    from thefrontoffice.domain.errors import PlatformUnavailableError

    client = _client(FakeProvider(FPLUnavailableError("it answered 503")))

    response = client.get("/api/competitions/premier-league-fpl/leagues")

    assert response.status_code == 503
    assert response.json()["code"] == PlatformUnavailableError.code


# ── choosing a port ─────────────────────────────────────────────────────


@pytest.fixture
def taken() -> Iterator[int]:
    """A port something else on this machine is already listening on."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
        other.bind((web.HOST, 0))
        other.listen()
        yield other.getsockname()[1]


def test_a_taken_port_moves_the_server_up_to_a_free_one(taken: int) -> None:
    """Another app on 8000 must not stop `just ui` from starting."""
    port = web.free_port(web.HOST, taken)
    assert port > taken
    assert web.is_free(web.HOST, port)


def test_a_port_left_with_only_closing_connections_is_free() -> None:
    """The browser's last connections to a stopped server must not push the next one up a port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        # As uvicorn binds; the connections it accepts inherit the option.
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((web.HOST, 0))
        server.listen()
        port = server.getsockname()[1]
        client = socket.create_connection((web.HOST, port))
        accepted, _ = server.accept()
        # The server's side closes first, as a stopped server's does, and lingers.
        accepted.close()
    try:
        assert web.is_free(web.HOST, port)
    finally:
        client.close()


def test_a_free_port_is_kept_as_configured(taken: int) -> None:
    free = web.free_port(web.HOST, taken)
    assert web.free_port(web.HOST, free) == free


def test_no_free_port_in_range_is_an_error_naming_the_setting(taken: int) -> None:
    with pytest.raises(PortInUseError, match="PORT") as raised:
        web.free_port(web.HOST, taken, tries=1)
    assert (raised.value.first, raised.value.last) == (taken, taken)


# ── comparing players ───────────────────────────────────────────────────


class _Comparable(FakeProvider):
    """A competition whose every player can be opened and found by name."""

    def player(self, league_id: str, player_id: str) -> PlayerDetail:
        return PlayerDetail(
            player_id=player_id,
            name=f"Player {player_id}",
            position="WR",
            team="DAL",
            groups=[StatGroup(title="Week 11", stats=[Stat(label="Projected", value=player_id)])],
        )

    def search_players(self, league_id: str, text: str, limit: int = 10) -> list[PlayerRef]:
        return [PlayerRef(player_id="7", name=f"Found {text}")]


def test_players_compare_side_by_side_in_the_order_asked() -> None:
    body = _client(_Comparable()).get("/api/competitions/nfl-sleeper/leagues/900/compare?ids=2&ids=1").json()

    assert [p["player_id"] for p in body["players"]] == ["2", "1"]
    [table] = body["tables"]
    assert table["columns"] == ["Player 2", "Player 1"]


def test_more_than_four_players_is_refused() -> None:
    response = _client(_Comparable()).get(
        "/api/competitions/nfl-sleeper/leagues/900/compare?" + "&".join(f"ids={i}" for i in range(5))
    )

    assert response.status_code == 422


def test_players_are_found_by_name_where_the_competition_can() -> None:
    assert _client(_Comparable()).get("/api/competitions/nfl-sleeper/leagues/900/players?search=lamb").json() == [
        {"player_id": "7", "name": "Found lamb", "detail": ""}
    ]


class _Tabbed(_Comparable):
    """A competition whose drawer reads its seasons only when they are opened."""

    def player_tab(self, league_id: str, player_id: str, tab: str) -> PlayerDetail:
        table = StatTable(title="By season", tab=tab, columns=["2025-26"], rows=[StatRow(label="PTS", values=["9"])])
        return PlayerDetail(player_id=player_id, name="P", position="C", team="LAL", tables=[table])


def test_a_deferred_tab_is_its_own_read_where_the_competition_defers_any() -> None:
    body = _client(_Tabbed()).get("/api/competitions/nfl-sleeper/leagues/900/players/7/tabs/Seasons").json()

    assert [(t["title"], t["tab"]) for t in body["tables"]] == [("By season", "Seasons")]


@pytest.mark.parametrize(
    "path",
    [
        "outlook",
        "teams/T2/outlook",
        "weeks/4",
        "weeks/4/games",
        "weeks/4/day",
        "grid",
        "trades",
        "luck",
        "race",
        "players?search=lamb",
        "players/7/tabs/Seasons",
        "planner",
    ],
)
def test_a_read_the_competition_cannot_serve_is_refused_rather_than_answered_empty(
    client: TestClient, path: str
) -> None:
    """Each is offered only where a competition can serve it, so asking anyway is refused, not answered with nothing."""
    response = client.get(f"/api/competitions/nfl-sleeper/leagues/L1/{path}")

    assert (response.status_code, response.json()["code"]) == (404, "unsupported")


def test_a_star_answers_with_the_watchlist_and_is_read_back(client: TestClient) -> None:
    watchlist = "/api/competitions/nfl-sleeper/leagues/L1/watchlist"

    starred = client.post(watchlist, json={"player_id": "4881", "watched": True}).json()

    assert starred == {"player_ids": ["4881"]}
    assert client.get(watchlist).json() == starred


# ── the build ───────────────────────────────────────────────────────────

BUILD = "/api/competitions/nba-yahoo/leagues/L1/build"


class _CategorySeason(FakeCompetition):
    """A category league two weeks in: FG% lost both, AST split, PTS won both."""

    def schedule(self, league_id: str) -> LeagueSchedule:
        return LeagueSchedule(
            season=[
                ScheduleRow(label="Week 1", week=1, categories={"FG%": "lost", "PTS": "won", "AST": "won"}),
                ScheduleRow(label="Week 2", week=2, categories={"FG%": "lost", "PTS": "won", "AST": "lost"}),
            ]
        )


def test_the_category_profile_counts_each_category_over_the_settled_weeks() -> None:
    body = _client(_CategorySeason()).get("/api/competitions/nba-yahoo/leagues/L1/season/profile").json()

    assert [week["week"] for week in body["weeks"]] == [1, 2]
    assert [(t["name"], t["won"], t["lost"]) for t in body["totals"]] == [("FG%", 0, 2), ("PTS", 2, 0), ("AST", 1, 1)]


def test_a_build_is_fitted_chosen_and_kept_for_the_league() -> None:
    client = _client(_CategorySeason())

    plan = client.get(BUILD).json()
    assert (plan["categories"], plan["source"], plan["build"]["punted"]) == (["FG%", "PTS", "AST"], "season", [])
    assert plan["fits"][0]["punted"] == ["FG%"]

    chosen = client.put(BUILD, json={"punted": ["FG%"]}).json()
    assert chosen["build"]["punted"] == ["FG%"]
    assert client.get(BUILD).json()["build"]["punted"] == ["FG%"]


def test_a_build_the_league_cannot_take_is_refused(client: TestClient) -> None:
    assert _client(_CategorySeason()).put(BUILD, json={"punted": ["DD"]}).status_code == 422
    assert client.put("/api/competitions/nfl-sleeper/leagues/L1/build", json={"punted": ["RB"]}).status_code == 422


def test_a_points_league_has_no_build_and_an_empty_profile(client: TestClient) -> None:
    league = "/api/competitions/nfl-sleeper/leagues/L1"

    assert client.get(f"{league}/build").json()["categories"] == []
    assert client.get(f"{league}/build/buy").json() == {"buys": []}
    assert client.get(f"{league}/season/profile").json() == {"weeks": [], "totals": []}


class _Called(FakeProvider):
    def roster(self, league_id: str) -> list[PlayerCard]:
        read = MarketRead(call="sell_high", recent=30.0, season=22.0, measure="pts")
        return [PlayerCard(player_id="k", columns={"Player": "Kyrie"}, market=read)]


def test_a_roster_read_keeps_each_call_on_a_players_price_for_the_accuracy_page() -> None:
    store = FakeMarketCallStore()

    _client(_Called(), markets=MarketLog(store)).get("/api/competitions/nfl-sleeper/leagues/900/roster")

    [kept] = store.calls(market_scope("nfl-sleeper", "900"))
    assert (kept.player, kept.call, kept.then) == ("Kyrie", "sell_high", 30.0)
