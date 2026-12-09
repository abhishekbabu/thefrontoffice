import { ItemState } from "@fo/domain"
import type { DiskCache } from "@fo/platforms"
import { Duration, Effect, Option, Schema } from "effect"
import * as KeptStore from "./KeptStore"
import { Text } from "./Lenient"

/**
 * The manager's own decisions, each one entry per league beside the others,
 * replaced whole on each change: `storage/items.py`, `player_lists.py`,
 * `pins.py`, `builds.py`, `moves.py`, `plans.py`, `verdicts.py`. The
 * stores whose model is the API's own take its schema from `@fo/domain`
 * when they are wired, so none is defined twice.
 */

/** Decisions about to-do items, by item key; kept a season, so a dismissal someone still meant stays. */
export const ITEMS_KEEP_FOR = Duration.days(180)

export const items = (cache: DiskCache.DiskCache) => {
  const store = KeptStore.make(cache, {
    schema: Schema.Record(Schema.String, ItemState),
    keepFor: ITEMS_KEEP_FOR,
    formerNames: true,
  })
  return {
    states: (scope: string) => Effect.map(store.read(scope), Option.getOrElse(() => ({}))),
    save: store.write,
  }
}

/** Untouchables and the watched, one list a league; kept a year from the last change. */
export const PLAYER_LISTS_KEEP_FOR = Duration.days(365)

export const playerLists = (cache: DiskCache.DiskCache) => {
  const store = KeptStore.make(cache, { schema: Schema.Array(Text), keepFor: PLAYER_LISTS_KEEP_FOR })
  return {
    playerIds: (scope: string) =>
      Effect.map(KeptStore.readOrNothing(store, scope), Option.getOrElse((): ReadonlyArray<string> => [])),
    save: store.write,
  }
}

/** The leagues pinned, one entry across every competition; kept a year from the last change. */
export const PINS_SCOPE = "pins:leagues"
export const PINS_KEEP_FOR = Duration.days(365)

/** A list of a domain model, one entry per scope: what moves, plans, pins and verdicts keep. */
export const listOf = <A, I>(
  cache: DiskCache.DiskCache,
  model: Schema.Codec<A, I>,
  keepFor: Duration.Duration,
  options: { readonly lenient?: boolean } = {},
) => {
  const store = KeptStore.make(cache, { schema: Schema.Array(model), keepFor })
  const none = (): ReadonlyArray<A> => []
  return {
    /** What is kept; with `lenient`, a list that no longer reads is read as none, as `verdicts.py` does. */
    read: (scope: string) =>
      options.lenient === true
        ? Effect.map(KeptStore.readOrNothing(store, scope), Option.getOrElse(none))
        : Effect.map(store.read(scope), Option.getOrElse(none)),
    save: store.write,
  }
}

/** The moves suggested and made; kept a season. */
export const MOVES_KEEP_FOR = Duration.days(270)

/** The moves planned for a later day; kept a season from the last change. Stored without `void` and `done`. */
export const PLANS_KEEP_FOR = Duration.days(180)

/** The calls on offers evaluated; kept a year. */
export const VERDICTS_KEEP_FOR = Duration.days(365)

/** The build each league's manager chose; kept a year from the last change. What no longer reads is no build. */
export const BUILDS_KEEP_FOR = Duration.days(365)

export const one = <A, I>(cache: DiskCache.DiskCache, model: Schema.Codec<A, I>, keepFor: Duration.Duration) => {
  const store = KeptStore.make(cache, { schema: model, keepFor })
  return { read: (scope: string) => KeptStore.readOrNothing(store, scope), save: store.write }
}
