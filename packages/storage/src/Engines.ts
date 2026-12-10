import { CacheUnwritableError, KeptForecast, LoggedMove, type PlannedMove, ScoutReport, type Stores } from "@fo/domain"
import type { DiskCache } from "@fo/platforms"
import { Effect, Option, Schema } from "effect"
import * as Accuracy from "./Accuracy"
import * as Answers from "./Answers"
import * as Decisions from "./Decisions"

/**
 * Every store the engines read and keep (`Stores.Stores`), over the items
 * cache and the answers cache, in exactly the shapes the Python app keeps.
 * What no longer reads is nothing kept; a write this server does not own is
 * refused as the store's own failure, which the engines writing on a read log
 * and go on from.
 */

/** A planned move as kept: without `void` and `done`, which are read against the rosters each time. */
const KeptPlan = Schema.Struct({
  day: Schema.String,
  drop_id: Schema.String,
  drop_name: Schema.String,
  add_id: Schema.String,
  add_name: Schema.String,
  returning: Schema.String,
  move_id: Schema.String,
})

/**
 * A week's forecast as kept: rows kept before a week's start and replays were
 * noted carry neither, which Python reads as not noted and not replayed.
 */
const StoredForecast = Schema.Struct({
  ...KeptForecast.fields,
  begun: Schema.optionalKey(Schema.NullOr(Schema.Boolean)),
  replayed: Schema.optionalKey(Schema.Boolean),
  categories: Schema.optionalKey(KeptForecast.fields.categories),
  category_results: Schema.optionalKey(KeptForecast.fields.category_results),
  result: Schema.optionalKey(KeptForecast.fields.result),
})

/** A kept forecast with the defaults Python reads into what it lacks. */
const withDefaults = (kept: typeof StoredForecast.Type): KeptForecast => ({
  ...kept,
  categories: kept.categories ?? {},
  category_results: kept.category_results ?? {},
  result: kept.result ?? null,
  begun: kept.begun ?? null,
  replayed: kept.replayed ?? false,
})

/** A finished week replayed: each matchup's chance beside its result, and yours kept whole. */
const KeptReplay = Schema.Struct({
  week: Schema.Number,
  calls: Schema.Array(Schema.Tuple([Schema.Number, Schema.Number])),
  yours: Schema.optionalKey(Schema.NullOr(StoredForecast)),
})

const refused =(error: DiskCache.CacheNotOwnedError) => new CacheUnwritableError({ detail: error.detail })

const orNone = <A>(read: Effect.Effect<ReadonlyArray<A>, unknown>) => read.pipe(Effect.orElseSucceed((): ReadonlyArray<A> => []))

export const stores = (items: DiskCache.DiskCache, answers: DiskCache.DiskCache): Stores.Stores => {
  const states = Decisions.items(items)
  const lists = Decisions.playerLists(items)
  const plans = Decisions.listOf(items, KeptPlan, Decisions.PLANS_KEEP_FOR, { lenient: true })
  const moves = Decisions.listOf(items, LoggedMove, Decisions.MOVES_KEEP_FOR, { lenient: true })
  const forecasts = Accuracy.forecasts(items, StoredForecast)
  const judged = Answers.make(answers)
  const replays = Accuracy.keptList(items, KeptReplay)
  const markets = Accuracy.marketCalls(items)
  const playerList: Stores.PlayerListStore = {
    playerIds: lists.playerIds,
    save: (scope, ids) => lists.save(scope, ids).pipe(Effect.mapError(refused)),
  }
  return {
    items: {
      states: (scope) => states.states(scope).pipe(Effect.orElseSucceed(() => ({}))),
      save: (scope, found) => states.save(scope, found).pipe(Effect.mapError(refused)),
    },
    untouchables: playerList,
    watchlists: playerList,
    plans: {
      moves: (scope) =>
        Effect.map(orNone(plans.read(scope)), (kept): ReadonlyArray<PlannedMove> => kept.map((move) => ({ ...move, void: "", done: null }))),
      save: (scope, kept) =>
        plans
          .save(
            scope,
            kept.map(({ void: _void, done: _done, ...move }) => move),
          )
          .pipe(Effect.mapError(refused)),
    },
    moves: {
      moves: (scope) => orNone(moves.read(scope)),
      save: (scope, kept) => moves.save(scope, kept).pipe(Effect.mapError(refused)),
    },
    forecasts: {
      forecasts: (scope) => Effect.map(forecasts.forecasts(scope), (kept) => kept.map(withDefaults)),
      scopes: forecasts.scopes,
      save: (scope, kept) => forecasts.save(scope, kept).pipe(Effect.mapError(refused)),
    },
    judgments: {
      latest: (scope) => judged.latest(scope, ScoutReport).pipe(Effect.orElseSucceed(() => Option.none())),
      save: (scope, kept) => judged.save(scope, ScoutReport, kept).pipe(Effect.mapError(refused)),
    },
    replays: {
      weeks: (scope) =>
        Effect.map(replays.read(scope), (found) =>
          found.map((week) => ({
            week: week.week,
            calls: week.calls.map(([c, o]) => [c, o] as const),
            yours: week.yours === undefined || week.yours === null ? null : withDefaults(week.yours),
          })),
        ),
      save: (scope, weeks) => replays.write(scope, weeks.map((week) => ({ ...week, calls: week.calls.map(([c, o]) => [c, o]) }))).pipe(Effect.mapError(refused)),
    },
    markets: {
      calls: markets.calls,
      save: (scope, calls) => markets.save(scope, calls).pipe(Effect.mapError(refused)),
    },
  }
}
