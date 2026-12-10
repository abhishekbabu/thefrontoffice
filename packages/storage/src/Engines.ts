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

/** A finished week replayed: each matchup's chance beside its result, and yours kept whole. */
const KeptReplay = Schema.Struct({
  week: Schema.Number,
  calls: Schema.Array(Schema.Tuple([Schema.Number, Schema.Number])),
  yours: Schema.optionalKey(Schema.NullOr(KeptForecast)),
})

const refused =(error: DiskCache.CacheNotOwnedError) => new CacheUnwritableError({ detail: error.detail })

const orNone = <A>(read: Effect.Effect<ReadonlyArray<A>, unknown>) => read.pipe(Effect.orElseSucceed((): ReadonlyArray<A> => []))

export const stores = (items: DiskCache.DiskCache, answers: DiskCache.DiskCache): Stores.Stores => {
  const states = Decisions.items(items)
  const lists = Decisions.playerLists(items)
  const plans = Decisions.listOf(items, KeptPlan, Decisions.PLANS_KEEP_FOR, { lenient: true })
  const moves = Decisions.listOf(items, LoggedMove, Decisions.MOVES_KEEP_FOR, { lenient: true })
  const forecasts = Accuracy.forecasts(items, KeptForecast)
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
      forecasts: forecasts.forecasts,
      scopes: forecasts.scopes,
      save: (scope, kept) => forecasts.save(scope, kept).pipe(Effect.mapError(refused)),
    },
    judgments: {
      latest: (scope) => judged.latest(scope, ScoutReport).pipe(Effect.orElseSucceed(() => Option.none())),
    },
    replays: {
      weeks: (scope) =>
        Effect.map(replays.read(scope), (found) =>
          found.map((week) => ({ week: week.week, calls: week.calls.map(([c, o]) => [c, o] as const), yours: week.yours ?? null })),
        ),
      save: (scope, weeks) => replays.write(scope, weeks.map((week) => ({ ...week, calls: week.calls.map(([c, o]) => [c, o]) }))).pipe(Effect.mapError(refused)),
    },
    markets: {
      calls: markets.calls,
      save: (scope, calls) => markets.save(scope, calls).pipe(Effect.mapError(refused)),
    },
  }
}
