import { SqliteClient } from "@effect/sql-sqlite-node"
import { assert, describe, it } from "@effect/vitest"
import { Config, ConfigProvider, Context, DateTime, Duration, Effect, Layer, Option, Schema } from "effect"
import { SqlClient } from "effect/sql"
import { TestClock } from "effect/testing"
import { existsSync, readFileSync, writeFileSync } from "node:fs"
import { join } from "node:path"
import { fileURLToPath } from "node:url"
import { inflateSync } from "node:zlib"
import { CacheWrites, layerConfig } from "./CacheWrites"
import * as DiskCache from "./DiskCache"
import * as PyJson from "./PyJson"
import { cacheIn, NodeLayer, open, scratch } from "./support/Caches"

/** Rows the Python app's own `DiskCache.set` wrote: `scripts/record_cache_rows.py`. */
const FIXTURE = fileURLToPath(new URL("./fixtures/disk-cache/", import.meta.url))
const CACHE = join(FIXTURE, "cache")

const Expected = Schema.Struct({
  rows: Schema.Record(Schema.String, Schema.Struct({ json: Schema.String, stored_at: Schema.String, blob: Schema.String, exact: Schema.Boolean })),
  legacy: Schema.Struct({ key: Schema.String, file: Schema.String, value: Schema.Unknown, stored_at: Schema.String }),
})

const expected = Schema.decodeUnknownSync(Expected)(JSON.parse(readFileSync(join(FIXTURE, "expected.json"), "utf8")))

const LONG = Duration.days(3650)

/** The instant a row was stored, as `DateTime` holds it. */
const at = (text: string) => DateTime.makeUnsafe(text)

/** Set the test clock to `text`, plus `minutes`. */
const clockAt = (text: string, minutes = 0) => TestClock.setTime(DateTime.toEpochMillis(at(text)) + minutes * 60_000)

/** The raw rows a database holds, read past any cache. */
const rawRows = (directory: string) =>
  Effect.gen(function* () {
    const sql = yield* SqlClient.SqlClient
    return yield* sql<{ key: string; value: Uint8Array; stored_at: string }>`SELECT key, value, stored_at FROM entries`
  }).pipe(Effect.provide(SqliteClient.layer({ filename: join(directory, DiskCache.DATABASE), readonly: true, disableWAL: true })))

/** A row written past every cache, as the Python app would while this server runs. */
const pythonWrites = (directory: string, key: string, value: unknown, storedAt: string) =>
  Effect.gen(function* () {
    const sql = yield* SqlClient.SqlClient
    yield* sql`INSERT INTO entries (key, value, stored_at) VALUES (${key}, ${DiskCache.compress(value)}, ${storedAt})
               ON CONFLICT (key) DO UPDATE SET value = excluded.value, stored_at = excluded.stored_at`
  }).pipe(Effect.provide(SqliteClient.layer({ filename: join(directory, DiskCache.DATABASE) })))

describe("DiskCache, over rows the Python app wrote", () => {
  it.effect("reads every row as Python stored it, the instant to the millisecond", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(CACHE))
      yield* clockAt("2026-12-09T00:00:00Z")
      for (const [key, row] of Object.entries(expected.rows)) {
        const hit = yield* cache.lookup(key, LONG)
        assert.isTrue(Option.isSome(hit), key)
        assert.deepStrictEqual(Option.map(hit, (found) => found.value), Option.some(PyJson.loads(row.json)), key)
        assert.strictEqual(
          Option.map(hit, (found) => DateTime.toEpochMillis(found.storedAt)).pipe(Option.getOrUndefined),
          DateTime.toEpochMillis(at(row.stored_at)),
        )
      }
    }).pipe(Effect.scoped))

  it.effect("writes the very JSON Python writes, in a row Python reads, for every value both can spell", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const cache = yield* cacheIn(directory, "items/*")
      const exact = Object.entries(expected.rows).filter(([, row]) => row.exact)
      for (const [key, row] of exact) yield* cache.set(key, PyJson.loads(row.json), at(row.stored_at))

      const written = new Map((yield* rawRows(directory)).map((row) => [row.key, row]))
      for (const [key, row] of exact) {
        const mine = written.get(key)
        assert.strictEqual(mine === undefined ? "" : inflateSync(mine.value).toString("utf8"), row.json, key)
        // Python writes microseconds; this server holds milliseconds, and writes them as Python spells them.
        assert.strictEqual(mine?.stored_at.slice(0, 23), row.stored_at.slice(0, 23), key)
        assert.match(mine?.stored_at ?? "", /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{6})?\+00:00$/)
      }
    }).pipe(Effect.scoped))

  it.effect("compresses the JSON with zlib, which Python inflates, though not always to Python's very bytes", () =>
    Effect.sync(() => {
      for (const row of Object.values(expected.rows)) {
        const blob = DiskCache.compress(PyJson.loads(row.json))
        assert.deepStrictEqual(PyJson.loads(inflateSync(blob).toString("utf8")), PyJson.loads(row.json))
        assert.strictEqual(inflateSync(Buffer.from(row.blob, "hex")).toString("utf8"), row.json)
      }
    }))

  it.effect("holds a stored null as an answer, and misses past the TTL and for a key never stored", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(CACHE))
      const stored = expected.rows["null"]?.stored_at ?? ""
      yield* clockAt(stored, 9)
      assert.deepStrictEqual(
        Option.map(yield* cache.lookup("null", Duration.minutes(10)), (hit) => hit.value),
        Option.some(null),
      )
      yield* clockAt(stored, 11)
      assert.isTrue(Option.isNone(yield* cache.lookup("null", Duration.minutes(10))))
      assert.isTrue(Option.isNone(yield* cache.lookup("never", LONG)))
    }).pipe(Effect.scoped))

  it.effect("discards a row it cannot read rather than failing the request", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      yield* Effect.gen(function* () {
        const sql = yield* SqlClient.SqlClient
        yield* sql`INSERT INTO entries (key, value, stored_at) VALUES ('not zlib', ${new TextEncoder().encode("{}")}, '2026-12-08T00:00:00+00:00')`
        yield* sql`INSERT INTO entries (key, value, stored_at) VALUES ('naive', ${DiskCache.compress(1)}, '2026-12-08T00:00:00')`
      }).pipe(Effect.provide(SqliteClient.layer({ filename: join(directory, DiskCache.DATABASE) })))
      const cache = yield* cacheIn(directory)

      assert.isTrue(Option.isNone(yield* cache.lookup("not zlib", LONG)))
      assert.isTrue(Option.isNone(yield* cache.lookup("naive", LONG)))
    }).pipe(Effect.scoped))

  it.effect("reads a directory nobody has written as empty, and creates nothing there", () =>
    Effect.gen(function* () {
      const directory = join(yield* scratch(), "never")
      const cache = yield* cacheIn(directory)

      assert.isTrue(Option.isNone(yield* cache.lookup("text", LONG)))
      assert.isFalse(existsSync(directory))
    }).pipe(Effect.scoped))

  it.effect("treats a database it cannot open as empty", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      writeFileSync(join(directory, DiskCache.DATABASE), "not a database")
      const cache = yield* cacheIn(directory)

      assert.isTrue(Option.isNone(yield* cache.lookup("text", LONG)))
    }).pipe(Effect.scoped))

  it.effect("still answers from memory what it could not persist, as Python's best effort does", () =>
    Effect.gen(function* () {
      const file = join(yield* scratch(), "a file")
      writeFileSync(file, "")
      const cache = yield* cacheIn(file, "items/*")
      yield* cache.set("k", 1)

      assert.deepStrictEqual(Option.map(yield* cache.lookup("k", LONG), (hit) => hit.value), Option.some(1))
    }).pipe(Effect.scoped))
})

describe("DiskCache, when the database turns on it", () => {
  /** Run `statements` on the database in `directory` past every cache. */
  const sabotage = (directory: string, ...statements: ReadonlyArray<string>) =>
    Effect.gen(function* () {
      const sql = yield* SqlClient.SqlClient
      for (const statement of statements) yield* sql.unsafe(statement)
    }).pipe(Effect.provide(SqliteClient.layer({ filename: join(directory, DiskCache.DATABASE) })))

  it.effect("keeps a value it could not write in memory", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/*")
      yield* sabotage(directory, "DROP TABLE entries")
      yield* cache.set("k", 1)

      assert.deepStrictEqual(Option.map(yield* cache.lookup("k", LONG), (hit) => hit.value), Option.some(1))
    }).pipe(Effect.scoped))

  it.effect("fails to forget what it could not drop, saying where", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/*")
      yield* sabotage(directory, "CREATE TRIGGER kept BEFORE DELETE ON entries BEGIN SELECT RAISE(ABORT, 'kept'); END")
      const refused = yield* Effect.flip(cache.forget((key) => key === "ints"))
      yield* sabotage(directory, "DROP TABLE entries")
      const unreadable = yield* Effect.flip(cache.forget(() => true))

      for (const error of [refused, unreadable]) {
        assert.strictEqual(error._tag, "CacheUnwritableError")
        assert.strictEqual(error.code, "cache_unwritable")
        assert.include(error.detail, directory)
      }
    }).pipe(Effect.scoped))
})

describe("DiskCache, sharing the files with the Python app", () => {
  it.effect("refuses to write a key the Python app writes, and stores nothing", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/fpl-xp:*")
      const error = yield* Effect.flip(cache.set("moves:nba-yahoo:1", []))

      assert.strictEqual(error._tag, "CacheNotOwnedError")
      assert.strictEqual(error.code, "cache_unwritable")
      assert.include(error.detail, "moves:nba-yahoo:1")
      assert.isFalse((yield* rawRows(directory)).some((row) => row.key === "moves:nba-yahoo:1"))
    }).pipe(Effect.scoped))

  it.effect("reads a key it does not own afresh each time, since Python may have written it since", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory)
      yield* cache.lookup("ints", LONG)
      yield* pythonWrites(directory, "ints", [8], "2026-12-09T00:00:00+00:00")

      assert.deepStrictEqual(Option.map(yield* cache.lookup("ints", LONG), (hit) => hit.value), Option.some([8]))
    }).pipe(Effect.scoped))

  it.effect("holds what it read of a key it owns, as Python does: nobody else writes it", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/ints")
      yield* cache.lookup("ints", LONG)
      yield* pythonWrites(directory, "ints", [8], "2026-12-09T00:00:00+00:00")

      assert.deepStrictEqual(
        Option.map(yield* cache.lookup("ints", LONG), (hit) => hit.value),
        Option.some([0, -1, 9007199254740991, 7]),
      )
    }).pipe(Effect.scoped))

  it.effect("writes a key it owns, read back by a fresh cache at the instant it was stored", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      yield* clockAt("2026-12-08T07:50:44.175Z")
      const cache = yield* cacheIn(directory, "items/plans:*")
      yield* cache.set("plans:nfl-sleeper:1", [{ day: "2026-12-08" }])
      const fresh = yield* cacheIn(directory)

      assert.deepStrictEqual(
        yield* fresh.lookup("plans:nfl-sleeper:1", LONG),
        Option.some({ value: [{ day: "2026-12-08" }], storedAt: at("2026-12-08T07:50:44.175Z") }),
      )
      assert.strictEqual((yield* rawRows(directory))[0]?.stored_at, "2026-12-08T07:50:44.175000+00:00")
    }).pipe(Effect.scoped))
})

describe("DiskCache, adopting the old file-per-key cache", () => {
  it.effect("names a key's file as the old cache did", () =>
    Effect.sync(() => {
      assert.strictEqual(DiskCache.legacyFilename(expected.legacy.key), expected.legacy.file)
      assert.match(DiskCache.legacyFilename("::"), /^[0-9a-f]{16}\.json$/)
    }))

  it.effect("reads the old file for a key Python writes, and leaves it for Python to adopt", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory)
      const hit = yield* cache.lookup(expected.legacy.key, LONG)

      assert.deepStrictEqual(hit, Option.some({ value: expected.legacy.value, storedAt: at(expected.legacy.stored_at) }))
      assert.isTrue(existsSync(join(directory, expected.legacy.file)))
    }).pipe(Effect.scoped))

  it.effect("moves the old file into the database for a key it owns, keeping when it was stored", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/wire:*")
      yield* cache.lookup(expected.legacy.key, LONG)

      const row = (yield* rawRows(directory)).find((found) => found.key === expected.legacy.key)
      assert.isFalse(existsSync(join(directory, expected.legacy.file)))
      assert.strictEqual(row?.stored_at, "2026-10-28T08:32:23.939000+00:00")
      assert.deepStrictEqual(row === undefined ? undefined : DiskCache.decompress(row.value), expected.legacy.value)
    }).pipe(Effect.scoped))

  it.effect("ignores an old file it cannot read as an entry", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const cases = { broken: "{", "not an entry": "[1]", "no instant": '{"value": 1}', naive: '{"value": 1, "stored_at": "2026-12-08T00:00:00"}' }
      for (const [key, text] of Object.entries(cases)) writeFileSync(join(directory, DiskCache.legacyFilename(key)), text)
      const cache = yield* cacheIn(directory, "items/*")

      for (const key of Object.keys(cases)) assert.isTrue(Option.isNone(yield* cache.lookup(key, LONG)), key)
    }).pipe(Effect.scoped))
})

describe("DiskCache.cached and forget", () => {
  const fetched = (value: unknown) => {
    let calls = 0
    return { fetch: Effect.sync(() => ((calls += 1), value)), calls: () => calls }
  }

  it.effect("fetches only a miss, and stores what it fetched for a key it owns", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const cache = yield* cacheIn(directory, "items/*")
      const source = fetched({ id: 1 })
      yield* cache.cached("entry_1", LONG, source.fetch)
      yield* cache.cached("entry_1", LONG, source.fetch)

      assert.strictEqual(source.calls(), 1)
      assert.deepStrictEqual((yield* rawRows(directory)).map((row) => row.key), ["entry_1"])
    }).pipe(Effect.scoped))

  it.effect("holds in memory what it fetched for a key it may not write, for its TTL", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const cache = yield* cacheIn(directory)
      const source = fetched({ id: 1 })
      yield* cache.cached("entry_1", Duration.minutes(10), source.fetch)
      yield* cache.cached("entry_1", Duration.minutes(10), source.fetch)
      yield* TestClock.adjust(Duration.minutes(11))
      yield* cache.cached("entry_1", Duration.minutes(10), source.fetch)

      assert.strictEqual(source.calls(), 2)
      assert.isFalse(existsSync(join(directory, DiskCache.DATABASE)))
    }).pipe(Effect.scoped))

  it.effect("stores nothing for a fetch that failed", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/*")
      const failure = yield* Effect.flip(cache.cached("entry_1", LONG, Effect.fail("down")))

      assert.strictEqual(failure, "down")
      assert.isTrue(Option.isNone(yield* cache.lookup("entry_1", LONG)))
    }).pipe(Effect.scoped))

  it.effect("forgets what matches, on disk and in memory, and says how many rows went", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/*")
      yield* cache.lookup("ints", LONG)
      const gone = yield* cache.forget((key) => key === "ints" || key === "floats")

      assert.strictEqual(gone, 2)
      assert.isTrue(Option.isNone(yield* cache.lookup("ints", LONG)))
      assert.strictEqual((yield* rawRows(directory)).length, Object.keys(expected.rows).length - 2)
    }).pipe(Effect.scoped))

  it.effect("refuses to forget a row Python writes, dropping none", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(CACHE)
      const cache = yield* cacheIn(directory, "items/ints")
      const error = yield* Effect.flip(cache.forget((key) => key === "ints" || key === "floats"))

      assert.strictEqual(error._tag, "CacheNotOwnedError")
      assert.strictEqual((yield* rawRows(directory)).length, Object.keys(expected.rows).length)
    }).pipe(Effect.scoped))

  it.effect("forgets nothing on disk where there is no database", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch())
      assert.strictEqual(yield* cache.forget(() => true), 0)
    }).pipe(Effect.scoped))

  it.effect("has an empty stand-in that fetches everything and keeps nothing", () =>
    Effect.gen(function* () {
      const cache = DiskCache.empty("fpl")
      assert.isTrue(Option.isNone(yield* cache.lookup("x", LONG)))
      assert.strictEqual(yield* cache.cached("x", LONG, Effect.succeed(1)), 1)
      assert.strictEqual((yield* Effect.flip(cache.set("x", 1)))._tag, "CacheNotOwnedError")
      assert.strictEqual(yield* cache.forget(() => true), 0)
    }))
})

describe("DiskCache.layer", () => {
  class Items extends Context.Service<Items, DiskCache.DiskCache>()("test/Items") {}

  it.effect("opens the directory its setting names, writing what FO_TS_WRITES gives it", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const layer = DiskCache.layer(Items, {
        name: "items",
        directory: Config.String("ITEM_STATE_DIR"),
        open,
      }).pipe(
        Layer.provide([NodeLayer, layerConfig]),
        Layer.provide(ConfigProvider.layer(ConfigProvider.fromUnknown({ ITEM_STATE_DIR: directory, FO_TS_WRITES: "items/*" }))),
      )
      yield* Items.use((cache) => cache.set("k", 1)).pipe(Effect.provide(layer))

      assert.deepStrictEqual((yield* rawRows(directory)).map((row) => row.key), ["k"])
      assert.deepStrictEqual(yield* CacheWrites, [])
    }).pipe(Effect.scoped))
})
