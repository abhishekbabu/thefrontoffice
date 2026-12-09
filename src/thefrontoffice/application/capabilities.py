"""What a competition can do beyond its core port, each read off a port its provider implements.

One row per port: the flag the picker offers it under, and what is refused
where a competition lacks it. The routes, the picker's flags, the CLI and the
scripts all read this table, so an offer and its refusal cannot drift apart,
and two routes needing one port cannot word its refusal two ways.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from thefrontoffice.domain.ports import (
    CounterProvider,
    DayBrowsingProvider,
    ForecastProvider,
    FreshnessProvider,
    LeagueRefreshProvider,
    MoveLogProvider,
    MovePlanProvider,
    OfferProvider,
    OutlookProvider,
    PlayerSearchProvider,
    PlayerTabProvider,
    ProjectionHistoryProvider,
    RaceProvider,
    RangeTuningProvider,
    ScheduleGridProvider,
    SeasonResultsProvider,
    ShopProvider,
    TeamNeedsProvider,
    TradeLogProvider,
    TradeMarketProvider,
    TradeProvider,
    UsageTrendProvider,
    WeekBrowsingProvider,
    WireProvider,
)


@dataclass(frozen=True)
class Capability:
    """One thing a competition may be able to do."""

    refusal: str
    """What is refused where it cannot, as `UnsupportedError` words it: 'judging free agents'."""

    flag: str = ""
    """The picker's field that offers it, where the UI asks before offering; empty where nothing does."""


CAPABILITIES: Mapping[type[object], Capability] = {
    WireProvider: Capability("judging free agents", flag="judges_wire"),
    OutlookProvider: Capability("planning the weeks ahead", flag="plans_weeks"),
    MovePlanProvider: Capability("planning moves over several periods", flag="plans_moves"),
    WeekBrowsingProvider: Capability("browsing other weeks", flag="browses_weeks"),
    DayBrowsingProvider: Capability("browsing a week day by day", flag="browses_days"),
    ScheduleGridProvider: Capability("drawing a schedule grid", flag="draws_grid"),
    TradeMarketProvider: Capability("finding trades", flag="finds_trades"),
    OfferProvider: Capability("evaluating an offer", flag="evaluates_offers"),
    CounterProvider: Capability("countering an offer", flag="counters_offers"),
    ShopProvider: Capability("shopping a player", flag="shops_players"),
    TradeLogProvider: Capability("logging trades made", flag="logs_trades"),
    SeasonResultsProvider: Capability("reading the season for luck", flag="reads_luck"),
    RaceProvider: Capability("reading the playoff race", flag="reads_race"),
    TeamNeedsProvider: Capability("reading each team's needs", flag="reads_needs"),
    MoveLogProvider: Capability("profiling each manager's moves", flag="profiles_managers"),
    PlayerSearchProvider: Capability("finding players by name", flag="searches_players"),
    UsageTrendProvider: Capability("reading usage trends", flag="reads_trends"),
    PlayerTabProvider: Capability("a player's deferred tabs"),
    LeagueRefreshProvider: Capability("refreshing a league", flag="refreshes"),
    FreshnessProvider: Capability("saying how current a league is", flag="dates_reads"),
    TradeProvider: Capability("trade evaluation"),
    ForecastProvider: Capability("simulating a matchup", flag="forecasts"),
    RangeTuningProvider: Capability("tuning player ranges"),
}
"""Every port a caller may ask a competition for beyond `CompetitionProvider`, by the port."""

GRADED: tuple[type[object], ...] = (ForecastProvider, ProjectionHistoryProvider, TradeLogProvider)
"""The ports the accuracy page grades a call from: each week's chances and the streamers added for one, each
projection's miss, each trade made. A competition implementing any has the page (`grades_calls`); one with none
has nothing on it to grade."""
