import { assert, describe, it } from "@effect/vitest"
import { ConfigProvider, Effect, Layer } from "effect"
import * as CacheWrites from "./CacheWrites"

describe("CacheWrites, which keys this server writes", () => {
  it.effect("matches a cache's keys by glob, whole keys only", () =>
    Effect.gen(function* () {
      const rules = yield* CacheWrites.parse(" fpl/* , items/*:premier-league-fpl:*,items/fpl-xp:2026:1.5")

      assert.isTrue(CacheWrites.owns(rules, "fpl", "bootstrap"))
      assert.isTrue(CacheWrites.owns(rules, "items", "moves:premier-league-fpl:1617"))
      assert.isTrue(CacheWrites.owns(rules, "items", "fpl-xp:2026:1.5"))
      assert.isFalse(CacheWrites.owns(rules, "items", "fpl-xp:2026:105"))
      assert.isFalse(CacheWrites.owns(rules, "items", "moves:nba-yahoo:1"))
      assert.isFalse(CacheWrites.owns(rules, "sleeper", "bootstrap"))
    }))

  it.effect("refuses a pattern that names no cache or no keys", () =>
    Effect.gen(function* () {
      for (const pattern of ["fpl", "/x", "fpl/"]) {
        const error = yield* Effect.flip(CacheWrites.parse(pattern))
        assert.include(error.message, pattern)
      }
    }))

  it.effect("writes nothing unless FO_TS_WRITES says", () =>
    Effect.gen(function* () {
      const read = (env: Record<string, string>) =>
        CacheWrites.CacheWrites.pipe(
          Effect.provide(CacheWrites.layerConfig.pipe(Layer.provide(ConfigProvider.layer(ConfigProvider.fromUnknown(env))))),
        )

      assert.deepStrictEqual(yield* read({}), [])
      assert.deepStrictEqual(yield* CacheWrites.CacheWrites, [])
      assert.strictEqual((yield* read({ FO_TS_WRITES: "fpl/*" })).length, 1)
    }))
})
