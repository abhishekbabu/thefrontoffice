"""Every port a competition may implement beyond its core stays optional, and is either offered or enriches.

A port is how a feature reaches only the competitions that can have it: the
provider implements it or it does not, and what the app offers is read off
that. These hold every port in `domain/ports.py` to it, so a new one cannot be
added that every provider must implement, that `isinstance` cannot test, or
that the UI never learns is there.
"""

import inspect
from typing import Protocol

import pytest
from support.wiring import FakeCompetition

from thefrontoffice.application.capabilities import CAPABILITIES
from thefrontoffice.domain import ports
from thefrontoffice.domain.ports import (
    CategoryOddsProvider,
    ClaimWindowProvider,
    CompetitionProvider,
    DayForecastProvider,
    MarkBindingProvider,
    MoveBudgetProvider,
    OfferWatchProvider,
    OutcomeProvider,
    PerceivedMarketProvider,
    PlayoffScheduleProvider,
    ProjectionHistoryProvider,
    SeasonProvider,
)

ENRICHMENTS: dict[type[object], str] = {
    PlayoffScheduleProvider: "fills the Playoffs column and `PlayerDetail.playoff_run`, shown only where present",
    SeasonProvider: "fills `SeasonView.odds`, which the season page shows only where present; nothing is offered",
    MoveBudgetProvider: "fills `Summary.budget` and `PlayerPage.budget`, shown only where present",
    ClaimWindowProvider: "fills `Action.claim` on a waiver add, shown only where present",
    OutcomeProvider: "fills `LoggedMove.outcome`, which Activity's moves show only where present",
    DayForecastProvider: "fills `Summary.contest` on a day of the week being played, shown only where present",
    CategoryOddsProvider: "fits `BuildPlan.fits` on the weeks left; without it they are read off the season so far",
    ProjectionHistoryProvider: "fills `Accuracy.projections`, which the accuracy page shows only where present",
    PerceivedMarketProvider: "adds its leagues' trades to the fit of `PriceCurve`; without it the curve is fit on the rest",
    MarkBindingProvider: "lets a mark stop binding a drop some weeks; without it every untouchable binds every week",
    OfferWatchProvider: "has its offers looked at in the background; without it an offer is seen only when a page asks",
}
"""Optional ports nothing offers or refuses: a provider lacking one leaves a field empty, and the page shows less."""


def _optional_ports() -> list[type[object]]:
    """Every provider port in `domain/ports.py` that `CompetitionProvider` does not already require."""
    core = set(CompetitionProvider.__mro__)
    return [
        port
        for name, port in inspect.getmembers(ports, inspect.isclass)
        if name.endswith("Provider") and port.__module__ == ports.__name__ and Protocol in port.__mro__
        if port not in core
    ]


OPTIONAL = _optional_ports()


def test_the_optional_ports_are_found() -> None:
    """The checks below range over this list; an empty one would pass them all."""
    assert {*CAPABILITIES, *ENRICHMENTS} <= set(OPTIONAL)


@pytest.mark.parametrize("port", OPTIONAL, ids=lambda port: port.__name__)
def test_a_provider_with_only_the_core_port_implements_no_optional_one(port: type[object]) -> None:
    """A provider may omit every optional port and still be a competition.

    Read with `isinstance`, as the registry reads it, which raises on a port
    not marked `@runtime_checkable`.
    """
    assert isinstance(FakeCompetition(), CompetitionProvider)
    assert not isinstance(FakeCompetition(), port)


@pytest.mark.parametrize("port", OPTIONAL, ids=lambda port: port.__name__)
def test_an_optional_port_is_offered_or_only_enriches(port: type[object]) -> None:
    """In `CAPABILITIES`, so a caller can ask for it and is refused in its words where it is missing — or an
    enrichment whose absence leaves a field empty. A port in neither is one the UI never learns is there."""
    assert (port in CAPABILITIES) != (port in ENRICHMENTS)
