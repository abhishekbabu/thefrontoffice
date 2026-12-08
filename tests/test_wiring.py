"""Tests for the registry's types: what an entry can do, read off its provider without building it."""

from dataclasses import replace

import pytest
from support.wiring import FakeCompetition, entry, wiring

from thefrontoffice.application.capabilities import CAPABILITIES
from thefrontoffice.application.pricing import PriceCurves
from thefrontoffice.domain.errors import PlatformUnavailableError, UnsupportedError
from thefrontoffice.domain.models import (
    Action,
    CompetitionContext,
    PerceivedMarket,
    Summary,
    TradeProposal,
    UntouchableMark,
)
from thefrontoffice.domain.ports import OutlookProvider, TradeProvider, WireProvider
from thefrontoffice.wiring import Registry, priced_leagues, watched_leagues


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


class _Playoffs(FakeCompetition):
    """A league in its playoffs, whose one add drops a marked player the marks no longer protect."""

    def __init__(self, waives: bool) -> None:
        self.waives = waives

    def summary(self, league_id: str) -> Summary:
        add = Action(
            kind="waiver",
            urgency="soon",
            title="Add",
            reason="",
            key="add",
            player_id="fa",
            drop="black",
            pickup="keeper",
        )
        return Summary(actions=[add])

    def binding(self, league_id: str, marks: frozenset[str]) -> frozenset[str]:
        return frozenset() if self.waives else marks


@pytest.mark.parametrize("waives", [True, False])
def test_the_inbox_and_the_planner_read_only_the_marks_that_bind(waives: bool) -> None:
    """The to-do list drops a marked player where his mark no longer binds; the best add and a plan agree."""
    provider = _Playoffs(waives)
    competition = entry(provider)
    wired = wiring(competition)
    wired.untouchable(competition).mark("L1", UntouchableMark(player_id="black", untouchable=True))

    [league] = wired.inbox().inbox().leagues

    assert (league.stream is not None) == waives
    assert wired.binding(competition, provider).of("L1") == (frozenset() if waives else {"black"})


class _Priced(FakeCompetition):
    def perceived_market(self, league_id: str) -> PerceivedMarket | None:
        return PerceivedMarket(ranks={"a": 1.0}, rostered=10, completed=((("a",), ("b",)),))


def test_the_curve_is_fit_on_every_ready_competition_that_prices_names_and_on_no_other() -> None:
    priced, plain = entry(_Priced(), label="Priced"), entry(FakeCompetition(), label="Plain", platform="espn")
    blocked = entry(_Priced(), label="Blocked", platform="yahoo", check_ready=_refuse)

    sources = priced_leagues(Registry((priced, plain, blocked)))

    assert [source.key for source in sources] == [priced.key]
    [league] = sources[0].leagues()
    assert sources[0].perceived(league.league_id) == _Priced().perceived_market("")


class _Watched(FakeCompetition):
    def watch_offers(self, league_id: str) -> int:
        return 2


def test_offers_are_watched_in_every_ready_competition_listing_them_only_while_they_wait_and_no_other() -> None:
    watched, plain = entry(_Watched(), label="Watched"), entry(FakeCompetition(), label="Plain", platform="espn")
    blocked = entry(_Watched(), label="Blocked", platform="yahoo", check_ready=_refuse)

    sources = watched_leagues(Registry((watched, plain, blocked)))

    assert [source.key for source in sources] == [watched.key]
    [league] = sources[0].leagues()
    assert sources[0].watch(league.league_id) == 2


def _refuse() -> None:
    raise PlatformUnavailableError("Yahoo")


def test_an_engine_pricing_names_reads_the_fitted_curve_where_one_is_wired() -> None:
    curves = PriceCurves(lambda: [])

    assert wiring(entry(FakeCompetition())).curve() is None
    assert replace(wiring(entry(FakeCompetition())), curves=curves).curve() == curves.curve
