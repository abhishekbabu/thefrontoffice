import { assert, describe, it } from "@effect/vitest"
import { Cause, DateTime, Duration, Effect, Fiber, Option } from "effect"
import { TestClock } from "effect/testing"
import * as Retry from "./Retry"
import { failureOf, refused } from "./support/Network"

const NOW = DateTime.makeUnsafe("2026-12-09T07:28:00Z")

const status = (code: number, headers: Record<string, string> = {}) => () => new Response("", { status: code, headers })

describe("outage, what says a platform is down", () => {
  it.effect("is a 5xx, a 429 or Yahoo's 999, a timeout or a dropped connection, and no other 4xx", () =>
    Effect.gen(function* () {
      assert.deepStrictEqual(Retry.outage(yield* failureOf(status(503))), Option.some("it answered 503"))
      assert.deepStrictEqual(Retry.outage(yield* failureOf(status(429))), Option.some("it answered 429"))
      // A Response cannot hold 999, which Yahoo sends anyway: the status alone is what is read.
      const denied = () => Object.defineProperty(new Response("", { status: 500 }), "status", { value: Retry.DENIED })
      assert.deepStrictEqual(Retry.outage(yield* failureOf(denied)), Option.some("it answered 999"))
      assert.deepStrictEqual(Retry.outage(yield* failureOf(refused)), Option.some("the connection failed"))
      assert.deepStrictEqual(Retry.outage(new Cause.TimeoutError()), Option.some("it timed out"))
      assert.isTrue(Option.isNone(Retry.outage(yield* failureOf(status(404)))))
      assert.isTrue(Option.isNone(Retry.outage(new Error("a changed payload"))))
      assert.isFalse(Retry.isTransient(yield* failureOf(status(400))))
    }))
})

describe("retryAfter", () => {
  it.effect("reads seconds or an HTTP date, a past date as no wait, and anything else as absent", () =>
    Effect.gen(function* () {
      const after = (value: string) => Effect.map(failureOf(status(429, { "retry-after": value })), (error) => Retry.retryAfter(error, NOW))

      assert.deepStrictEqual(yield* after("7"), Option.some(Duration.seconds(7)))
      assert.deepStrictEqual(yield* after("Wed, 09 Dec 2026 07:28:30 GMT"), Option.some(Duration.seconds(30)))
      assert.deepStrictEqual(yield* after("Wed, 09 Dec 2026 07:00:00 GMT"), Option.some(Duration.zero))
      assert.isTrue(Option.isNone(yield* after("soon")))
      assert.isTrue(Option.isNone(Retry.retryAfter(yield* failureOf(status(429)), NOW)))
      assert.isTrue(Option.isNone(Retry.retryAfter(new Error("x"), NOW)))
    }))
})

describe("retrying", () => {
  /** An effect failing with `error` the first `failures` times, counting its attempts. */
  const flaky = (error: unknown, failures = Number.POSITIVE_INFINITY) => {
    let attempts = 0
    const effect = Effect.suspend(() => {
      attempts += 1
      return attempts <= failures ? Effect.fail(error) : Effect.succeed("answered")
    })
    return { effect, attempts: () => attempts }
  }

  it.effect("tries a transient failure three times in all, then gives back the original error", () =>
    Effect.gen(function* () {
      const down = yield* failureOf(status(503))
      const call = flaky(down)
      const error = yield* Effect.flip(Retry.retrying(Retry.NO_WAIT)(call.effect))

      assert.strictEqual(call.attempts(), 3)
      assert.strictEqual(error, down)
    }))

  it.effect("tries a permanent failure once", () =>
    Effect.gen(function* () {
      const call = flaky(yield* failureOf(status(404)))
      yield* Effect.flip(Retry.retrying(Retry.NO_WAIT)(call.effect))
      assert.strictEqual(call.attempts(), 1)
    }))

  it.effect("does not retry a refusal that asks for longer than the policy would ever wait", () =>
    Effect.gen(function* () {
      const call = flaky(yield* failureOf(status(429, { "retry-after": "60" })))
      yield* Effect.flip(Retry.retrying(Retry.NO_WAIT)(call.effect))
      assert.strictEqual(call.attempts(), 1)
    }))

  it.effect("waits 2s then 4s between attempts, as tenacity's exponential backoff does", () =>
    Effect.gen(function* () {
      const call = flaky(yield* failureOf(status(503)), 2)
      const fiber = yield* Effect.forkChild(Retry.retrying(Retry.DEFAULT)(call.effect))
      yield* TestClock.adjust(Duration.millis(1999))
      assert.strictEqual(call.attempts(), 1)
      yield* TestClock.adjust(Duration.millis(1))
      assert.strictEqual(call.attempts(), 2)
      yield* TestClock.adjust(Duration.millis(3999))
      assert.strictEqual(call.attempts(), 2)
      yield* TestClock.adjust(Duration.millis(1))
      assert.strictEqual(yield* Fiber.join(fiber), "answered")
    }))

  it.effect("waits as long as a Retry-After asks where that is longer than the backoff", () =>
    Effect.gen(function* () {
      const call = flaky(yield* failureOf(status(429, { "retry-after": "10" })), 1)
      const fiber = yield* Effect.forkChild(Retry.retrying(Retry.DEFAULT)(call.effect))
      yield* TestClock.adjust(Duration.seconds(9))
      assert.strictEqual(call.attempts(), 1)
      yield* TestClock.adjust(Duration.seconds(1))
      assert.strictEqual(yield* Fiber.join(fiber), "answered")
    }))

  it.effect("waits by default, and a test's policy does not", () =>
    Effect.gen(function* () {
      assert.isTrue((yield* Retry.RetryPolicy).waits)
      assert.isFalse(Retry.NO_WAIT.waits)
      assert.strictEqual(Retry.NO_WAIT.attempts, Retry.DEFAULT.attempts)
    }))
})
