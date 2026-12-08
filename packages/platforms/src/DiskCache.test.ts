import { SqliteClient } from "@effect/sql-sqlite-node"
import { assert, describe, it } from "@effect/vitest"
import { DateTime, Duration, Effect, Option } from "effect"
import { SqlClient } from "effect/sql"
import { TestClock } from "effect/testing"
import { deflateSync } from "node:zlib"
import * as DiskCache from "./DiskCache"

/** A row as the Python app writes one: zlib-compressed JSON, stored at an aware UTC instant. */
const python = (value: unknown) => deflateSync(Buffer.from(JSON.stringify(value)), { level: 1 })

const STORED = "2026-12-08T07:50:44.175292+00:00"

/** A cache whose database holds `rows`, read at `minutes` after `STORED`. */
const cacheWith = (rows: ReadonlyArray<readonly [string, Uint8Array, string]>, minutes = 0) =>
  Effect.gen(function* () {
    const sql = yield* SqlClient.SqlClient
    yield* sql`CREATE TABLE entries (key TEXT PRIMARY KEY, value BLOB NOT NULL, stored_at TEXT NOT NULL)`
    for (const [key, value, stored] of rows) {
      yield* sql`INSERT INTO entries (key, value, stored_at) VALUES (${key}, ${value}, ${stored})`
    }
    yield* TestClock.setTime(DateTime.toEpochMillis(DateTime.makeUnsafe(STORED)) + minutes * 60_000)
    return yield* DiskCache.make
  })

const memory = SqliteClient.layer({ filename: ":memory:" })

const TTL = Duration.minutes(10)

describe("DiskCache, over the database the Python app writes", () => {
  it.effect("reads a value within its TTL, with the instant it was stored", () =>
    Effect.gen(function* () {
      const cache = yield* cacheWith([["entry_7", python({ id: 7, name: "é" }), STORED]], 9)
      const hit = yield* cache.lookup("entry_7", TTL)

      assert.deepStrictEqual(Option.map(hit, ({ value }) => value), Option.some({ id: 7, name: "é" }))
      assert.strictEqual(
        Option.map(hit, ({ storedAt }) => DateTime.formatIso(storedAt)).pipe(Option.getOrUndefined),
        "2026-12-08T07:50:44.175Z",
      )
    }).pipe(Effect.provide(memory)))

  it.effect("holds a stored null as an answer, not as a miss", () =>
    Effect.gen(function* () {
      const cache = yield* cacheWith([["gone", python(null), STORED]])
      assert.deepStrictEqual(yield* cache.lookup("gone", TTL), Option.some({ value: null, storedAt: DateTime.makeUnsafe(STORED) }))
    }).pipe(Effect.provide(memory)))

  it.effect("misses a value older than its TTL, and a key never stored", () =>
    Effect.gen(function* () {
      const cache = yield* cacheWith([["entry_7", python({ id: 7 }), STORED]], 11)
      assert.isTrue(Option.isNone(yield* cache.lookup("entry_7", TTL)))
      assert.isTrue(Option.isNone(yield* cache.lookup("entry_8", TTL)))
    }).pipe(Effect.provide(memory)))

  it.effect("discards a row it cannot read rather than failing the request", () =>
    Effect.gen(function* () {
      const cache = yield* cacheWith([
        ["not_zlib", new TextEncoder().encode("{}"), STORED],
        ["no_instant", python({}), "yesterday"],
      ])
      assert.isTrue(Option.isNone(yield* cache.lookup("not_zlib", TTL)))
      assert.isTrue(Option.isNone(yield* cache.lookup("no_instant", TTL)))
    }).pipe(Effect.provide(memory)))

  it.effect("misses when the database has no table yet", () =>
    Effect.gen(function* () {
      const cache = yield* DiskCache.make
      assert.isTrue(Option.isNone(yield* cache.lookup("entry_7", TTL)))
      assert.isTrue(Option.isNone(yield* DiskCache.empty.lookup("entry_7", TTL)))
    }).pipe(Effect.provide(memory)))
})
