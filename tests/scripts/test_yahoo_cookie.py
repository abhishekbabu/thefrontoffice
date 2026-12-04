"""Tests for `just yahoo-cookie`: it asks the running app to renew, renews here when none answers, and never shows a value."""

import pytest
import requests
import yahoo_cookie
from support.wiring import FakeRenewal
from yahoo_cookie import AppUnreachableError, RunningApp

from thefrontoffice.adapters.outbound.platforms.ardia.errors import ArdiaUnavailableError
from thefrontoffice.domain.errors import FrontOfficeError

APP = "http://127.0.0.1:8037"


def answering(status: int, body: object, asked: list[str] | None = None) -> yahoo_cookie.Post:
    def post(url: str) -> tuple[int, object]:
        if asked is not None:
            asked.append(url)
        return status, body

    return post


def unreachable(url: str) -> tuple[int, object]:
    raise requests.ConnectionError()


def test_the_app_is_asked_on_its_renewal_route() -> None:
    asked: list[str] = []

    renewed = RunningApp(APP + "/", post=answering(200, {"cookies": 3, "changed": True}, asked)).renew()

    assert asked == [APP + yahoo_cookie.ROUTE]
    assert (renewed.cookies, renewed.changed) == (3, True)


def test_an_app_that_does_not_answer_is_unreachable() -> None:
    with pytest.raises(AppUnreachableError):
        RunningApp(APP, post=unreachable).renew()


def test_an_app_that_fails_says_why_in_its_own_words() -> None:
    body = {"detail": "Ardia isn't running.", "code": "platform_unavailable", "remedy": None}

    with pytest.raises(FrontOfficeError) as raised:
        RunningApp(APP, post=answering(503, body)).renew()

    assert str(raised.value) == "Ardia isn't running."


def test_an_app_answering_without_json_is_a_failure() -> None:
    def garbled(url: str) -> tuple[int, object]:
        raise requests.JSONDecodeError("Expecting value", "<html>", 0)

    with pytest.raises(FrontOfficeError):
        RunningApp(APP, post=garbled).renew()


def test_renews_through_the_running_app_and_not_here(capsys: pytest.CaptureFixture[str]) -> None:
    app, local = FakeRenewal(current="A=old", fresh="A=new"), FakeRenewal()

    assert yahoo_cookie.run(app=app, local=local) == 0

    assert (app.calls, local.calls) == (1, 0)
    assert "A=" not in capsys.readouterr().out


def test_renews_here_when_no_app_answers(capsys: pytest.CaptureFixture[str]) -> None:
    local = FakeRenewal(current="A=old", fresh="A=new")

    assert yahoo_cookie.run(app=RunningApp(APP, post=unreachable), local=local) == 0

    assert local.calls == 1
    assert "A=" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("app", "local"),
    [
        (RunningApp(APP, post=unreachable), None),
        (RunningApp(APP, post=unreachable), FakeRenewal(error=ArdiaUnavailableError("Ardia isn't running."))),
        (FakeRenewal(error=ArdiaUnavailableError("Ardia isn't running.")), FakeRenewal()),
    ],
    ids=["no-ardia", "ardia-down-here", "app-failed"],
)
def test_a_failure_exits_1(app: yahoo_cookie.SessionRenewal, local: FakeRenewal | None) -> None:
    assert yahoo_cookie.run(app=app, local=local) == 1
    assert local is None or local.calls == (1 if isinstance(app, RunningApp) else 0)
