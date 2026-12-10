import { CacheWrites } from "@fo/platforms"
import { assert, describe, it } from "@effect/vitest"
import { ConfigProvider, Effect, Layer } from "effect"
import { KEPT, PORTED, PortMatrix, WritesLive } from "./PortMatrix"

const under = (env: Record<string, string>) => ConfigProvider.layer(ConfigProvider.fromUnknown(env))

const writes = (env: Record<string, string>) =>
  Effect.map(CacheWrites.CacheWrites, (rules) => rules.map((rule) => `${rule.cache}:${String(rule.keys)}`)).pipe(
    Effect.provide(WritesLive.pipe(Layer.provide(under(env)))),
  )

const xpWriters = KEPT[0]!.writers.map((endpoint) => `${endpoint}@${KEPT[0]!.key}`).join(",")

describe("which keys this server writes", () => {
  it.effect("writes what FO_TS_WRITES says where it is set", () =>
    Effect.gen(function* () {
      const rules = yield* writes({ FO_TS_WRITES: "fpl/*", FO_PORTED: xpWriters })
      assert.strictEqual(rules.length, 1)
      assert.isTrue(rules[0]!.startsWith("fpl:"))
    }))

  it.effect("keeps a store only once it serves every read that writes it", () =>
    Effect.gen(function* () {
      const owned = yield* writes({ FO_PORTED: xpWriters })
      const partly = yield* writes({ FO_PORTED: KEPT[0]!.writers.slice(1).map((endpoint) => `${endpoint}@${KEPT[0]!.key}`).join(",") })
      const byDefault = yield* writes({})

      assert.deepStrictEqual(owned.length, 1)
      assert.isTrue(owned[0]!.startsWith("items:"))
      assert.deepStrictEqual(partly, [])
      // Not every xP writer is ported yet, so the Python app still writes it.
      assert.deepStrictEqual(
        byDefault.filter((rule) => rule.startsWith("items:")),
        KEPT[0]!.writers.every((endpoint) => PORTED.includes(`${endpoint}@${KEPT[0]!.key}`)) ? owned : [],
      )
      // The week's judgment is kept only by judging it, which this server serves for FPL.
      assert.include(byDefault, "answers:/^scout:premier-league-fpl:.*$/")
    }))

  it.effect("serves the pairs FO_PORTED lists, and shadows only where told", () =>
    Effect.gen(function* () {
      const matrix = yield* Effect.provide(PortMatrix.use(Effect.succeed), PortMatrix.layer.pipe(Layer.provide(under({ FO_PORTED: "a.b@k", FO_SHADOW: "true" }))))
      const fallback = yield* Effect.provide(PortMatrix.use(Effect.succeed), PortMatrix.layer.pipe(Layer.provide(under({}))))

      assert.isTrue(matrix.serves("a.b", "k"))
      assert.isFalse(matrix.serves("a.b", "other"))
      assert.isTrue(matrix.shadow)
      assert.isFalse(fallback.shadow)
      assert.isTrue(fallback.serves("league.teams", "premier-league-fpl"))
    }))
})
