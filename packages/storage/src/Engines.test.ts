import { assert, describe, it } from "@effect/vitest"
import type { KeptForecast, LoggedMove, PlannedMove } from "@fo/domain"
import { Effect, Option } from "effect"
import * as Engines from "./Engines"
import { cacheIn, scratch } from "./support/Caches"

const PLAN: PlannedMove = {
  day: "2026-12-10",
  drop_id: "7",
  drop_name: "Seven",
  add_id: "",
  add_name: "",
  returning: "",
  move_id: "abc",
  void: "gone",
  done: "2026-12-11",
}

const MOVE: LoggedMove = {
  key: "start:1:2",
  kind: "lineup",
  title: "Start One over Two",
  reason: "Form.",
  verdict: null,
  win_change: null,
  pickup: null,
  swings: [],
  into: [{ player_id: "1", name: "One" }],
  out: [],
  suggested_at: "2026-12-10T08:00:00Z",
  made_at: null,
  week: null,
  outcome: [],
}

const FORECAST: KeptForecast = {
  week: 15,
  win: 0.6,
  categories: {},
  at: "2026-12-10T08:00:00Z",
  result: null,
  category_results: {},
  begun: false,
  replayed: false,
}

/** The engines' stores over a fresh items and answers cache, writing what `writes` gives this server. */
const opened = (writes: string) =>
  Effect.gen(function* () {
    const directory = yield* scratch()
    const items = yield* cacheIn(directory, writes, "items")
    const answers = yield* cacheIn(yield* scratch(), writes, "answers")
    return Engines.stores(items, answers)
  })

describe("the engines' stores", () => {
  it.effect("keep and read back each record, a plan without what is read against the rosters", () =>
    Effect.gen(function* () {
      const stores = yield* opened("items/*")
      yield* stores.items.save("items:k:1", { a: { key: "a", dismissed_as: "f" } })
      yield* stores.untouchables.save("untouchables:k:1", ["7"])
      yield* stores.plans.save("plans:k:1", [PLAN])
      yield* stores.moves.save("moves:k:1", [MOVE])
      yield* stores.forecasts.save("forecasts:k:1", [FORECAST])

      assert.deepStrictEqual(yield* stores.items.states("items:k:1"), { a: { key: "a", dismissed_as: "f" } })
      assert.deepStrictEqual(yield* stores.watchlists.playerIds("untouchables:k:1"), ["7"])
      assert.deepStrictEqual(yield* stores.plans.moves("plans:k:1"), [{ ...PLAN, void: "", done: null }])
      assert.deepStrictEqual(yield* stores.moves.moves("moves:k:1"), [MOVE])
      assert.deepStrictEqual(yield* stores.forecasts.forecasts("forecasts:k:1"), [FORECAST])
      assert.deepStrictEqual(yield* stores.forecasts.scopes, ["forecasts:k:1"])
      assert.isTrue(Option.isNone(yield* stores.judgments.latest("scout:k:1")))
      const replayed = { week: 2, calls: [[0.6, 1] as const], yours: FORECAST }
      yield* stores.replays.save("hindcasts:k:1", [replayed])
      assert.deepStrictEqual(yield* stores.replays.weeks("hindcasts:k:1"), [replayed])
      const call = { player_id: "1", player: "One", call: "sell_high" as const, then: 5, measure: "pts", at: "2026-12-10T08:00:00Z", later: null }
      yield* stores.markets.save("market:k:1", [call])
      assert.deepStrictEqual(yield* stores.markets.calls("market:k:1"), [call])
      assert.strictEqual((yield* Effect.flip(Engines.stores(yield* cacheIn(yield* scratch()), yield* cacheIn(yield* scratch(), "", "answers")).replays.save("h", []))).code, "cache_unwritable")
    }).pipe(Effect.scoped))

  it.effect("read a forecast kept before a week's start or a replay was noted as not noted and not replayed", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const items = yield* cacheIn(directory, "items/*", "items")
      const stores = Engines.stores(items, yield* cacheIn(yield* scratch(), "", "answers"))
      yield* items.set("forecasts:k:1", [{ week: 3, win: 0.5, at: "2026-12-01T00:00:00Z" }])
      yield* items.set("hindcasts:k:1", [{ week: 3, calls: [[0.5, 1]], yours: { week: 3, win: 0.5, at: "2026-12-01T00:00:00Z" } }])
      const old = { ...FORECAST, week: 3, win: 0.5, at: "2026-12-01T00:00:00Z", begun: null }
      assert.deepStrictEqual(yield* stores.forecasts.forecasts("forecasts:k:1"), [old])
      assert.deepStrictEqual((yield* stores.replays.weeks("hindcasts:k:1"))[0]?.yours, old)
    }).pipe(Effect.scoped))

  it.effect("refuse every write the Python app owns, as the store's own failure", () =>
    Effect.gen(function* () {
      const stores = yield* opened("")
      const refusals = yield* Effect.all(
        [
          stores.items.save("items:k:1", {}),
          stores.untouchables.save("untouchables:k:1", []),
          stores.plans.save("plans:k:1", []),
          stores.moves.save("moves:k:1", []),
          stores.forecasts.save("forecasts:k:1", []),
        ].map(Effect.flip),
      )
      assert.deepStrictEqual(
        refusals.map((error) => error.code),
        Array(5).fill("cache_unwritable"),
      )
      assert.deepStrictEqual(yield* stores.plans.moves("plans:k:1"), [])
    }).pipe(Effect.scoped))
})
