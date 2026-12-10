import { assert, describe, it } from "@effect/vitest"
import { Effect, Option } from "effect"
import { FPL_PREFIX, projections } from "./Projections"
import { cacheIn, scratch } from "./support/Caches"

describe("pre-game projections", () => {
  it.effect("keeps a gameweek's xP under its competition's prefix and reads it back as numbers", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/fpl-xp:*")
      const log = projections(cache, FPL_PREFIX)
      yield* log.keep("2026", 14, { "7": 5.5, "8": 2 })

      assert.deepStrictEqual(yield* log.week("2026", 14), Option.some({ "7": 5.5, "8": 2 }))
      assert.isTrue(Option.isNone(yield* log.week("2026", 15)))
    }).pipe(Effect.scoped))

  it.effect("reads a kept value that is no record of players as nothing kept", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/*")
      yield* cache.set(`${FPL_PREFIX}2026:14`, [5.5])

      assert.isTrue(Option.isNone(yield* projections(cache, FPL_PREFIX).week("2026", 14)))
    }).pipe(Effect.scoped))

  it.effect("refuses to keep what another process writes", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/other:*")
      const error = yield* Effect.flip(projections(cache, FPL_PREFIX).keep("2026", 14, { "7": 5.5 }))

      assert.strictEqual(error.code, "cache_unwritable")
    }).pipe(Effect.scoped))
})
