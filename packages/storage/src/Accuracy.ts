import { KeptMarketCall } from "@fo/domain"
import type { DiskCache } from "@fo/platforms"
import { Duration, Effect, Option, Schema } from "effect"
import * as KeptStore from "./KeptStore"
import { Text } from "./Lenient"

/**
 * What the accuracy page reads a season of, one list a league, replaced whole
 * on each change and kept a year: `storage/forecasts.py`, `market_calls.py`
 * and `lists.py`. A list that no longer reads as its model is nothing kept,
 * never a failure. Forecasts and replayed weeks are the API's own models, so
 * their schemas come from `@fo/domain` when they are wired.
 */

export const KEEP_FOR = Duration.days(365)

/** Where the scopes forecasts are kept under are listed: the cache is read by key, never listed. */
export const SCOPES = "forecasts:scopes"

/** A list of `model`, one entry per scope, read as none where it no longer reads: `KeptList`. */
export const keptList = <A, I>(cache: DiskCache.DiskCache, model: Schema.Codec<A, I>, keepFor: Duration.Duration = KEEP_FOR) => {
  const store = KeptStore.make(cache, { schema: Schema.Array(model), keepFor })
  return {
    read: (scope: string) => Effect.map(KeptStore.readOrNothing(store, scope), Option.getOrElse((): ReadonlyArray<A> => [])),
    write: store.write,
  }
}

/** Each week's chance as first forecast, and the scopes any are kept under: `DiskForecastStore`. */
export const forecasts = <A, I>(cache: DiskCache.DiskCache, model: Schema.Codec<A, I>) => {
  const kept = keptList(cache, model)
  const listed = keptList(cache, Text)
  return {
    forecasts: kept.read,
    scopes: listed.read(SCOPES),
    /** Keep `scope`'s forecasts, and list the scope where it is new. */
    save: (scope: string, found: ReadonlyArray<A>) =>
      Effect.gen(function* () {
        yield* kept.write(scope, found)
        const scopes = yield* listed.read(SCOPES)
        if (!scopes.includes(scope)) yield* listed.write(SCOPES, [...scopes, scope])
      }),
  }
}

/** Each call on a player's price as first made, with his figure weeks later once read: `DiskMarketCallStore`. */
export const marketCalls = (cache: DiskCache.DiskCache) => {
  const kept = keptList(cache, KeptMarketCall)
  return { calls: kept.read, save: kept.write }
}
