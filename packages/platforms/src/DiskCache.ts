import { Config, Context, DateTime, Duration, Effect, FileSystem, Layer, Option, Path, Schema, Semaphore } from "effect"
import type { SqlError } from "effect/sql"
import { SqlClient } from "effect/sql"
import { createHash } from "node:crypto"
import { deflateSync, inflateSync } from "node:zlib"
import { CacheWrites, owns } from "./CacheWrites"
import * as PyJson from "./PyJson"
import { formatPython, parseAware } from "./Timestamps"

/**
 * The Python app's `DiskCache` (`adapters/outbound/cache.py`), on the same
 * files: a directory holding one SQLite database, `cache.sqlite3`, with a row
 * per key holding the value as zlib-compressed JSON and the aware UTC instant
 * it was stored. Both servers read what either fetched; WAL lets them read
 * while the other writes.
 *
 * Which keys this server may write is `CacheWrites`' to say, a key at a time,
 * and nothing until a phase hands it a scope. A key it owns behaves as in
 * Python: what was read is held in memory, so a second look costs nothing. A
 * key it does not own is read from the database every time, since the Python
 * app may have written it since; what this server fetched for such a key and
 * could not store is held in memory only, for as long as its TTL.
 *
 * A directory the JSON-file-per-key cache wrote is adopted as Python adopts
 * it: the first look at a key reads its file, and where this server owns the
 * key, moves it into the database keeping the time it was stored.
 */

/** The database each cache directory holds. */
export const DATABASE = "cache.sqlite3"

/** zlib's fastest, as Python writes: already about seven times smaller than the JSON. */
export const COMPRESSION_LEVEL = 1

/** A value stored within its TTL. A stored null is a hit like any other: an endpoint that answered null is not asked again. */
export interface Hit {
  readonly value: unknown
  readonly storedAt: DateTime.Utc
}

/** A write to a key another process writes: refused, so the Python app never reads past it. */
export class CacheNotOwnedError extends Schema.TaggedError<CacheNotOwnedError>()("CacheNotOwnedError", {
  cache: Schema.String,
  key: Schema.String,
}) {
  get code() {
    return "cache_unwritable" as const
  }

  get detail(): string {
    return `The ${this.cache} cache's ${this.key} is the Python app's to write (FO_TS_WRITES).`
  }
}

/** What the cache holds could not be dropped, so the next read would serve it again. */
export class CacheUnwritableError extends Schema.TaggedError<CacheUnwritableError>()("CacheUnwritableError", {
  path: Schema.String,
  reason: Schema.String,
}) {
  get code() {
    return "cache_unwritable" as const
  }

  get detail(): string {
    return `Could not drop cached reads from ${this.path}: ${this.reason}`
  }
}

export interface DiskCache {
  /** The cache's name, as `FO_TS_WRITES` names it. */
  readonly name: string
  /** What is stored for `key` within `ttl` of now; nothing where it is absent, stale or unreadable. */
  readonly lookup: (key: string, ttl: Duration.Duration) => Effect.Effect<Option.Option<Hit>>
  /** Store `value` under `key`, as stored `at` (now by default). Refused for a key this server does not own. */
  readonly set: (key: string, value: unknown, at?: DateTime.Utc) => Effect.Effect<void, CacheNotOwnedError>
  /**
   * The value for `key`, from `fetch` only where nothing is stored within
   * `ttl`. What is fetched is stored where this server owns the key, and held
   * in memory where it does not. A fetch that fails is never stored.
   */
  readonly cached: <A, E, R>(key: string, ttl: Duration.Duration, fetch: Effect.Effect<A, E, R>) => Effect.Effect<unknown, E, R>
  /**
   * Drop every entry whose key `match`es, in memory and on disk; how many the
   * database held. Refused, dropping nothing, where one of them is another
   * process's: the next read would only serve it again.
   */
  readonly forget: (match: (key: string) => boolean) => Effect.Effect<number, CacheNotOwnedError | CacheUnwritableError>
}

/** Opens a database for this runtime: `@effect/sql-sqlite-bun` in the server, `-node` in tests. */
export type Open = (filename: string, options: { readonly readonly: boolean }) => Layer.Layer<SqlClient.SqlClient, SqlError.SqlError>

const SCHEMA = "CREATE TABLE IF NOT EXISTS entries (key TEXT PRIMARY KEY, value BLOB NOT NULL, stored_at TEXT NOT NULL)"

const UNSAFE = /[^A-Za-z0-9._-]+/g
const SLUG_LIMIT = 60

/** The file the JSON-file-per-key cache kept `key` in: a slug to read by eye, a digest to be unique. */
export const legacyFilename = (key: string): string => {
  const digest = createHash("sha256").update(key, "utf8").digest("hex").slice(0, 16)
  const slug = key.replace(UNSAFE, "-").slice(0, SLUG_LIMIT).replace(/^[-.]+|[-.]+$/g, "")
  return slug === "" ? `${digest}.json` : `${slug}-${digest}.json`
}

/** A value as Python stores it: `zlib.compress(json.dumps(value).encode("utf-8"), 1)`. */
export const compress = (value: unknown): Uint8Array =>
  deflateSync(Buffer.from(PyJson.dumps(value), "utf8"), { level: COMPRESSION_LEVEL })

/** A stored blob's value; throws where the blob is not compressed JSON. */
export const decompress = (blob: Uint8Array): unknown => PyJson.loads(inflateSync(blob).toString("utf8"))

interface Row {
  readonly value: Uint8Array
  readonly stored_at: string
}

/** A row as Python wrote it, or nothing where it cannot be read as one. */
const decode = (row: Row): Option.Option<Hit> =>
  Option.flatMap(parseAware(String(row.stored_at)), (storedAt) => {
    try {
      return Option.some({ value: decompress(row.value), storedAt })
    } catch {
      return Option.none()
    }
  })

/** The database `options.directory` holds, opened to write where this server writes any key in it. */
const connect = Effect.fnUntraced(function* (options: { readonly name: string; readonly directory: string; readonly open: Open }) {
  const fs = yield* FileSystem.FileSystem
  const path = yield* Path.Path
  const rules = yield* CacheWrites
  const database = path.join(options.directory, DATABASE)
  const writer = rules.some((rule) => rule.cache === options.name)
  const exists = yield* fs.exists(database).pipe(Effect.orElseSucceed(() => false))
  // A read never creates the database: a misconfigured path should not sprout a file.
  if (!writer && !exists) return Option.none<SqlClient.SqlClient>()
  const opened = Effect.gen(function* () {
    if (writer) {
      yield* fs.makeDirectory(options.directory, { recursive: true })
    }
    const context = yield* Layer.build(options.open(database, { readonly: !writer }))
    const sql = Context.get(context, SqlClient.SqlClient)
    if (writer) yield* sql.unsafe(SCHEMA)
    return sql
  })
  return yield* opened.pipe(
    Effect.map(Option.some),
    Effect.catchCause((cause) =>
      Effect.as(Effect.logWarning(`Could not open cache database ${database}`, cause), Option.none<SqlClient.SqlClient>()),
    ),
  )
})

/**
 * The cache in `options.directory`, named `options.name` for `CacheWrites`.
 * Its database stays open for as long as the scope.
 */
export const make = Effect.fnUntraced(function* (options: { readonly name: string; readonly directory: string; readonly open: Open }) {
  const fs = yield* FileSystem.FileSystem
  const path = yield* Path.Path
  const rules = yield* CacheWrites
  const db = yield* connect(options)
  const database = path.join(options.directory, DATABASE)
  const writes = yield* Semaphore.make(1)
  const ownsKey = (key: string) => owns(rules, options.name, key)
  /** What this server read or wrote for a key it owns: the database cannot change under it. */
  const kept = new Map<string, Hit>()
  /** What it fetched for a key it does not own, and so could not store. */
  const unstored = new Map<string, Hit>()

  const write = (key: string, value: unknown, storedAt: DateTime.Utc) =>
    Option.match(db, {
      onNone: () => Effect.logWarning(`Could not write cache entry ${key}: no database at ${database}`),
      onSome: (sql) =>
        writes.withPermits(1)(
          sql`INSERT INTO entries (key, value, stored_at) VALUES (${key}, ${compress(value)}, ${formatPython(storedAt)})
              ON CONFLICT (key) DO UPDATE SET value = excluded.value, stored_at = excluded.stored_at`.pipe(
            Effect.asVoid,
            // Best effort, as in Python: a value that cannot be persisted still serves this run.
            Effect.catchCause((cause) => Effect.logWarning(`Could not write cache entry ${key} to ${database}`, cause)),
          ),
        ),
    })

  /** The entry the old cache kept for `key` in a file of its own, moved into the database where this server owns it. */
  const adopt = Effect.fnUntraced(function* (key: string) {
    const file = path.join(options.directory, legacyFilename(key))
    const text = yield* fs.readFileString(file).pipe(Effect.option)
    if (Option.isNone(text)) return Option.none<Hit>()
    let raw: unknown
    try {
      raw = PyJson.loads(text.value)
    } catch {
      yield* Effect.logWarning(`Discarding unreadable cache entry ${file}`)
      return Option.none<Hit>()
    }
    if (raw === null || typeof raw !== "object" || Array.isArray(raw) || !("value" in raw)) return Option.none<Hit>()
    const storedAt = "stored_at" in raw && typeof raw.stored_at === "string" ? parseAware(raw.stored_at) : Option.none()
    if (Option.isNone(storedAt)) return Option.none<Hit>()
    const hit: Hit = { value: raw.value, storedAt: storedAt.value }
    if (ownsKey(key) && Option.isSome(db)) {
      yield* write(key, hit.value, hit.storedAt)
      yield* fs.remove(file).pipe(Effect.ignore)
    }
    return Option.some(hit)
  })

  /** What the database holds for `key`, or the old cache's file for it. */
  const load = Effect.fnUntraced(function* (key: string) {
    const rows = yield* Option.match(db, {
      onNone: () => Effect.succeed<ReadonlyArray<Row>>([]),
      onSome: (sql) =>
        sql<Row>`SELECT value, stored_at FROM entries WHERE key = ${key}`.pipe(
          Effect.catchCause((cause) =>
            Effect.as(Effect.logWarning(`Could not read cache entry ${key} from ${database}`, cause), []),
          ),
        ),
    })
    const row = rows[0]
    if (row === undefined) return yield* adopt(key)
    const hit = decode(row)
    if (Option.isNone(hit)) yield* Effect.logWarning(`Discarding unreadable cache entry ${key} in ${database}`)
    return hit
  })

  const fresh = (hit: Hit, ttl: Duration.Duration) =>
    Effect.map(DateTime.now, (now) => (Duration.isGreaterThan(DateTime.distance(hit.storedAt, now), ttl) ? Option.none() : Option.some(hit)))

  const lookup = Effect.fnUntraced(function* (key: string, ttl: Duration.Duration) {
    if (ownsKey(key)) {
      const held = kept.get(key)
      const hit = held === undefined ? yield* load(key) : Option.some(held)
      if (Option.isNone(hit)) return hit
      kept.set(key, hit.value)
      return yield* fresh(hit.value, ttl)
    }
    const stored = yield* load(key)
    const found = Option.isSome(stored) ? yield* fresh(stored.value, ttl) : Option.none<Hit>()
    if (Option.isSome(found)) return found
    const held = unstored.get(key)
    return held === undefined ? Option.none<Hit>() : yield* fresh(held, ttl)
  })

  const set = Effect.fnUntraced(function* (key: string, value: unknown, at?: DateTime.Utc) {
    if (!ownsKey(key)) return yield* new CacheNotOwnedError({ cache: options.name, key })
    const storedAt = at ?? (yield* DateTime.now)
    yield* write(key, value, storedAt)
    kept.set(key, { value, storedAt })
  })

  const cached = <A, E, R>(key: string, ttl: Duration.Duration, fetch: Effect.Effect<A, E, R>) =>
    Effect.gen(function* () {
      const hit = yield* lookup(key, ttl)
      if (Option.isSome(hit)) return hit.value.value
      const value = yield* fetch
      const storedAt = yield* DateTime.now
      yield* set(key, value, storedAt).pipe(
        Effect.catchTag("CacheNotOwnedError", () => Effect.sync(() => unstored.set(key, { value, storedAt }))),
      )
      return value as unknown
    })

  const forget = Effect.fnUntraced(function* (match: (key: string) => boolean) {
    for (const store of [kept, unstored]) {
      for (const key of [...store.keys()].filter(match)) store.delete(key)
    }
    if (Option.isNone(db)) return 0
    const sql = db.value
    const fail = (cause: unknown) => new CacheUnwritableError({ path: database, reason: String(cause) })
    const keys = (yield* sql<{ readonly key: string }>`SELECT key FROM entries`.pipe(Effect.mapError(fail)))
      .map((row) => row.key)
      .filter(match)
    const foreign = keys.find((key) => !ownsKey(key))
    if (foreign !== undefined) return yield* new CacheNotOwnedError({ cache: options.name, key: foreign })
    yield* writes.withPermits(1)(
      Effect.forEach(keys, (key) => sql`DELETE FROM entries WHERE key = ${key}`, { discard: true }).pipe(
        Effect.mapError(fail),
        Effect.tapError((error) => Effect.logError(error.detail)),
      ),
    )
    return keys.length
  })

  return { name: options.name, lookup, set, cached, forget } satisfies DiskCache
})

/** A cache with nothing in it that refuses every write: for a test, or a platform with no directory. */
export const empty = (name: string): DiskCache => ({
  name,
  lookup: () => Effect.succeedNone,
  set: (key) => Effect.fail(new CacheNotOwnedError({ cache: name, key })),
  cached: (_key, _ttl, fetch) => fetch,
  forget: () => Effect.succeed(0),
})

/**
 * A layer for the cache a service names, in the directory `directory` reads
 * (a setting, with its default), opened through `open`.
 */
export const layer = <Self>(
  service: Context.Service<Self, DiskCache>,
  options: { readonly name: string; readonly directory: Config.Config<string>; readonly open: Open },
): Layer.Layer<Self, Config.ConfigError, FileSystem.FileSystem | Path.Path> =>
  Layer.effect(
    service,
    Effect.flatMap(options.directory, (directory) => make({ name: options.name, directory, open: options.open })),
  )
