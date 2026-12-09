import { assert, describe, it } from "@effect/vitest"
import { DateTime, Effect, Option, Schema } from "effect"
import { TestClock } from "effect/testing"
import { readFileSync } from "node:fs"
import * as Timestamps from "./Timestamps"

/** How Python's `parse_utc` read each text: `scripts/record_cache_rows.py`. */
const recorded = Schema.decodeUnknownSync(
  Schema.Struct({ timestamps: Schema.Array(Schema.Struct({ text: Schema.String, utc: Schema.NullOr(Schema.String) })) }),
)(JSON.parse(readFileSync(new URL("./fixtures/disk-cache/expected.json", import.meta.url), "utf8")))

const millis = (text: string) => DateTime.toEpochMillis(DateTime.makeUnsafe(text))

describe("parseUtc", () => {
  for (const { text, utc } of recorded.timestamps) {
    it.effect(`reads ${JSON.stringify(text)} as Python does`, () =>
      Effect.gen(function* () {
        const parsed = yield* Effect.result(Timestamps.parseUtc(text))
        if (utc === null) {
          assert.isTrue(parsed._tag === "Failure", text)
        } else {
          assert.strictEqual(parsed._tag === "Success" ? DateTime.toEpochMillis(parsed.success) : NaN, millis(utc))
        }
      }))
  }

  it.effect("says which text it could not read", () =>
    Effect.gen(function* () {
      const error = yield* Effect.flip(Timestamps.parseUtc("soon"))
      assert.include(error.message, '"soon"')
    }))

  it.effect("places a stored instant only where it carries its offset", () =>
    Effect.sync(() => {
      assert.isTrue(Option.isSome(Timestamps.parseAware("2026-12-08T07:50:44.175292+00:00")))
      assert.isTrue(Option.isSome(Timestamps.parseAware("2026-12-08T07:50:44Z")))
      assert.isTrue(Option.isNone(Timestamps.parseAware("2026-12-08T07:50:44")))
      assert.isTrue(Option.isNone(Timestamps.parseAware("2026-13-08T07:50:44+00:00")))
    }))
})

describe("formatPython", () => {
  it.effect("spells an instant as `isoformat()` does, leaving off a fraction of nought", () =>
    Effect.sync(() => {
      assert.strictEqual(Timestamps.formatPython(DateTime.makeUnsafe("2026-12-08T07:50:44.175Z")), "2026-12-08T07:50:44.175000+00:00")
      assert.strictEqual(Timestamps.formatPython(DateTime.makeUnsafe("2026-12-08T07:50:44Z")), "2026-12-08T07:50:44+00:00")
    }))
})

describe("the Pacific calendar", () => {
  it.effect("dates an evening game in Los Angeles on its own day, in winter and in summer", () =>
    Effect.sync(() => {
      // 7:30pm Pacific is already tomorrow in UTC: -08:00 in December, -07:00 in July.
      assert.strictEqual(Timestamps.isoDate(DateTime.makeUnsafe("2026-12-09T03:30:00Z")), "2026-12-08")
      assert.strictEqual(Timestamps.isoDate(DateTime.makeUnsafe("2026-07-09T02:30:00Z")), "2026-07-08")
      assert.strictEqual(Timestamps.isoDate(DateTime.makeUnsafe("2026-12-09T08:00:00Z")), "2026-12-09")
    }))

  it.effect("reads today off the clock, on Pacific's calendar unless told otherwise", () =>
    Effect.gen(function* () {
      yield* TestClock.setTime(millis("2026-12-09T03:30:00Z"))
      assert.strictEqual(yield* Timestamps.today(), "2026-12-08")
      assert.strictEqual(yield* Timestamps.today(DateTime.zoneMakeOffset(0)), "2026-12-09")
    }))
})

describe("parseHttpDate", () => {
  it.effect("reads a Retry-After date and nothing else", () =>
    Effect.sync(() => {
      assert.deepStrictEqual(
        Option.map(Timestamps.parseHttpDate("Wed, 09 Dec 2026 07:28:00 GMT"), DateTime.toEpochMillis),
        Option.some(millis("2026-12-09T07:28:00Z")),
      )
      assert.isTrue(Option.isNone(Timestamps.parseHttpDate("tomorrow")))
      assert.isTrue(Option.isNone(Timestamps.parseHttpDate("Wed, 99 Foo 2026 07:28:00 GMT")))
    }))
})

describe("UtcFromString", () => {
  it.effect("decodes a platform's timestamp and encodes an instant as Python writes one", () =>
    Effect.gen(function* () {
      const decoded = yield* Schema.decodeUnknownEffect(Timestamps.UtcFromString)("2026-12-08 07:50:44.5")
      assert.strictEqual(DateTime.toEpochMillis(decoded), millis("2026-12-08T07:50:44.5Z"))
      assert.strictEqual(yield* Schema.encodeEffect(Timestamps.UtcFromString)(decoded), "2026-12-08T07:50:44.500000+00:00")
      const refused = yield* Effect.flip(Schema.decodeUnknownEffect(Timestamps.UtcFromString)("soon"))
      assert.include(refused.message, "ISO-8601")
    }))
})
