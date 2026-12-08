"""Tests for YahooAuth: this machine's Yahoo login, and finding the leagues it plays in."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import requests
from support.http import NO_WAIT, http_error
from support.yahoo import FakeContext

from thefrontoffice.adapters.outbound.cache import DiskCache
from thefrontoffice.adapters.outbound.platforms.yahoo.auth import YahooAuth
from thefrontoffice.adapters.outbound.platforms.yahoo.errors import (
    YahooAPIError,
    YahooAuthError,
    YahooLoginRequiredError,
    YahooUnavailableError,
)
from thefrontoffice.adapters.outbound.platforms.yahoo.types import YahooLeague

REDIRECT = "https://localhost:8080"


class Authorizations:
    """Records each handshake instead of opening a browser."""

    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[str, str, str]] = []
        self.error = error

    def __call__(self, client_id: str, client_secret: str, redirect_uri: str) -> None:
        self.calls.append((client_id, client_secret, redirect_uri))
        if self.error:
            raise self.error


def _auth(
    tmp_path: Path,
    *,
    token: bool = True,
    context: FakeContext | None = None,
    authorize: Authorizations | None = None,
    client_id: str | None = "the-id",
    client_secret: str | None = "the-secret",
) -> YahooAuth:
    token_file = tmp_path / ".yahoofantasy"
    if token:
        token_file.write_text("cached", encoding="utf-8")

    def _connect() -> Any:
        if context is None:
            pytest.fail("Yahoo was contacted")
        return context

    return YahooAuth(
        token_file=token_file,
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=REDIRECT,
        authorize=authorize or Authorizations(),
        connect=_connect,
        cache=DiskCache(tmp_path / "cache"),
        retry=NO_WAIT,
    )


# ── authorization is never obtained implicitly ──────────────────────────


@pytest.mark.parametrize(
    "use",
    [
        YahooAuth.ensure_authorized,
        YahooAuth.context,
        YahooAuth.verify,
        lambda auth: auth.find_leagues("nba", 2026),
    ],
    ids=["check", "context", "verify", "find-leagues"],
)
def test_a_missing_token_is_reported_never_obtained_and_yahoo_never_contacted(
    tmp_path: Path, use: Callable[[YahooAuth], object]
) -> None:
    """The handshake opens a browser and blocks, and this runs inside a request
    handler as often as from a terminal: it would wait on a window nobody can see."""
    authorize = Authorizations()

    with pytest.raises(YahooLoginRequiredError) as caught:
        use(_auth(tmp_path, token=False, authorize=authorize))
    assert caught.value.code == "login_required"
    assert authorize.calls == []


def test_an_existing_token_satisfies_the_check(tmp_path: Path) -> None:
    _auth(tmp_path).ensure_authorized()  # does not raise


# ── login ───────────────────────────────────────────────────────────────


def test_an_existing_token_skips_the_login_flow(tmp_path: Path) -> None:
    authorize = Authorizations()
    _auth(tmp_path, authorize=authorize).login()
    assert authorize.calls == []


def test_force_logs_in_again_even_with_a_token(tmp_path: Path) -> None:
    authorize = Authorizations()
    _auth(tmp_path, authorize=authorize).login(force=True)
    assert len(authorize.calls) == 1


def test_a_forced_login_discards_the_old_grant_before_asking_for_a_new_one(tmp_path: Path) -> None:
    """A handshake that fails part-way must not leave the old, perhaps inert, token to be reused."""
    authorize = Authorizations(error=YahooLoginRequiredError())

    with pytest.raises(YahooLoginRequiredError):
        _auth(tmp_path, authorize=authorize).login(force=True)
    assert not (tmp_path / ".yahoofantasy").exists()


def test_login_passes_credentials_and_the_registered_redirect_uri(tmp_path: Path) -> None:
    """The redirect URI has to be the one registered on the Yahoo app, and the
    same one the token exchange later quotes back."""
    authorize = Authorizations()
    _auth(tmp_path, token=False, authorize=authorize).login()
    assert authorize.calls == [("the-id", "the-secret", REDIRECT)]


def test_missing_credentials_raise_rather_than_exit(tmp_path: Path) -> None:
    """Exiting the process is a terminal's idea of failure. Inside a server it
    takes down the request, and no inbound adapter gets to render anything."""
    with pytest.raises(YahooAPIError):
        _auth(tmp_path, token=False, client_id=None, client_secret=None).login()


# ── verifying a token really grants something ───────────────────────────


def test_verify_passes_when_yahoo_answers(tmp_path: Path) -> None:
    context = FakeContext()
    _auth(tmp_path, context=context).verify()
    assert context.queries == ["users;use_login=1/games"]


def test_a_token_that_authenticates_but_grants_nothing_is_caught(tmp_path: Path) -> None:
    """The failure this exists for.

    Yahoo answers 403 rather than 401, so the token is genuinely authenticated —
    it simply carries no scope, because the app had no API permissions saved
    when it was issued. Nothing downstream can tell that apart from a
    permissions problem, so it has to be caught at the login.
    """
    with pytest.raises(YahooAuthError):
        _auth(tmp_path, context=FakeContext(error=http_error(403))).verify()


def test_an_unreachable_yahoo_is_not_reported_as_a_permission_problem(tmp_path: Path) -> None:
    with pytest.raises(YahooUnavailableError):
        _auth(tmp_path, context=FakeContext(error=requests.exceptions.ConnectionError("no route"))).verify()


# ── find_leagues ────────────────────────────────────────────────────────


def _games(games: str) -> str:
    return f"<fantasy_content><users><user>{games}</user></users></fantasy_content>"


def _league(key: str, name: str, extra: str = "") -> str:
    return f"<league><league_key>{key}</league_key><name>{name}</name>{extra}</league>"


def test_leagues_are_looked_up_by_game_code_and_season(tmp_path: Path) -> None:
    """A season newer than the SDK's game-key table is still found: the query
    names the season instead of translating it into a key."""
    context = FakeContext(
        _games(f"<games><game><leagues>{_league('466.l.1', 'One')}{_league('466.l.2', 'Two')}</leagues></game></games>")
    )

    leagues = _auth(tmp_path, context=context).find_leagues("nba", 2031)

    assert context.queries == ["users;use_login=1/games;game_codes=nba;seasons=2031/leagues"]
    assert [(league.league_key, league.name) for league in leagues] == [("466.l.1", "One"), ("466.l.2", "Two")]


def test_a_league_carries_its_kind_and_the_week_it_is_in(tmp_path: Path) -> None:
    extra = (
        "<league_type>private</league_type><current_week>7</current_week>"
        "<start_week>1</start_week><end_week>21</end_week><scoring_type>headpoint</scoring_type>"
    )
    context = FakeContext(_games(f"<games><game><leagues>{_league('466.l.1', 'One', extra)}</leagues></game></games>"))

    [league] = _auth(tmp_path, context=context).find_leagues("nba", 2026)

    assert (league.league_type, league.current_week) == ("private", 7)
    assert (league.start_week, league.end_week) == (1, 21)
    assert league.by_points


def test_a_league_between_seasons_has_no_current_week(tmp_path: Path) -> None:
    context = FakeContext(_games(f"<games><game><leagues>{_league('466.l.1', 'One')}</leagues></game></games>"))

    [league] = _auth(tmp_path, context=context).find_leagues("nba", 2026)

    assert league.current_week is None


def test_a_single_league_is_not_mistaken_for_a_list(tmp_path: Path) -> None:
    context = FakeContext(_games(f"<games><game><leagues>{_league('466.l.1', 'Only')}</leagues></game></games>"))

    assert [league.name for league in _auth(tmp_path, context=context).find_leagues("nba", 2026)] == ["Only"]


@pytest.mark.parametrize(
    "games",
    ['<games count="0"/>', "<games><game><leagues/></game></games>", "<games><game/></games>"],
    ids=["no-game", "empty", "absent"],
)
def test_playing_in_no_league_is_an_empty_answer(tmp_path: Path, games: str) -> None:
    assert _auth(tmp_path, context=FakeContext(_games(games))).find_leagues("nba", 2026) == []


def test_the_league_list_is_served_from_cache_once_fetched(tmp_path: Path) -> None:
    context = FakeContext(_games(f"<games><game><leagues>{_league('466.l.1', 'One')}</leagues></game></games>"))
    auth = _auth(tmp_path, context=context)

    auth.find_leagues("nba", 2026)
    auth.find_leagues("nba", 2026)

    assert len(context.queries) == 1


def test_an_unrecognized_league_list_raises(tmp_path: Path) -> None:
    context = FakeContext("<fantasy_content><error>?</error></fantasy_content>")

    with pytest.raises(YahooAPIError):
        _auth(tmp_path, context=context).find_leagues("nba", 2026)


def test_a_renewed_league_names_the_one_it_renews_and_a_first_season_none(tmp_path: Path) -> None:
    leagues = _league("478.l.1", "Renewed", "<renew>466_166561</renew>") + _league("478.l.2", "New", "<renew/>")
    context = FakeContext(_games(f"<games><game><leagues>{leagues}</leagues></game></games>"))

    renewed, new = _auth(tmp_path, context=context).find_leagues("nba", 2026)

    earlier = YahooLeague(league_key="466.l.166561", name="Last season")
    assert renewed.renews(earlier) and not renewed.renews(YahooLeague(league_key="466.l.1", name="Other"))
    assert not new.renews(earlier) and new.renew == ""
    # Yahoo's parser reads '466_166561' as a number and drops the underscore: still the same league.
    assert replace(renewed, renew="466166561").renews(earlier)
