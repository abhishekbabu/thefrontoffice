import { DateTime, Duration, Effect, Option } from "effect"
import { SqlClient } from "effect/sql"
import { inflateSync } from "node:zlib"

/**
 * The Python app's `DiskCache` (`adapters/outbound/cache.py`), read side: a
 * directory's `cache.sqlite3`, a row per key holding the value as
 * zlib-compressed JSON and the aware UTC instant it was stored. Same file, same
 * rows, so both servers read what either fetched.
 *
 * Reads only. Each cache keeps one writer while both servers run (the
 * migration plan, section 3.1), and that is the Python app until a
 * platform's port is whole: it memoises what it read, so a row written behind
 * it would go unseen.
 */

/** The database each cache directory holds. */
export const DATABASE = "cache.sqlite3"

/** A value stored within its TTL; a stored null is a hit like any other. */
export interface Hit {
  readonly value: unknown
  readonly storedAt: DateTime.Utc
}

export interface DiskCache {
  /** What is stored for `key` within `ttl` of now, or nothing if absent, stale or unreadable. */
  readonly lookup: (key: string, ttl: Duration.Duration) => Effect.Effect<Option.Option<Hit>>
}

/** A cache with nothing in it: for a directory no database has been written to yet. */
export const empty: DiskCache = { lookup: () => Effect.succeedNone }

interface Row {
  readonly value: Uint8Array
  readonly stored_at: string
}

/** A row as the Python app wrote it, or nothing where it cannot be read as one. */
const decode = (row: Row): Option.Option<Hit> => {
  const storedAt = DateTime.make(row.stored_at)
  if (Option.isNone(storedAt)) return Option.none()
  try {
    const value: unknown = JSON.parse(inflateSync(row.value).toString("utf8"))
    return Option.some({ value, storedAt: DateTime.toUtc(storedAt.value) })
  } catch {
    // Python logs and discards an entry it cannot read; so does this.
    return Option.none()
  }
}

/** The cache over the `SqlClient` in context, which names one directory's `cache.sqlite3`. */
export const make = Effect.gen(function* () {
  const sql = yield* SqlClient.SqlClient
  const lookup = Effect.fnUntraced(function* (key: string, ttl: Duration.Duration) {
    const rows = yield* sql<Row>`SELECT value, stored_at FROM entries WHERE key = ${key}`.pipe(
      Effect.tapError((error) => Effect.logWarning(`Could not read cache entry ${key}`, error)),
      Effect.orElseSucceed((): ReadonlyArray<Row> => []),
    )
    const hit = Option.flatMap(Option.fromNullishOr(rows[0]), decode)
    if (Option.isNone(hit)) return hit
    const now = yield* DateTime.now
    return Duration.isGreaterThan(DateTime.distance(hit.value.storedAt, now), ttl) ? Option.none() : hit
  })
  return { lookup } satisfies DiskCache
})
