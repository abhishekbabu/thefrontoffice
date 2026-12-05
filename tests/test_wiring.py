"""Tests for the registry's types: what an entry can do, read off its provider without building it."""

import pytest
from support.wiring import FakeCompetition, entry, wiring

from thefrontoffice.application.capabilities import CAPABILITIES
from thefrontoffice.domain.errors import PlatformUnavailableError, UnsupportedError
from thefrontoffice.domain.models import Action, CompetitionContext, Summary, TradeProposal
from thefrontoffice.domain.ports import OutlookProvider, TradeProvider, WireProvider


class _Trades(FakeCompetition):
    def build_trade_context(self, league_id: str, proposal: TradeProposal) -> CompetitionContext:
        raise AssertionError("not asked")


def test_asking_what_a_competition_can_do_builds_nothing() -> None:
    """A client asks before anything is chosen, and building one reads its settings and opens its caches."""
    built: list[int] = []
    trades = entry(_Trades(), built=built)

    assert (trades.can(TradeProvider), trades.can(WireProvider), trades.can(OutlookProvider)) == (True, False, False)
    assert built == []


def test_a_capability_it_lacks_is_refused_by_name_without_building() -> None:
    built: list[int] = []
    plain = entry(FakeCompetition(), label="Plain", built=built)

    with pytest.raises(UnsupportedError, match="Plain"):
        plain.open_as(WireProvider)
    assert built == []


def test_a_capability_it_has_comes_back_as_that_port() -> None:
    provider = _Trades()

    assert entry(provider).open_as(TradeProvider) is provider


def test_a_refusal_is_worded_once_in_the_capability_table() -> None:
    """Two routes needing one port refuse it alike, because neither words it."""
    refused = entry(FakeCompetition(), label="Plain").refusal(WireProvider)

    assert "Plain" in str(refused) and CAPABILITIES[WireProvider].refusal in str(refused)


class _Busy(FakeCompetition):
    def summary(self, league_id: str) -> Summary:
        return Summary(actions=[Action(kind="lineup", urgency="now", title="Start A", reason="", key="a")])


def test_the_inbox_reads_each_ready_competition_once_and_leaves_a_blocked_one_alone() -> None:
    """A blocked one is already explained on the landing page; asking it could only fail."""
    built: list[int] = []
    blocked: list[int] = []

    def refuse() -> None:
        raise PlatformUnavailableError("Yahoo")

    view = (
        wiring(
            entry(_Busy(), built=built),
            entry(_Busy(), competition="nba", platform="yahoo", check_ready=refuse, built=blocked),
        )
        .inbox()
        .inbox()
    )

    assert [(item.key, item.action.key) for item in view.items] == [("nfl-sleeper", "a")]
    assert (len(built), blocked) == (1, [])
