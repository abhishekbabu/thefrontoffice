import { assert, describe, it } from "@effect/vitest"
import { Duration, Effect, Fiber, Layer } from "effect"
import { TestClock } from "effect/testing"
import * as JsonApiClient from "./Http"
import { NO_WAIT, RetryPolicy } from "./Retry"
import { cacheIn, holding, scratch } from "./support/Caches"
import { network, refused } from "./support/Network"

/** A platform's two errors, told apart by tag. */
type Failed = { readonly _tag: "error"; readonly detail: string } | { readonly _tag: "unavailable"; readonly outage: string }

const errors = {
  error: (detail: string): Failed => ({ _tag: "error", detail }),
  unavailable: (outage: string): Failed => ({ _tag: "unavailable", outage }),
}

/** A client over `cache`, the network answering `answer`, retrying without waiting. */
const clientOver = (cache: ReturnType<typeof holding>, answer: Parameters<typeof network>[0]) => {
  const net = network(answer)
  const client = JsonApiClient.make({ name: "Sleeper", cache, ...errors }).pipe(
    Effect.provide(Layer.mergeAll(net.layer, Layer.succeed(RetryPolicy, NO_WAIT))),
  )
  return { asked: net.asked, client }
}

const URL_ = "https://platform.test/players"

describe("JsonApiClient.get", () => {
  it.effect("answers the JSON the platform sent", () =>
    Effect.gen(function* () {
      const { client } = clientOver(holding({}), () => Response.json({ id: 1 }))
      assert.deepStrictEqual(yield* (yield* client).get(URL_), { id: 1 })
    }))

  it.effect("tells a request turned down from a platform that is down, retrying only the second", () =>
    Effect.gen(function* () {
      const missing = clientOver(holding({}), () => new Response("", { status: 404 }))
      const down = clientOver(holding({}), () => new Response("", { status: 502 }))
      const gone = clientOver(holding({}), refused)

      const notFound = yield* Effect.flip((yield* missing.client).get(URL_))
      const unavailable = yield* Effect.flip((yield* down.client).get(URL_))
      const unreachable = yield* Effect.flip((yield* gone.client).get(URL_))

      assert.strictEqual(notFound._tag, "error")
      assert.include(notFound._tag === "error" ? notFound.detail : "", "Sleeper request failed")
      assert.deepStrictEqual(unavailable, { _tag: "unavailable", outage: "it answered 502" })
      assert.deepStrictEqual(unreachable, { _tag: "unavailable", outage: "the connection failed" })
      assert.deepStrictEqual([missing.asked.length, down.asked.length, gone.asked.length], [1, 3, 3])
    }))

  it.effect("gives up on a platform that does not answer within the timeout, as down", () =>
    Effect.gen(function* () {
      const { client } = clientOver(holding({}), () => new Promise<Response>(() => undefined))
      const fiber = yield* Effect.forkChild(Effect.flip((yield* client).get(URL_, Duration.seconds(5))))
      for (let attempt = 0; attempt < 3; attempt++) yield* TestClock.adjust(Duration.seconds(5))

      assert.deepStrictEqual(yield* Fiber.join(fiber), { _tag: "unavailable", outage: "it timed out" })
    }))

  it.effect("calls an answer that is not JSON a failed request, not an outage", () =>
    Effect.gen(function* () {
      const { client } = clientOver(holding({}), () => new Response("<html>", { status: 200 }))
      const error = yield* Effect.flip((yield* client).get(URL_))
      assert.strictEqual(error._tag, "error")
    }))
})

describe("JsonApiClient.cached", () => {
  it.effect("answers from the cache without the network, and fetches and trims a miss", () =>
    Effect.gen(function* () {
      const { asked, client } = clientOver(holding({ players: ["cached"] }), () => Response.json({ big: [1, 2], kept: 3 }))
      const api = yield* client

      assert.deepStrictEqual(yield* api.cached("players", URL_, Duration.days(1)), ["cached"])
      assert.deepStrictEqual(yield* api.cached("state", URL_, Duration.days(1), { keep: (raw) => (raw as { kept: number }).kept }), 3)
      assert.deepStrictEqual(asked, [URL_])
    }))

  it.effect("forgets through the cache, so the next read fetches", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "sleeper/*", "sleeper")
      const { asked, client } = clientOver(cache, () => Response.json({ n: 1 }))
      const api = yield* client
      yield* api.cached("players", URL_, Duration.days(1))
      assert.strictEqual(yield* api.forget((key) => key === "players"), 1)
      yield* api.cached("players", URL_, Duration.days(1))

      assert.strictEqual(asked.length, 2)
    }).pipe(Effect.scoped))
})

describe("fetchMany and cachedMany", () => {
  it.effect("fetches only the misses, and reports each failure under its key without failing the rest", () =>
    Effect.gen(function* () {
      const { asked, client } = clientOver(holding({ "week-1": "cached" }), (url) =>
        url.endsWith("/3") ? new Response("", { status: 404 }) : Response.json(url.slice(-1)),
      )
      const batch = yield* (yield* client).cachedMany(
        { "week-1": "https://platform.test/1", "week-2": "https://platform.test/2", "week-3": "https://platform.test/3" },
        { "week-1": Duration.days(1), "week-2": Duration.minutes(5), "week-3": Duration.minutes(5) },
        (raw) => `${String(raw)}!`,
      )

      assert.deepStrictEqual([...batch.values], [["week-1", "cached"], ["week-2", "2!"]])
      assert.deepStrictEqual([...batch.failures.keys()], ["week-3"])
      assert.deepStrictEqual(asked.sort(), ["https://platform.test/2", "https://platform.test/3"])
      assert.strictEqual(yield* JsonApiClient.value(batch, "week-2"), "2!")
      assert.strictEqual((yield* Effect.flip(JsonApiClient.value(batch, "week-3")))._tag, "error")
    }))

  it.effect("fetches eight at a time", () =>
    Effect.gen(function* () {
      let running = 0
      let most = 0
      const fetches = Object.fromEntries(
        Array.from({ length: 20 }, (_, i) => [
          `k${i}`,
          Effect.acquireUseRelease(
            Effect.sync(() => {
              running += 1
              most = Math.max(most, running)
            }),
            () => Effect.yieldNow,
            () => Effect.sync(() => (running -= 1)),
          ),
        ]),
      )
      const batch = yield* JsonApiClient.fetchMany(holding({}), fetches, Duration.days(1))

      assert.strictEqual(batch.values.size, 20)
      assert.strictEqual(most, JsonApiClient.MAX_PARALLEL_REQUESTS)
    }))

  it.effect("rekeys a batch under the caller's keys, and dies on a key nothing fetched", () =>
    Effect.gen(function* () {
      const batch = { values: new Map([["k1", 10]]), failures: new Map([["k2", "down"]]) }
      const mine = JsonApiClient.rekeyed(batch, new Map([[1, "k1"], [2, "k2"], [3, "k3"]]))

      assert.deepStrictEqual([...mine.values], [[1, 10]])
      assert.deepStrictEqual([...mine.failures], [[2, "down"]])
      const exit = yield* Effect.exit(JsonApiClient.value(mine, 3))
      assert.strictEqual(exit._tag, "Failure")
    }))
})
