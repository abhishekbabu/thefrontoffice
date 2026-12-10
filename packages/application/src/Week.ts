/**
 * The week as a manager reads it (`application/week.py`): the competition's
 * own summary, with what the generic engines add to it. The forecast ranks
 * the to-do list before the decisions mark it, and an engine that fails
 * leaves the week without its answer rather than failing the page.
 *
 * The ports this server answers are read here (the moves left, the forecast,
 * planned moves, the watchlist, verdicts and decisions); the season's odds,
 * the trade window, claims and the playoff race join as their competitions'
 * engines are ported.
 */
import {
  type Action,
  type Failure,
  type MoveBudget,
  type Provider,
  type Side,
  Simulation,
  type Spot,
  Stores,
  type Summary,
} from "@fo/domain"
import { Effect, Option } from "effect"
import * as Contest from "./Contest"
import * as Forecasting from "./Forecasting"
import * as Lists from "./Lists"
import * as Logs from "./Logs"
import * as Marks from "./Marks"
import * as Plans from "./Plans"

/** A competition's week, with whatever the engines made of it. */
export interface WeekView {
  readonly summary: Summary
  readonly forecast: Simulation.Forecast | null
}

/** One competition's entry as the engines read it: its key, its squad where one plays every league, and its stores. */
export interface Entry {
  readonly key: string
  /** The squad a league is played with, where one plays every league (FPL); undefined keeps marks per league. */
  readonly squad?: (leagueId: string) => string
  readonly stores: Stores.Stores
}

/** An enrichment's failure, logged and carried on from with `fallback`: never the page. */
const without =
  <A>(what: string, fallback: A) =>
  (error: Failure) =>
    Effect.as(Effect.logWarning(`${what}: ${error.detail}`), fallback)

/** `side` with each player's range on his row, where the forecast played his week. */
const ranged = (side: Side | null, forecast: Simulation.Forecast): Side | null => {
  if (side === null || Object.keys(forecast.ranges).length === 0) return side
  const spots = (rows: ReadonlyArray<Spot>) => rows.map((row) => (row.player_id in forecast.ranges ? { ...row, range: forecast.ranges[row.player_id]! } : row))
  return { ...side, lineup: spots(side.lineup), bench: spots(side.bench), reserve: spots(side.reserve) }
}

export const make = (entry: Entry, provider: Provider) => {
  const { key, stores } = entry
  const move = provider.core.rosterMove

  const budget = (leagueId: string): Effect.Effect<ReadonlyArray<MoveBudget>> =>
    Option.match(provider.ports.MoveBudgetProvider, {
      onNone: () => Effect.succeed([]),
      onSome: (port) => port.moveBudget(leagueId).pipe(Effect.catch(without("Showing the week without the moves left", []))),
    })

  const forecast = (leagueId: string): Effect.Effect<Option.Option<readonly [Simulation.Forecast, Simulation.MatchupInput]>> =>
    Option.match(provider.ports.ForecastProvider, {
      onNone: () => Effect.succeedNone,
      onSome: (port) =>
        port.matchupInput(leagueId).pipe(
          Effect.map(Option.map((matchup) => [Forecasting.forecastOf(matchup), matchup] as const)),
          Effect.catch(without("Showing the week without a forecast", Option.none())),
        ),
    })

  const untouchable = (leagueId: string) => Lists.untouchables(stores.untouchables, key, leagueId, entry.squad?.(leagueId))

  const plans = Plans.make(stores.plans, key, untouchable, move, {
    roster: provider.core.roster,
    player: provider.core.player,
    made: (leagueId) => Logs.madeMoves(stores.moves, key, leagueId),
  })

  /** The list with an add for each watched player whose role opened and whom it does not already move. */
  const watched = (leagueId: string, actions: ReadonlyArray<Action> | null) =>
    Effect.gen(function* () {
      const moved = new Set((actions ?? []).flatMap((a) => [a.player_id, a.replaces, a.drop].filter((pid) => pid !== "")))
      const found = yield* Lists.watchedItems(stores.watchlists, key, leagueId, provider.core.player, move, moved)
      return found.length > 0 || actions !== null ? [...(actions ?? []), ...found] : null
    })

  /**
   * The to-do list ranked by the forecast, then any planned move due, each
   * item with the last verdict on it and the manager's decisions; first, an
   * add for each watched player whose role opened.
   */
  const marked = (leagueId: string, listed: ReadonlyArray<Action> | null, found: Option.Option<readonly [Simulation.Forecast, Simulation.MatchupInput]>) =>
    Effect.gen(function* () {
      let actions: ReadonlyArray<Action> | null = yield* watched(leagueId, listed)
      if (Option.isSome(found)) actions = Forecasting.ranked(actions, ...found.value)
      if (actions === null) return null
      // A planned move whose day has come is an item like any other, after the ranked ones.
      const due = yield* plans.due(leagueId)
      const judged = Marks.withVerdicts([...actions, ...due], yield* stores.judgments.latest(Marks.scoutScope(key, leagueId)))
      return yield* Marks.decided(stores.items, key, leagueId, judged)
    })

  /** The week's suggestions kept, and its chance where it is the first forecast of a week still being played. */
  const observe = (leagueId: string, summary: Summary, found: Option.Option<readonly [Simulation.Forecast, Simulation.MatchupInput]>) =>
    Effect.gen(function* () {
      const week = summary.weeks?.current ?? null
      if (summary.mine !== null && summary.actions !== null) {
        yield* Logs.observeMoves(stores.moves, key, leagueId, summary.actions, summary.mine, week)
      }
      if (Option.isSome(found) && week !== null && summary.result === null) {
        const [forecasted, matchup] = found.value
        yield* Logs.observeForecast(stores.forecasts, key, leagueId, week, forecasted, Simulation.begun(matchup))
      }
    })

  /** The week as it stands, with the chance of winning it: `WeekEngine.week`. */
  const week = (leagueId: string): Effect.Effect<WeekView, Failure> =>
    Effect.gen(function* () {
      let summary: Summary = { ...(yield* provider.core.summary(leagueId)), budget: yield* budget(leagueId) }
      const found = yield* forecast(leagueId)
      if (Option.isSome(found)) {
        const [forecasted] = found.value
        summary = {
          ...summary,
          categories: summary.categories.map((line) => (line.name in forecasted.categories ? { ...line, win: forecasted.categories[line.name]! } : line)),
          mine: ranged(summary.mine, forecasted),
          opponent: ranged(summary.opponent, forecasted),
        }
      }
      summary = { ...summary, actions: yield* marked(leagueId, summary.actions, found) }
      yield* observe(leagueId, summary, found)
      // After the decisions, so a move the manager hid is not offered as one that turns a margin.
      if (Option.isSome(found)) summary = { ...summary, contest: Contest.contest(summary, found.value[0]) }
      return { summary, forecast: Option.isSome(found) ? found.value[0] : null }
    })

  return { week, plans, untouchable }
}
