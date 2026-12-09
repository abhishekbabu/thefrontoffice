import type { PortName } from "@fo/domain"

/**
 * What a competition can do beyond its core port, each read off a port its
 * provider implements (`application/capabilities.py`). The routes, the
 * picker's flags and the refusals all read this table, so an offer and its
 * refusal cannot drift apart.
 */
export interface Capability {
  /** What is refused where it cannot, as `UnsupportedError` words it. */
  readonly refusal: string
  /** The picker's field that offers it; empty where nothing does. */
  readonly flag: string
}

const capability = (refusal: string, flag = ""): Capability => ({ refusal, flag })

/** Every optional port a caller may ask a competition for, by its name. */
export const CAPABILITIES: Readonly<Partial<Record<PortName, Capability>>> = {
  WireProvider: capability("judging free agents", "judges_wire"),
  OutlookProvider: capability("planning the weeks ahead", "plans_weeks"),
  MovePlanProvider: capability("planning moves over several periods", "plans_moves"),
  WeekBrowsingProvider: capability("browsing other weeks", "browses_weeks"),
  DayBrowsingProvider: capability("browsing a week day by day", "browses_days"),
  ScheduleGridProvider: capability("drawing a schedule grid", "draws_grid"),
  TradeMarketProvider: capability("finding trades", "finds_trades"),
  OfferProvider: capability("evaluating an offer", "evaluates_offers"),
  CounterProvider: capability("countering an offer", "counters_offers"),
  ShopProvider: capability("shopping a player", "shops_players"),
  TradeLogProvider: capability("logging trades made", "logs_trades"),
  SeasonResultsProvider: capability("reading the season for luck", "reads_luck"),
  RaceProvider: capability("reading the playoff race", "reads_race"),
  TeamNeedsProvider: capability("reading each team's needs", "reads_needs"),
  MoveLogProvider: capability("profiling each manager's moves", "profiles_managers"),
  PlayerSearchProvider: capability("finding players by name", "searches_players"),
  UsageTrendProvider: capability("reading usage trends", "reads_trends"),
  PlayerTabProvider: capability("a player's deferred tabs"),
  LeagueRefreshProvider: capability("refreshing a league", "refreshes"),
  FreshnessProvider: capability("saying how current a league is", "dates_reads"),
  TradeProvider: capability("trade evaluation"),
  ForecastProvider: capability("simulating a matchup", "forecasts"),
  RangeTuningProvider: capability("tuning player ranges"),
}

/** The ports the accuracy page grades a call from: a competition implementing any has the page. */
export const GRADED: ReadonlyArray<PortName> = ["ForecastProvider", "ProjectionHistoryProvider", "TradeLogProvider"]

/** What is refused where a competition lacks `port`: '… does not support finding trades.' */
export const refusal = (port: PortName): string => CAPABILITIES[port]?.refusal ?? port

/** The picker's flags for a competition offering `offers`: each port's flag, and whether any call is graded. */
export const flags = (offers: ReadonlySet<PortName>): Readonly<Record<string, boolean>> => ({
  ...Object.fromEntries(
    Object.entries(CAPABILITIES)
      .flatMap(([port, found]) => (found === undefined || found.flag === "" ? [] : [[found.flag, offers.has(port as PortName)]])),
  ),
  grades_calls: GRADED.some((port) => offers.has(port)),
})
