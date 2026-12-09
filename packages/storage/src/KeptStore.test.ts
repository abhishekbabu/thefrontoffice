import { assert, describe, it } from "@effect/vitest"
import { DateTime, Duration, Effect, Option, Schema } from "effect"
import { TestClock } from "effect/testing"
import * as KeptStore from "./KeptStore"
import * as Scopes from "./Scopes"
import { cacheIn, scratch } from "./support/Caches"

const Pin = Schema.Struct({ key: Schema.String, league_id: Schema.String })

describe("KeptStore", () => {
  it.effect("keeps a value under its scope and reads it back while it is kept", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/*")
      const store = KeptStore.make(cache, { schema: Schema.Array(Pin), keepFor: Duration.days(365) })
      yield* store.write("pins:leagues", [{ key: "nfl-sleeper", league_id: "1" }])

      assert.deepStrictEqual(yield* store.read("pins:leagues"), Option.some([{ key: "nfl-sleeper", league_id: "1" }]))
      assert.isTrue(Option.isNone(yield* store.read("pins:other")))
      yield* TestClock.adjust(Duration.days(366))
      assert.isTrue(Option.isNone(yield* store.read("pins:leagues")))
    }).pipe(Effect.scoped))

  it.effect("fails on what no longer reads as the model, unless the store takes that as nothing kept", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/*")
      yield* cache.set("pins:leagues", [{ key: 1 }])
      const store = KeptStore.make(cache, { schema: Schema.Array(Pin), keepFor: Duration.days(365) })
      const error = yield* Effect.flip(store.read("pins:leagues"))

      assert.strictEqual(error.code, "error")
      assert.include(error.detail, "pins:leagues")
      assert.isTrue(Option.isNone(yield* KeptStore.readOrNothing(store, "pins:leagues")))
    }).pipe(Effect.scoped))

  it.effect("refuses to keep a scope the Python app writes", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch())
      const store = KeptStore.make(cache, { schema: Schema.String, keepFor: Duration.days(1) })
      assert.strictEqual((yield* Effect.flip(store.write("x", "y")))._tag, "CacheNotOwnedError")
    }).pipe(Effect.scoped))
})

describe("Scopes", () => {
  it.effect("takes a scope apart as it was put together", () =>
    Effect.sync(() => {
      assert.strictEqual(Scopes.scope("wire", "nfl-sleeper", "1", "42"), "wire:nfl-sleeper:1:42")
      assert.deepStrictEqual(Scopes.parts("wire:nfl-sleeper:1:42"), Option.some(["wire", "nfl-sleeper", ["1", "42"]] as const))
      assert.isTrue(Option.isNone(Scopes.parts("pins")))
      assert.deepStrictEqual(Scopes.former("scout:nfl-sleeper:1"), Option.some("scout:NFL (Sleeper):1"))
      assert.isTrue(Option.isNone(Scopes.former("scout:espn-nba:1")))
      assert.isTrue(Option.isNone(Scopes.former("pins")))
    }))

  const STORED = DateTime.makeUnsafe("2026-10-28T08:32:23.939Z")

  it.effect("finds what was filed under the former name, and refiles it, keeping its age, where it may", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/*")
      yield* cache.set("items:NFL (Sleeper):1", { a: { key: "a" } }, STORED)
      const store = KeptStore.make(cache, { schema: Schema.Unknown, keepFor: Duration.days(3650), formerNames: true })

      assert.deepStrictEqual(yield* store.read("items:nfl-sleeper:1"), Option.some({ a: { key: "a" } }))
      assert.deepStrictEqual(
        Option.map(yield* cache.lookup("items:nfl-sleeper:1", Duration.days(3650)), (hit) => hit.storedAt),
        Option.some(STORED),
      )
      assert.isTrue(Option.isNone(yield* store.read("items:nfl-sleeper:2")))
      assert.isTrue(Option.isNone(yield* store.read("items:espn-nba:1")))
    }).pipe(Effect.scoped))

  it.effect("leaves the refiling to Python where Python writes the scope", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const writer = yield* cacheIn(directory, "items/*")
      yield* writer.set("items:NFL (Sleeper):1", { a: 1 }, STORED)
      const reader = yield* cacheIn(directory)
      const found = yield* Scopes.read(reader, "items:nfl-sleeper:1", Duration.days(3650))

      assert.deepStrictEqual(found, Option.some({ a: 1 }))
      assert.isTrue(Option.isNone(yield* reader.lookup("items:nfl-sleeper:1", Duration.days(3650))))
    }).pipe(Effect.scoped))
})
